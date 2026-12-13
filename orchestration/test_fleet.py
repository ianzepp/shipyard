from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import tomllib
import unittest
import urllib.request
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "scripts/lib"))
from fleet.gateway import server
from fleet.registry import Registry, preflight
from fleet.protocol import chunks, upstream

CONFIG = """
[gateways.first]
enabled = true
api = "openai-responses"
base_url = "http://127.0.0.1:PORT/v1"
slots = 1
reasoning = true
[gateways.second]
enabled = true
api = "openai-completions"
base_url = "http://127.0.0.1:PORT/v1"
slots = 1
reasoning = true
[models."shipyard/default"]
"round:1" = ["first/primary:low", "second/backup:medium"]
"""
JOB = "org/repo#55@100"
BODY = dict(model="default", stream=True, messages=[dict(role="user", content="hello")])


def sse(*events):
    return b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in events)


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.server.requests.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        self.send_response(self.server.code)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        if self.path == "/v1/messages":
            self.server.messages_key = self.headers.get("x-api-key")
            self.server.messages_version = self.headers.get("anthropic-version")
            output = [{"type":"message_start", "message":{"usage":{"input_tokens":11}}}]
            if getattr(self.server, "tool", False):
                self.server.tool = False
                output.extend([
                    {"type":"content_block_start","index":1,
                     "content_block":{"type":"tool_use","id":"tool_1","name":"read","input":{}}},
                    {"type":"content_block_delta","index":1,
                     "delta":{"type":"input_json_delta","partial_json":'{"path":"fleet-fixture.txt"}'}}])
                stop = "tool_use"
            else:
                output.append({"type":"content_block_delta", "index":0,
                               "delta":{"type":"text_delta","text":"hello"}})
                stop = "end_turn"
            output.extend([{"type":"message_delta","delta":{"stop_reason":stop},"usage":{"output_tokens":4}},
                           {"type":"message_stop"}])
            self.wfile.write(sse(*output))
        elif self.path == "/v1/responses":
            self.wfile.write(sse({"type": "response.created"},
                                 {"type": "response.output_text.delta", "delta": "hello"},
                                 {"type": "response.completed", "response": {"usage": {"input_tokens": 5}}}))
        else:
            self.server.chat_key = self.headers.get("Authorization")
            self.wfile.write(sse({"model": "backup", "choices": [{"delta": {"content": "hello"},
                                                                 "index": 0, "finish_reason": "stop"}]}))
            self.wfile.write(b"data: [DONE]\n\n")


