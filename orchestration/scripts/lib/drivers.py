"""Execute configured LLM CLIs with a provider-scoped environment."""
import json
import os
import subprocess
import shutil
import tempfile
import tomllib
from pathlib import Path

import models
import config as shipyard_config


def load_config(trusted_ref=None):
    """Load trusted repository config without accepting a checkout-backed fallback."""
    if not trusted_ref:
        return shipyard_config.load_models_config()
    root = shipyard_config.find_repo_root()
    repo = shipyard_config._repo_models(root, trusted_ref)
    org = None
    try:
        org = shipyard_config._org_models(root, trusted_ref)
        needs_fallback = repo is None
        if org is not None:
            with org.open('rb') as f:
                needs_fallback = tomllib.load(f).get('inherit_runner', True)
        elif repo is not None:
            with repo.open('rb') as f:
                raw_repo = tomllib.load(f)
                needs_fallback = bool(raw_repo.get('inherit_runner', shipyard_config._default_inherit_runner(raw_repo)))
        if needs_fallback:
            fallback = shipyard_config._fallback_models()
            if root is not None and fallback.resolve().is_relative_to(root.resolve()):
                raise ValueError('untrusted checkout cannot be used as a models fallback')
        if org is not None:
            return shipyard_config._merged_org_models(org, repo)
        if repo is not None:
            return shipyard_config._load_repo_models(repo)[0]
        fallback = shipyard_config._fallback_models()
        if not fallback.is_file():
            return {}
        with fallback.open('rb') as f:
            return shipyard_config._validate_models(tomllib.load(f))
    finally:
        if repo is not None:
            repo.unlink(missing_ok=True)
        if org is not None:
            org.unlink(missing_ok=True)


_CLAUDE_EFFORTS = frozenset({'low', 'medium', 'high', 'max'})
_GROK_EFFORTS = frozenset({'none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'})
_GROK_TOOL_NAMES = {
    'readToolCall': 'read',
    'shellToolCall': 'bash',
    'read_file': 'read',
    'hashline_read': 'read',
    'Read': 'read',
    'search_replace': 'edit',
    'hashline_edit': 'edit',
    'StrReplace': 'edit',
    'EditNotebook': 'edit',
    'write': 'write',
    'Write': 'write',
    'run_terminal_cmd': 'bash',
    'run_terminal_command': 'bash',
    'Shell': 'bash',
    'grep': 'grep',
    'hashline_grep': 'grep',
    'Grep': 'grep',
    'list_dir': 'ls',
    'LS': 'ls',
    'glob': 'find',
    'Glob': 'find',
}
_GROK_STREAM_EVENTS = frozenset({'system', 'user', 'thinking', 'retry', 'assistant', 'tool_call', 'result', 'error'})


