"""The runner always speaks streaming Chat Completions, including for Responses routes."""
import json
from . import messages as anthropic


def upstream(body, candidate):
    if body.get("model") != "default" or body.get("stream") is not True:
        raise ValueError("expected streaming shipyard/default")
    messages = body["messages"]
    if not isinstance(messages, list) or not messages:
        raise ValueError("missing messages")
    if candidate.provider_cfg.api == "anthropic-messages":
        return "/messages", anthropic.request(body, candidate)
    # Construct a new provider request. Never forward client routing or effort fields.
    request = {"model": candidate.model, "stream": True}
    if candidate.provider_cfg.max_tokens:
        limit = "max_output_tokens" if candidate.provider_cfg.api == "openai-responses" else "max_tokens"
        request[limit] = candidate.provider_cfg.max_tokens
    tools = body.get("tools", [])
    effort = candidate.reasoning
    if candidate.provider_cfg.api == "openai-completions":
        request["messages"] = messages
        request["stream_options"] = {"include_usage": True}
        if tools:
            request["tools"] = tools
        if effort and effort != "off":
            request["reasoning_effort"] = effort
        return "/chat/completions", request

    items = []
    request.update(input=items, store=False)
    if effort and effort != "off":
        request["reasoning"] = {"effort": effort}
    if tools:
        request["tools"] = [{"type": "function", **{k: t["function"][k]
                             for k in ("name", "description", "parameters") if k in t["function"]}}
                            for t in tools]
    for msg in messages:
        role, content = msg["role"], msg.get("content")
        if role == "tool":
            items.append({"type": "function_call_output", "call_id": msg["tool_call_id"],
                          "output": content})
            continue
        if role not in ("user", "assistant", "system", "developer"):
            raise ValueError("unsupported message")
        if isinstance(content, list):
            content = [{"text": part["text"], "type": "output_text" if role == "assistant" else "input_text"}
                       for part in content]
        if content:
            items.append({"role": "system" if role == "developer" else role, "content": content})
        for call in msg.get("tool_calls") or []:
            items.append({"type": "function_call", "call_id": call["id"],
                          "name": call["function"]["name"], "arguments": call["function"]["arguments"]})
    return "/responses", request


def events(stream):
    data = []
    for line in stream:
        line = line.rstrip(b"\r\n")
        if line.startswith(b"data:"):
            data.append(line[5:].lstrip())
        elif not line and data:
            payload = b"\n".join(data)
            data.clear()
            if payload == b"[DONE]":
                yield None
                return
            yield json.loads(payload)


def chunks(stream, responses, usage):
    calls = {}
    finished = False
    for event in events(stream):
        if event is None:
            if finished:
                return
            break
        if "error" in event:
            raise ValueError("provider error")
        if not responses:
            raw_usage = event.get("usage")
            if isinstance(raw_usage, dict):
                for k, v in raw_usage.items():
                    if isinstance(v, int) and not isinstance(v, bool):
                        usage[k] = v
                    elif k in ("prompt_tokens_details", "completion_tokens_details") and isinstance(v, dict):
                        details = {dk: dv for dk, dv in v.items() if isinstance(dv, int) and not isinstance(dv, bool)}
                        if details:
                            usage.setdefault(k, {}).update(details)
            choices = event["choices"]
            finished |= any(c.get("finish_reason") is not None for c in choices)
            yield {"model": "default", "object": "chat.completion.chunk",
                   "choices": choices, **({"usage": usage} if usage else {})}
            continue
        kind = event["type"]
        delta, reason = {}, None
        if kind == "response.created":
            delta["role"] = "assistant"
        elif kind == "response.output_text.delta":
            delta["content"] = event["delta"]
        elif kind == "response.output_item.added" and event["item"]["type"] == "function_call":
            item = event["item"]
            index = len(calls)
            calls[event["output_index"]] = index
            delta["tool_calls"] = [{"index": index, "type": "function", "id": item["call_id"],
                                    "function": {"name": item["name"], "arguments": ""}}]
        elif kind == "response.function_call_arguments.delta":
            delta["tool_calls"] = [{"index": calls[event["output_index"]],
                                    "function": {"arguments": event["delta"]}}]
        elif kind == "response.completed":
            info = event["response"].get("usage") or {}
            usage.update(prompt_tokens=info.get("input_tokens") or 0,
                         completion_tokens=info.get("output_tokens") or 0,
                         total_tokens=info.get("total_tokens") or 0)
            in_details = info.get("input_tokens_details") or {}
            if isinstance(in_details, dict):
                cached = in_details.get("cached_tokens")
                if isinstance(cached, int) and not isinstance(cached, bool):
                    usage["prompt_tokens_details"] = {"cached_tokens": cached}
            out_details = info.get("output_tokens_details") or {}
            if isinstance(out_details, dict):
                reasoning = out_details.get("reasoning_tokens")
                if isinstance(reasoning, int) and not isinstance(reasoning, bool):
                    usage["completion_tokens_details"] = {"reasoning_tokens": reasoning}
            reason = "tool_calls" if calls else "stop"
        elif kind in ("response.failed", "response.incomplete"):
            raise ValueError("provider failed")
        else:
            continue
        yield {"model": "default", "object": "chat.completion.chunk",
               "choices": [{"index": 0, "delta": delta, "finish_reason": reason}],
               **({"usage": usage} if reason else {})}
        if reason:
            return
    raise ValueError("incomplete stream")