class TestFleet(unittest.TestCase):
    def start(self, srv):
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": .01}, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_port

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        self.fake.requests = []
        self.fake.code = 200
        self.config = CONFIG.replace("PORT", str(self.start(self.fake)))
        self.registry = Registry(self.root, tomllib.loads(self.config))
        self.url = f"http://127.0.0.1:{self.start(server(self.registry, 0))}/v1"

    def post(self, token, **overrides):
        req = urllib.request.Request(self.url + "/chat/completions", json.dumps({**BODY, **overrides}).encode(),
                                     {"Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.read()
        except HTTPError as exc:
            exc.read()
            exc.close()
            raise

    def test_routes(self):
        for job, provider, suffix in (("a", "primary", "responses"), ("b", "backup", "chat/completions")):
            _, token, _ = self.registry.allocate(job, "round:1")
            data = self.post(token, reasoning_effort="high", provider="ignored")
            self.assertNotIn(provider.encode(), data)
            self.assertIn(b"hello", data)
            path, body = self.fake.requests[-1]
            self.assertEqual(path, "/v1/" + suffix)
            self.assertEqual(body["model"], provider)
            self.assertNotIn("provider", body)
            if job == "a":
                self.assertEqual(body["reasoning"], {"effort": "low"})
            else:
                self.assertEqual(body["reasoning_effort"], "medium")
            self.assertEqual(self.registry.status()[0]["outcome"], "completed")

    def test_isolation(self):
        sid, token, _ = self.registry.allocate(JOB, "round:1")
        with self.assertRaises(HTTPError) as err:
            self.post(token, model="backup")
        self.assertEqual(err.exception.code, 400)
        with self.assertRaises(HTTPError):
            self.post("unregistered")
        other = Registry(self.root / "other", tomllib.loads(self.config))
        with self.assertRaises(PermissionError):
            other.begin(token)
        restarted = Registry(self.root, tomllib.loads(self.config))
        restarted.revoke(sid)
        with self.assertRaises(HTTPError):
            self.post(token)
        self.assertFalse(self.fake.requests)
        self.assertNotIn(token, json.dumps(self.registry.status()))

    def test_concurrent(self):
        def reserve(n):
            try:
                return self.registry.allocate(str(n), "round:1")
            except ValueError as exc:
                self.assertEqual(str(exc), "capacity exhausted")
        with ThreadPoolExecutor(8) as pool:
            winners = list(filter(None, pool.map(reserve, range(8))))
        self.assertEqual(len(winners), 2)
        _, token, _ = winners[0]
        attempt, _, _ = self.registry.begin(token)
        with self.assertRaises(PermissionError):
            self.registry.begin(token)
        self.registry.finish(attempt, "completed", {})
        with closing(self.registry.connect()) as db, db:
            db.execute("UPDATE sessions SET expires=0")
        with self.assertRaises(PermissionError):
            self.registry.begin(token)

    def test_quota_no_replay(self):
        self.fake.code = 429
        _, token, _ = self.registry.allocate(JOB, "round:1")
        with self.assertRaises(HTTPError) as err:
            self.post(token)
        self.assertEqual(err.exception.code, 429)
        self.assertEqual(len(self.fake.requests), 1)
        self.assertEqual(self.registry.status()[0]["outcome"], "http_429")
        with self.assertRaises(PermissionError):
            self.registry.begin(token)
        self.registry.allocate(JOB, "round:1")
        self.assertEqual(self.registry.status()[0]["provider"], "second")

    def test_tools(self):
        c = self.registry.candidates("round:1")[0]
        call = {"id": "a", "function": {"name": "read", "arguments": "{}"}}
        _, payload = upstream(dict(BODY, messages=[dict(role="assistant", tool_calls=[call]),
                                                  dict(role="tool", tool_call_id="a", content="done")]), c)
        self.assertEqual([m["call_id"] for m in payload["input"]], ["a", "a"])
        stream = sse({"type": "response.output_item.added", "output_index": 2,
                      "item": {"type": "function_call", "call_id": "a", "name": "read"}},
                     {"type": "response.function_call_arguments.delta", "output_index": 2, "delta": "{}"},
                     {"type": "response.completed", "response": {}})
        parts = list(chunks(io.BytesIO(stream), True, {}))
        self.assertEqual(parts[-1]["choices"][0]["finish_reason"], "tool_calls")
        self.assertEqual(parts[1]["choices"][0]["delta"]["tool_calls"][0]["index"], 0)
        with self.assertRaises(ValueError):
            list(chunks(io.BytesIO(stream[:50]), True, {}))

    def test_driver(self):
        cfg = self.root / "models.toml"
        cfg.write_text(self.config)
        grant = self.root / "grant"
        snap = self.root / "snapshot"
        out = subprocess.check_output([HERE / "shipyard", "fleet", "--models", cfg, "--state", self.root,
                                       "allocate", "--job", JOB, "--grant", grant, "--gateway", self.url])
        env = dict(PATH=os.environ["PATH"], SHIPYARD_SESSION_FILE=str(grant), REPO="org/repo", ISSUE="55", RUN_ID="100")
        args = [HERE / "scripts/agent/run-driver", "--resolve", "round:1", snap]
        resolved = subprocess.check_output(args, env=env, cwd=self.root)
        self.assertIn(b"shipyard/default", resolved)
        self.assertNotIn(json.loads(grant.read_text())["token"].encode(), out + snap.read_bytes())
        self.assertNotIn(b"primary", snap.read_bytes())
        self.assertNotEqual(subprocess.run(args, env=dict(env, ISSUE="56"), capture_output=True).returncode, 0)
        self.assertNotEqual(subprocess.run(args, env=dict(env, GITHUB_RUN_ID="101"), capture_output=True).returncode, 0)

    @unittest.skipUnless(os.environ.get("SHIPYARD_TEST_PI") == "1", "requires local pi")
    def test_real_pi(self):
        for issue in ("55", "56"):
            job = f"org/repo#{issue}@100"
            _, token, budget = self.registry.allocate(job, "round:1")
            grant = self.root / ("grant" + issue)
            grant.write_text(json.dumps(dict(token=token, budget_s=budget, job=job, gateway=self.url)))
            grant.chmod(0o600)
            env = dict(PATH=os.environ["PATH"], HOME=str(self.root), SHIPYARD_SESSION_FILE=str(grant),
                       REPO="org/repo", ISSUE=issue, GITHUB_RUN_ID="100", PI_OFFLINE="1")
            driver = HERE / "scripts/agent/run-driver"
            (self.root / "brief").write_text("Say hello")
            subprocess.run([driver, "--resolve", "shipyard/default", "snapshot"], env=env,
                           cwd=self.root, check=True)
            result = subprocess.run([driver, "snapshot", "brief", "actions", "final"+issue, "usage"],
                                    env=env, cwd=self.root, timeout=25, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr.replace(token, "***")[:500])
            self.assertIn("hello", (self.root / ("final"+issue)).read_text())
            self.assertEqual(self.registry.status()[0]["outcome"], "completed")

    def test_dispatch(self):
        cfg = self.root / "models.toml"
        cfg.write_text(self.config)
        def launch(code):
            return subprocess.run([HERE / "shipyard", "fleet", "--models", cfg, "--state", self.root,
                                   "dispatch", "--job", JOB, "--gateway", self.url, "--",
                                   "env", "REPO=org/repo", "ISSUE=55", "RUN_ID=100",
                                   HERE / "shipyard", "receive", "--", sys.executable, "-c",
                                   "import os,sys; print(os.environ['SHIPYARD_SESSION_FILE']); "
                                   "assert 'PROVIDER_PRIVATE' not in os.environ; sys.exit(" + str(code) + ")"],
                                  env=dict(os.environ, PROVIDER_PRIVATE="test"), capture_output=True, text=True)
        for code in (0, 1):
            result = launch(code)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertFalse(Path(result.stdout.strip()).exists())
            self.assertEqual(self.registry.status()[0]["revoked"], 1)

    def test_reload_and_caps(self):
        policy = self.root / "policy"
        policy.write_text(self.config.replace("slots = 1", "slots = 3") +
                          '\n[limits]\n"first/primary" = 1\n')
        reg = Registry(self.root, policy)
        _, token, _ = reg.allocate("one", "round:1")
        reg.allocate("two", "round:1")
        self.assertEqual(reg.status()[0]["provider"], "second")
        policy.write_text(self.config + "\n[flows]\nllm_enabled = false\n")
        with self.assertRaises(ValueError):
            reg.begin(token)
        with self.assertRaises(ValueError):
            reg.allocate("three", "round:1")

    def test_claimed_uses_session_only(self):
        import importlib.machinery
        import importlib.util
        from unittest.mock import patch, Mock
        import config
        grant = self.root / "job"
        grant.write_text(json.dumps(dict(token="local-test", job=JOB, gateway=self.url, budget_s=30)))
        grant.chmod(0o600)
        env = dict(REPO="org/repo", ISSUE="55", GH_TOKEN="local-test", RUN_ID="100",
                   RUNNER_TEMP=str(self.root), SHIPYARD_ORG_CONFIG_DIR=str(self.root), SHIPYARD_SESSION_FILE=str(grant), SHIPYARD_LLM_ENV="unused")
        issue = {"state": "open", "labels": [{"name": "status:pick"}, {"name": "status:claimed"}]}
        with patch.dict(os.environ, env, clear=True), patch.object(config, "resolve_models_toml",
                                                                  side_effect=AssertionError):
            loader = importlib.machinery.SourceFileLoader("session_claim", str(HERE / "scripts/claimed/run-status-claimed"))
            claimed = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
            loader.exec_module(claimed)
            with (patch.object(claimed, "gh_json", side_effect=[{"private": True}, issue, [[]], [[]], issue, issue]),
                  patch.object(claimed.discovery, "is_discovery", return_value=False),
                  patch.object(claimed, "has_open_pr", return_value=False),
                  patch.object(claimed, "active_runs_in_repo", return_value=(set(), {"first": 99}, {})),
                  patch.object(claimed, "select_role_agent_arg", side_effect=AssertionError),
                  patch.object(claimed, "maybe_route_rejection"),
                  patch.object(claimed.subprocess, "run", return_value=Mock(returncode=0)) as run):
                self.assertEqual(claimed.main(), 0)
                child = run.call_args.kwargs["env"]
                self.assertEqual(child["AGENT"], "shipyard/default")
                self.assertNotIn("SHIPYARD_LLM_ENV", child)

    def test_role_limit(self):
        policy = tomllib.loads(self.config.replace("slots = 1", "slots = 4") +
                               '\n"round:2" = ["first/primary:low"]\n[limits]\n"round:1:first/primary" = 1\n')
        reg = Registry(self.root, policy)
        reg.allocate("one", "round:2")
        reg.allocate("two", "round:1")
        self.assertEqual(reg.status()[0]["provider"], "first")
        reg.allocate("three", "round:1")
        self.assertEqual(reg.status()[0]["provider"], "second")

    def test_receiver_deadline(self):
        import time
        job = dict(token="local-test", job=JOB, gateway=self.url, budget_s=1, expires=time.time()+1)
        result = subprocess.run([HERE / "shipyard", "receive", "--", sys.executable, "-c",
                                 "import os,time; print(os.environ['SHIPYARD_SESSION_FILE'], flush=True); "
                                 "assert os.environ['GITHUB_RUN_ID']=='100'; time.sleep(30)"],
                                input=json.dumps(job), text=True, timeout=5, capture_output=True,
                                env=dict(PATH=os.environ["PATH"], REPO="org/repo", ISSUE="55", RUN_ID="100"))
        self.assertEqual(result.returncode, 124, result.stderr)
        self.assertTrue(result.stdout.strip())
        self.assertFalse(Path(result.stdout.strip()).exists())

    def test_preflight(self):
        policy = self.root / "models.toml"
        args = [HERE / "shipyard", "fleet", "--models", policy, "preflight"]
        policy.write_text(self.config)
        self.assertEqual(len(json.loads(subprocess.check_output(args))), 2)
        policy.write_text(self.config.replace('api = "openai-responses"', 'driver = "grok"'))
        result = subprocess.run(args, text=True, capture_output=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("native driver", json.loads(result.stdout)[0]["unsupported"])

    def native_adapters(self):
        from unittest.mock import patch
        env = patch.dict(os.environ, {"LOCAL_MESSAGES_KEY": "fixture-a", "LOCAL_CHAT_KEY": "fixture-b"})
        env.start()
        self.addCleanup(env.stop)
        cfg = self.config.replace('api = "openai-responses"', 'driver = "claude"\napi_key_file="/missing"')
        cfg = cfg.replace('api = "openai-completions"', 'driver = "grok"')
        cfg += f"""
[gateways.first.session_api]
api = "anthropic-messages"
api_key_env = "LOCAL_MESSAGES_KEY"
max_tokens = 700
base_url = "http://127.0.0.1:{self.fake.server_port}/v1"
models = {{ primary = "messages-api-model" }}
[gateways.second.session_api]
api = "openai-completions"
api_key_env = "LOCAL_CHAT_KEY"
max_tokens = 900
base_url = "http://127.0.0.1:{self.fake.server_port}/v1"
models = {{ backup = "chat-api-model" }}
"""
        self.registry.source = tomllib.loads(cfg)

    def test_session_adapters(self):
        self.native_adapters()
        self.assertFalse(any(row["unsupported"] for row in preflight(self.registry.source, [])))
        _, token, _ = self.registry.allocate(JOB, "round:1")
        body = [dict(role="system", content="instruction"), *BODY["messages"]]
        result = self.post(token, messages=body, max_tokens=99999)
        self.assertIn(b"hello", result)
        self.assertNotIn(b"messages-api-model", result)
        self.assertEqual(self.fake.messages_key, "fixture-a")
        self.assertEqual(self.fake.messages_version, "2023-06-01")
        path, payload = self.fake.requests[0]
        self.assertEqual(path, "/v1/messages")
        self.assertEqual(payload["system"], "instruction")
        self.assertEqual(payload["output_config"], {"effort": "low"})
        self.assertEqual(payload["model"], "messages-api-model")
        self.assertEqual(payload["max_tokens"], 700)
        self.assertEqual(json.loads(self.registry.status()[0]["usage"])["total_tokens"], 15)
        _, token, _ = self.registry.allocate("other", "round:1")
        self.assertIn(b"hello", self.post(token))
        self.assertEqual(self.fake.chat_key, "Bearer fixture-b")
        self.assertEqual(self.fake.requests[-1][1]["model"], "chat-api-model")
        self.assertEqual(self.fake.requests[-1][1]["max_tokens"], 900)
        self.assertEqual(self.registry.status()[0]["upstream_model"], "chat-api-model")

    def test_alias_change_does_not_redirect_active_job(self):
        self.native_adapters()
        _, token, _ = self.registry.allocate(JOB, "round:1")
        api = self.registry.source["gateways"]["first"]["session_api"]
        api["models"]["primary"] = "other"
        with self.assertRaises(PermissionError):
            self.registry.begin(token)
        del api["api_key_env"]
        self.assertIn("key variable", next(preflight(self.registry.source, []))["unsupported"])

    @unittest.skipUnless(os.environ.get("SHIPYARD_TEST_PI") == "1", "requires local pi")
    def test_real_pi_session_adapters(self):
        self.native_adapters()
        self.fake.tool = True
        (self.root / "fleet-fixture.txt").write_text("fixture-171")
        self.test_real_pi()
        self.assertEqual([path for path, _ in self.fake.requests], ["/v1/messages"]*2 + ["/v1/chat/completions"])
        messages = self.fake.requests[1][1]["messages"]
        results = [b for m in messages for b in m["content"] if b["type"] == "tool_result"]
        self.assertEqual(results[0]["tool_use_id"], "tool_1")
        self.assertIn("fixture-171", results[0]["content"])

    def test_adapter_validation(self):
        self.native_adapters()
        first = self.registry.source["gateways"]["first"]
        first["thinking_level_map"] = {"low": "medium"}
        self.assertIn("thinking map", next(preflight(self.registry.source, []))["unsupported"])
        with self.assertRaises(ValueError):
            self.registry.allocate(JOB, "round:1")
        del first["thinking_level_map"]
        first["session_api"]["base_url"] = "https://example.org:bad/v1"
        self.assertTrue(next(preflight(self.registry.source, []))["unsupported"])
        with self.assertRaises(ValueError):
            self.registry.allocate(JOB, "round:1")
        first.update(driver="pi", api="anthropic-messages")
        self.assertIn("max_tokens", next(preflight(self.registry.source, []))["unsupported"])
        with self.assertRaises(ValueError):
            self.registry.allocate(JOB, "round:1")

    def test_argumentless_tool(self):
        from fleet import messages
        result = list(messages.chunks([
            {"type":"message_start", "message":{"usage":{}}},
            {"type":"content_block_start", "index":4,
             "content_block":{"type":"tool_use", "name":"list", "id":"t", "input":{}}},
            {"type":"content_block_stop", "index":4},
            {"type":"message_delta", "delta":{"stop_reason":"tool_use"}, "usage":{"output_tokens":5}},
            {"type":"message_stop"}], {}))
        self.assertEqual(result[2]["choices"][0]["delta"]["tool_calls"][0]["function"]["arguments"], "{}")

    def test_usage_details_preserved_across_protocols(self):
        from fleet import messages

        # 1) OpenAI Responses -> Chat Completions SSE preserves cached_tokens + reasoning_tokens
        resp_stream = io.BytesIO(sse(
            {"type": "response.created"},
            {"type": "response.output_text.delta", "delta": "ok"},
            {"type": "response.completed", "response": {"usage": {
                "input_tokens": 1200,
                "output_tokens": 350,
                "total_tokens": 1550,
                "input_tokens_details": {"cached_tokens": 900},
                "output_tokens_details": {"reasoning_tokens": 280},
            }}},
        ))
        resp_usage = {}
        resp_chunks = list(chunks(resp_stream, True, resp_usage))
        self.assertEqual(resp_usage["prompt_tokens"], 1200)
        self.assertEqual(resp_usage["completion_tokens"], 350)
        self.assertEqual(resp_usage["prompt_tokens_details"], {"cached_tokens": 900})
        self.assertEqual(resp_usage["completion_tokens_details"], {"reasoning_tokens": 280})
        self.assertEqual(resp_chunks[-1]["usage"]["completion_tokens_details"], {"reasoning_tokens": 280})

        # 2) OpenAI Chat Completions passthrough preserves prompt/completion token details
        chat_stream = io.BytesIO(sse(
            {"model": "m", "choices": [{"index": 0, "delta": {"content": "ok"}, "finish_reason": "stop"}],
             "usage": {
                 "prompt_tokens": 500, "completion_tokens": 120, "total_tokens": 620,
                 "prompt_tokens_details": {"cached_tokens": 400},
                 "completion_tokens_details": {"reasoning_tokens": 80},
             }},
        ) + b"data: [DONE]\n\n")
        chat_usage = {}
        list(chunks(chat_stream, False, chat_usage))
        self.assertEqual(chat_usage["prompt_tokens_details"], {"cached_tokens": 400})
        self.assertEqual(chat_usage["completion_tokens_details"], {"reasoning_tokens": 80})

        # 3) Anthropic Messages preserves cache_read_input_tokens and cache_creation_input_tokens
        msg_usage = {}
        list(messages.chunks([
            {"type": "message_start", "message": {"usage": {
                "input_tokens": 100, "cache_read_input_tokens": 75, "cache_creation_input_tokens": 25,
            }}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "ok"}},
            {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 20}},
            {"type": "message_stop"},
        ], msg_usage))
        self.assertEqual(msg_usage["prompt_tokens"], 200)
        self.assertEqual(msg_usage["prompt_tokens_details"], {"cached_tokens": 75, "cache_write_tokens": 25})

    def test_standalone_overlay_omitting_round_1_t0_uses_installation_policy(self):
        cfg = tomllib.loads(
            self.config
            + '\n"round:1:heavy" = ["second/backup:medium"]\n'
            + '"round:1:t0" = ["first/primary:high"]\n'
        )
        overlay = tomllib.loads(
            self.config
            + '\n"round:1:heavy" = ["second/backup:medium"]\n'
        )
        reg = Registry(self.root / "t0-overlay", cfg)
        routes = reg.routes("round:1:t0", cfg, overlay)
        self.assertEqual([(c.provider, c.model, c.reasoning) for c in routes], [("first", "primary", "high")])