def run(candidate, prompt_file, *, mode='role', role='', schema_file='', trusted=True,
        timeout_prefix=(), event_sink=None):
    cfg = candidate.provider_cfg
    if not cfg.enabled:
        raise ValueError(f'provider {cfg.name} is disabled')
    if cfg.driver == 'command' and not trusted:
        raise ValueError('command driver requires trusted configuration')
    if cfg.api_key_file and not trusted:
        raise ValueError('api_key_file requires trusted configuration')
    if cfg.api_key_env and models._is_scrubbed_env(cfg.api_key_env):
        raise ValueError(f'forbidden api_key_env for provider {cfg.name}')
    env = models.build_provider_env(cfg)
    api_key_spec = cfg.api_key_env
    if candidate.route == "shipyard" and cfg.api_key_env == "SHIPYARD_SESSION_TOKEN":
        api_key_spec = "${SHIPYARD_SESSION_TOKEN}"
    if cfg.api_key_file and not (cfg.api_key_env and env.get(cfg.api_key_env)):
        key_path = Path(cfg.api_key_file).expanduser()
        try:
            key_val = key_path.read_text(encoding='utf-8').strip()
        except (OSError, UnicodeDecodeError):
            raise ValueError(f'unreadable api_key_file for provider {cfg.name}') from None
        if not key_val:
            raise ValueError(f'empty api_key_file for provider {cfg.name}')
        if cfg.api_key_env:
            env[cfg.api_key_env] = key_val
        elif cfg.driver == 'claude':
            env['CLAUDE_CODE_OAUTH_TOKEN'] = key_val
        elif cfg.driver == 'grok':
            env['XAI_API_KEY'] = key_val
        else:
            env['SHIPYARD_PROVIDER_API_KEY'] = key_val
            api_key_spec = '${SHIPYARD_PROVIDER_API_KEY}'
    env.update(SHIPYARD_MODE=mode, SHIPYARD_ROLE=role, SHIPYARD_MODEL=candidate.model,
               SHIPYARD_REASONING=candidate.reasoning, SHIPYARD_PROMPT_FILE=prompt_file,
               SHIPYARD_SCHEMA_FILE=schema_file, SHIPYARD_READ_ONLY='1' if mode == 'role' else '0')
    prompt = Path(prompt_file).read_text(encoding='utf-8')
    needs_dynamic_pi = cfg.driver == 'pi' and bool(
        cfg.base_url or cfg.base_url_env or cfg.api or cfg.api_key_env or cfg.api_key_file
        or cfg.compat or cfg.context_window or cfg.max_tokens or cfg.reasoning or cfg.thinking_level_map
    )
    with tempfile.TemporaryDirectory(prefix='shipyard-pi-') if needs_dynamic_pi else _null_dir() as directory:
        if directory:
            env['PI_CODING_AGENT_DIR'] = directory
            model_entry = {'id': candidate.model, 'name': candidate.model}
            if cfg.reasoning or candidate.reasoning:
                model_entry['reasoning'] = True
            if cfg.context_window:
                model_entry['contextWindow'] = cfg.context_window
            if cfg.max_tokens:
                model_entry['maxTokens'] = cfg.max_tokens
            if cfg.thinking_level_map:
                model_entry['thinkingLevelMap'] = cfg.thinking_level_map
            provider = {'models': [model_entry]}
            url = cfg.base_url or (env.get(cfg.base_url_env) if cfg.base_url_env else None)
            if url: provider['baseUrl'] = url
            if cfg.api: provider['api'] = cfg.api
            if api_key_spec: provider['apiKey'] = api_key_spec
            if cfg.compat: provider['compat'] = cfg.compat
            path = Path(directory) / 'models.json'
            path.write_text(json.dumps({'providers': {candidate.route: provider}}), encoding='utf-8')
            path.chmod(0o600)
            skills = Path.home() / '.pi/agent/skills'
            if skills.is_dir(): shutil.copytree(skills, Path(directory) / 'skills', symlinks=False)
        if cfg.driver == 'pi':
            argv = ['pi', '--mode', 'json', '--no-session']
            if mode == 'role': argv += ['--no-mcp']
            argv += ['--model', candidate.route + '/' + candidate.model]
            if candidate.reasoning: argv += ['--thinking', candidate.reasoning]
            if mode == 'role': argv += ['--tools', 'read,grep,find,ls']
            argv += cfg.extra_args + ['@' + prompt_file]
        elif cfg.driver == 'claude':
            argv = ['claude', '-p', '--output-format', 'stream-json', '--verbose', '--model', candidate.model]
            effort = cfg.thinking_level_map.get(candidate.reasoning, candidate.reasoning) if candidate.reasoning else ''
            if effort in _CLAUDE_EFFORTS:
                argv += ['--effort', effort]
            argv += ['--allowedTools', 'Read,Grep,Glob,LS'] if mode == 'role' else ['--dangerously-skip-permissions']
            argv += cfg.extra_args
        elif cfg.driver == 'codex':
            argv = ['codex', 'exec', '--json'] + (['--sandbox', 'read-only'] if mode == 'role' else ['--full-auto']) + ['--model', candidate.model] + cfg.extra_args
        elif cfg.driver == 'grok':
            argv = ['grok', '-p', '--output-format', 'stream-json', '--no-memory', '--model', candidate.model]
            if candidate.reasoning:
                if candidate.reasoning in cfg.thinking_level_map:
                    effort = cfg.thinking_level_map[candidate.reasoning] or ''
                    if effort:
                        argv += ['--reasoning-effort', effort]
                elif candidate.reasoning in _GROK_EFFORTS:
                    argv += ['--reasoning-effort', candidate.reasoning]
            if mode == 'role':
                argv += ['--tools', 'read_file,grep,list_dir,glob', '--deny', 'MCPTool(*)',
                         '--no-subagents', '--disable-web-search']
            else:
                argv += ['--always-approve']
            argv += cfg.extra_args
        else:
            argv = cfg.command + cfg.extra_args
        with tempfile.TemporaryFile(mode='w+', encoding='utf-8') as errors, tempfile.TemporaryFile(mode='w+', encoding='utf-8') as inp:
            if cfg.driver != 'pi':
                inp.write(prompt)
                inp.seek(0)
            proc = subprocess.Popen([*timeout_prefix, *argv], stdin=inp, stdout=subprocess.PIPE,
                                    stderr=errors, text=True, env=env)
            try:
                normalizer = Normalizer(cfg.driver, candidate)
                output = []
                for line in proc.stdout:
                    for event in normalizer.feed(line):
                        if event_sink: event_sink(event)
                        else: output.append(event)
                for event in normalizer.finish():
                    if event_sink: event_sink(event)
                    else: output.append(event)
                rc = proc.wait()
                errors.seek(0)
                return subprocess.CompletedProcess(argv, rc, ''.join(output), errors.read())
            finally:
                proc.stdout.close()
                if proc.poll() is None:
                    try:
                        proc.terminate()
                    except ProcessLookupError:
                        pass
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()



