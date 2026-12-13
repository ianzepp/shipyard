"""Translate text and client tool use between Chat Completions and Messages."""
import json


def text_content(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list) and all(block["type"] == "text" for block in value):
        return "".join(block["text"] for block in value)
    raise ValueError("expected text content")


def request(body, candidate):
    messages, system = [], []
    for msg in body["messages"]:
        role = msg["role"]
        content = msg.get("content")
        if role in ("developer", "system"):
            system.append(text_content(content))
            continue
        if role == "tool":
            role = "user"
            blocks = [dict(type="tool_result", tool_use_id=msg["tool_call_id"], content=text_content(content))]
        elif role in ("assistant", "user"):
            blocks = []
            if content:
                blocks.append(dict(type="text", text=text_content(content)))
            for tool in msg.get("tool_calls") or []:
                fn = tool["function"]
                args = json.loads(fn["arguments"])
                if not isinstance(args, dict) or role != "assistant":
                    raise ValueError("invalid tool call")
                blocks.append(dict(type="tool_use", id=tool["id"], name=fn["name"], input=args))
        else:
            raise ValueError("unsupported role")
        if not blocks:
            continue
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"].extend(blocks)
        else:
            messages.append(dict(role=role, content=blocks))
    result = dict(model=candidate.model, max_tokens=candidate.provider_cfg.max_tokens,
                  stream=True, messages=messages)
    if system:
        result["system"] = "\n\n".join(system)
    if body.get("tools"):
        result["tools"] = [dict(name=f["name"], description=f.get("description", ""),
                                input_schema=f.get("parameters", {"type": "object"}))
                           for f in (tool["function"] for tool in body["tools"])]
    if candidate.reasoning and candidate.reasoning not in ("none", "off"):
        result["output_config"] = {"effort": candidate.reasoning}
    return result


def chunks(events, usage):
    calls, pending = {}, {}
    reason = None
    for event in events:
        if event is None:
            break
        kind = event["type"]
        delta = {}
        if kind == "message_start":
            stats = event["message"]["usage"]
            usage["prompt_tokens"] = sum(stats.get(k, 0) for k in (
                "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
            prompt_details = {}
            cached = stats.get("cache_read_input_tokens")
            if isinstance(cached, int) and not isinstance(cached, bool):
                prompt_details["cached_tokens"] = cached
            cache_write = stats.get("cache_creation_input_tokens")
            if isinstance(cache_write, int) and not isinstance(cache_write, bool):
                prompt_details["cache_write_tokens"] = cache_write
            if prompt_details:
                usage["prompt_tokens_details"] = prompt_details
            delta["role"] = "assistant"
        elif kind == "content_block_start":
            item = event["content_block"]
            if item["type"] == "tool_use":
                index = len(calls)
                calls[event["index"]] = index
                pending[event["index"]] = item.get("input") or {}
                delta["tool_calls"] = [dict(index=index, type="function", id=item["id"],
                                            function=dict(name=item["name"], arguments=""))]
            elif item["type"] == "text":
                delta["content"] = item["text"]
            else:
                continue
        elif kind == "content_block_delta":
            part = event["delta"]
            if part["type"] == "text_delta":
                delta["content"] = part["text"]
            elif part["type"] == "input_json_delta":
                if part["partial_json"]:
                    pending.pop(event["index"], None)
                delta["tool_calls"] = [dict(index=calls[event["index"]],
                                            function=dict(arguments=part["partial_json"]))]
            else:
                continue
        elif kind == "content_block_stop" and event["index"] in pending:
            idx = event["index"]
            delta["tool_calls"] = [dict(index=calls[idx], function=dict(arguments=json.dumps(pending.pop(idx))))]
        elif kind == "message_delta":
            reason = {"end_turn": "stop", "stop_sequence": "stop", "tool_use": "tool_calls",
                      "max_tokens": "length"}.get(event["delta"]["stop_reason"])
            usage["completion_tokens"] = event["usage"]["output_tokens"]
            usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
            continue
        elif kind == "message_stop" and reason:
            yield dict(model="default", object="chat.completion.chunk", usage=usage,
                       choices=[dict(index=0, delta={}, finish_reason=reason)])
            return
        elif kind == "error":
            raise ValueError("provider error")
        else:
            continue
        yield dict(model="default", object="chat.completion.chunk",
                   choices=[dict(index=0, delta=delta, finish_reason=None)])
    raise ValueError("incomplete Messages stream")