class _null_dir:
    def __enter__(self): return None
    def __exit__(self, *args): pass


class Normalizer:
    """Translate Claude/Codex streams to the pi event contract."""
    def __init__(self, driver, candidate):
        self.driver, self.candidate = driver, candidate
        self.text = ''
        self.plain = []
        self.seen = False

    def emit(self, event):
        return json.dumps(event) + '\n'

    def feed(self, line):
        if self.driver == 'pi':
            return [line]
        try:
            event = json.loads(line)
        except ValueError:
            self.plain.append(line)
            return []
        if not isinstance(event, dict) or 'type' not in event:
            self.plain.append(line)
            return []
        kind = event['type']
        if self.driver == 'command':
            if kind not in ('agent_start', 'agent_end', 'turn_start', 'turn_end', 'message_start', 'message_update', 'message_end', 'tool_execution_start', 'tool_execution_update', 'tool_execution_end'):
                self.plain.append(line)
                return []
            self.seen = True
            return [line]
        out = []
        if self.driver == 'claude':
            if kind == 'assistant':
                msg = event.get('message') or {}
                for part in msg.get('content') or []:
                    if part.get('type') == 'text': self.text = part.get('text', '')
                    if part.get('type') == 'tool_use':
                        out.append({'type': 'tool_execution_start', 'toolName': part.get('name'), 'args': part.get('input')})
            elif kind == 'result':
                self.text = event.get('result') or self.text
                usage = event.get('usage') or {}
                out += self._usage(usage, event.get('total_cost_usd'), event.get('is_error') and self.text)
                if not event.get('is_error'): out.append(self._end())
        elif self.driver == 'codex':
            if kind == 'item.completed':
                item = event.get('item') or {}
                if item.get('type') == 'agent_message': self.text = item.get('text', '')
                elif item.get('type') in ('command_execution', 'file_change', 'mcp_tool_call'):
                    out.append({'type': 'tool_execution_start', 'toolName': item.get('type'), 'args': {'command': item.get('command', ''), 'path': item.get('path', '')}})
            elif kind == 'turn.completed':
                out += self._usage(event.get('usage') or {}, None, None)
                out.append(self._end())
            elif kind in ('turn.failed', 'error'):
                out += self._usage({}, None, str(event.get('error') or event.get('message') or 'provider error'))
        elif self.driver == 'grok':
            if kind in _GROK_STREAM_EVENTS:
                self.seen = True
            if kind == 'assistant':
                msg = event.get('message') or {}
                texts = []
                for part in msg.get('content') or []:
                    if not isinstance(part, dict):
                        continue
                    if part.get('type') == 'text' and isinstance(part.get('text'), str):
                        texts.append(part['text'])
                    elif part.get('type') == 'tool_use':
                        out.append({'type': 'tool_execution_start', 'toolName': part.get('name'), 'args': part.get('input')})
                joined = ''.join(texts)
                if joined.strip():
                    self.text = joined
            elif kind == 'tool_call' and event.get('subtype') == 'started':
                tc = event.get('tool_call') or {}
                if isinstance(tc, dict):
                    for key, payload in tc.items():
                        if not isinstance(payload, dict):
                            continue
                        if key == 'function':
                            raw_name = str(payload.get('name') or 'function')
                            name = _GROK_TOOL_NAMES.get(raw_name, raw_name)
                            raw_args = payload.get('arguments')
                            if isinstance(raw_args, str):
                                try:
                                    parsed = json.loads(raw_args)
                                except ValueError:
                                    parsed = {}
                                args = parsed if isinstance(parsed, dict) else {}
                            elif isinstance(raw_args, dict):
                                args = raw_args
                            else:
                                args = {}
                        else:
                            name = _GROK_TOOL_NAMES.get(key, key.removesuffix('ToolCall'))
                            raw_args = payload.get('args')
                            args = raw_args if isinstance(raw_args, dict) else {}
                        out.append({'type': 'tool_execution_start', 'toolName': name, 'args': args})
            elif kind == 'result':
                usage = event.get('usage') or {}
                is_error = bool(event.get('is_error'))
                if is_error:
                    errs = event.get('errors')
                    err_list = '; '.join(str(x) for x in errs if x) if isinstance(errs, list) else ''
                    err = event.get('result') or event.get('error') or err_list or self.text or 'provider error'
                    out += self._usage(usage, event.get('total_cost_usd'), err)
                else:
                    if not self.text.strip():
                        self.text = event.get('result') or ''
                    out += self._usage(usage, event.get('total_cost_usd'), None)
                    out.append(self._end())
            elif kind == 'error':
                err = event.get('error') or event.get('message') or 'provider error'
                out += self._usage({}, None, err)
        return [self.emit(e) for e in out]

    def _usage(self, u, cost, error):
        inp = u.get('input_tokens') or u.get('inputTokens') or 0
        output = u.get('output_tokens') or u.get('outputTokens') or 0
        cache_read = u.get('cache_read_input_tokens') or u.get('cached_input_tokens') or u.get('cacheReadTokens') or 0
        cache_write = u.get('cache_creation_input_tokens') or u.get('cacheWriteTokens') or 0
        reasoning = u.get('reasoning_tokens') or u.get('reasoningTokens') or 0
        usage = {'input': inp, 'output': output, 'cacheRead': cache_read, 'cacheWrite': cache_write,
                 'reasoning': reasoning, 'totalTokens': inp + output, 'cost': {'total': cost or 0}}
        msg = {'role': 'assistant', 'provider': self.candidate.provider, 'model': self.candidate.model, 'usage': usage}
        if error: msg.update(stopReason='error', errorMessage=str(error))
        return [{'type': 'message_end', 'message': msg}]

    def _end(self):
        return {'type': 'agent_end', 'messages': [{'role': 'assistant', 'content': [{'type': 'text', 'text': self.text}]}]}

    def finish(self):
        if self.plain and not self.seen:
            self.text = ''.join(self.plain)
            return [self.emit(self._end())]
        return []


def parse_pi_json_stream(raw_stdout):
    """Parse `pi --mode json` NDJSON stdout -> (final_text, usage_dict, provider, model, err_msg)."""
    usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "reasoning": 0, "total": 0, "cost_usd": 0.0, "turns": 0}
    provider = model = ""
    pending_error = ""
    reply = ""
    plain_lines = []
    saw_json = False
    for line in (raw_stdout or "").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            plain_lines.append(line)
            continue
        if not isinstance(ev, dict) or "type" not in ev:
            plain_lines.append(line)
            continue
        saw_json = True
        kind = ev.get("type")
        if kind == "message_end":
            msg = ev.get("message") or {}
            if msg.get("role") == "assistant":
                u = msg.get("usage") or {}
                if u:
                    usage["input"] += int(u.get("input") or 0)
                    usage["output"] += int(u.get("output") or 0)
                    usage["cache_read"] += int(u.get("cacheRead") or 0)
                    usage["cache_write"] += int(u.get("cacheWrite") or 0)
                    usage["reasoning"] += int(u.get("reasoning") or 0)
                    usage["total"] += int(u.get("totalTokens") or 0)
                    usage["cost_usd"] += float((u.get("cost") or {}).get("total") or 0.0)
                    usage["turns"] += 1
                provider = msg.get("provider") or provider
                model = msg.get("model") or model
            if msg.get("stopReason") == "error":
                pending_error = str(msg.get("errorMessage") or "unknown provider error")
            elif msg.get("role") == "assistant":
                pending_error = ""
        elif kind == "agent_end":
            for msg in reversed(ev.get("messages") or []):
                if msg.get("role") != "assistant":
                    continue
                parts = msg.get("content") or []
                txt = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("type") == "text")
                if txt.strip():
                    reply = txt.strip()
                    break
    if not saw_json:
        reply = "\n".join(plain_lines)
    return reply, usage, provider, model, pending_error


