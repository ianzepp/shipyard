"""End-to-end tests for the shipyard API seam."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "scripts" / "lib"))
import gh_tokens
import models


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self):
        path = urlsplit(self.path)
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode()
        self.server.calls.append((self.command, self.path, dict(self.headers), body))
        if path.path == '/external-link':
            self.send_response(200)
            self.send_header('Link', '<http://localhost:%d/thing>; rel="next"' % self.server.server_port)
            self.end_headers()
            self.wfile.write(b'[]')
            return
        if path.path == '/external-redirect':
            self.send_response(302)
            self.send_header('Location', 'http://localhost:%d/thing' % self.server.server_port)
            self.end_headers()
            return
        if path.path == '/raw-log':
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(b'\x1b[31mERROR\x1b[0m\nline 2\n')
            return
        if path.path == '/binary':
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.end_headers()
            self.wfile.write(b'\x89PNG\r\n\x1a\n\xff\x00\xfe')
            return
        if path.path == '/no-content':
            self.send_response(204)
            self.end_headers()
            return
        if path.path == '/rate-limit':
            self.send_response(429)
            self.send_header('Retry-After', '120')
            self.end_headers()
            self.wfile.write(b'{"message":"secondary rate limit"}')
            return
        if path.path.startswith('/error/'):
            code = int(path.path.rsplit('/', 1)[1])
            self.send_response(code)
            self.end_headers()
            self.wfile.write(('error ' + self.headers.get('Authorization', '') + ' write-secret').encode())
            return
        if path.path == '/fallback' and self.headers.get('Authorization') == 'Bearer read-secret':
            self.send_response(403)
            self.end_headers()
            self.wfile.write(b'forbidden')
            return
        if path.path in ('/pages', '/objects'):
            page = int(parse_qs(path.query).get('page', ['1'])[0])
            payload = {"items": [page]} if path.path == "/objects" else [page]
            self.send_response(200)
            if page < 3:
                self.send_header('Link', f'<http://127.0.0.1:{self.server.server_port}{path.path}?page={page + 1}>; rel="next"')
        else:
            payload = {'method': self.command, 'path': self.path, 'body': json.loads(body) if body else None,
                       'auth': self.headers.get('Authorization'), 'accept': self.headers.get('Accept'),
                       'custom': self.headers.get('X-Test')}
            self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    do_GET = do_POST = do_PATCH = do_DELETE = respond


class ShipyardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.server.calls = []
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def setUp(self):
        self.server.calls.clear()
        gh_tokens._read_token_disabled = False

    def cli(self, *args, inp=None, env=None):
        environ = dict(os.environ, SHIPYARD_API_URL=self.url, GH_TOKEN='write-secret')
        environ.pop('SHIPYARD_API_TOKEN', None)
        if env:
            environ.update(env)
        return subprocess.run([str(HERE / 'shipyard'), 'api', *args], input=inp, text=True,
                              capture_output=True, env=environ)

    def result(self, *args, **kwargs):
        p = self.cli(*args, **kwargs)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_methods_fields_and_query(self):
        obj = self.result('/thing', '-H', 'X-Test: hello')
        self.assertEqual((obj['method'], obj['accept'], obj['custom']), ('GET', 'application/vnd.github+json', 'hello'))
        obj = self.result('thing', '-f', 'labels[]=a', '-f', 'labels[]=b', '-f', 'name=123',
                          '-F', 'issue_id=123', '-F', 'enabled=true', '-F', 'no=false', '-F', 'nil=null')
        self.assertEqual(obj['method'], 'POST')
        mixed = self.result('thing', '-F', 'vals[]=1', '-f', 'vals[]=2', '-F', 'vals[]=3')
        self.assertEqual(mixed['body'], {'vals': [1, '2', 3]})
        self.assertEqual(obj['body'], {'labels': ['a', 'b'], 'name': '123', 'issue_id': 123,
                                       'enabled': True, 'no': False, 'nil': None})
        self.assertEqual(self.result('thing', '-H', 'accept: application/octet-stream')['accept'],
                         'application/octet-stream')
        for flag in (('-X', 'PATCH'), ('--method=DELETE',)):
            self.assertEqual(self.result('thing', *flag)['method'], flag[-1].split('=')[-1])
        obj = self.result('thing?existing=1', '-X', 'GET', '-f', 'q=a & b', '-f', 'labels[]=x', '-f', 'labels[]=y')
        self.assertIsNone(obj['body'])
        self.assertEqual(parse_qs(urlsplit(obj['path']).query), {'existing': ['1'], 'q': ['a & b'], 'labels[]': ['x', 'y']})

    def test_input_and_typed_file(self):
        self.assertEqual(self.result('thing', '--input', '-', inp='{"raw": 7}')['body'], {'raw': 7})
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf8') as f:
            f.write('file contents'); f.flush()
            self.assertEqual(self.result('thing', '-F', 'text=@' + f.name, '-F', 'text2=@-', inp='stdin')['body'],
                             {'text': 'file contents', 'text2': 'stdin'})
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf8') as f:
            f.write('{"file": true}'); f.flush()
            self.assertEqual(self.result('thing', '--input', f.name)['body'], {'file': True})
        obj = self.result('thing', '--input', '-', '-f', 'q=yes', inp='{"raw": 7}')
        self.assertEqual(obj['body'], {'raw': 7})
        self.assertEqual(parse_qs(urlsplit(obj['path']).query), {'q': ['yes']})

    def test_pagination_and_jq(self):
        self.assertEqual(self.result('pages', '--paginate'), [1, 2, 3])
        self.assertEqual(self.result('pages', '--paginate', '--slurp'), [[1], [2], [3]])
        if shutil.which('jq'):
            p = self.cli('pages', '--paginate', '-q', '.[]')
            self.assertEqual((p.returncode, p.stdout), (0, '1\n2\n3\n'), p.stderr)
            p = self.cli('objects', '--paginate', '-q', '.items[]')
            self.assertEqual((p.returncode, p.stdout), (0, '1\n2\n3\n'), p.stderr)

    def test_auth_and_errors(self):
        self.assertEqual(self.result('thing')['auth'], 'Bearer write-secret')
        self.assertEqual(self.result('thing', env={'SHIPYARD_API_TOKEN': 'forge-secret'})['auth'], 'Bearer forge-secret')
        for code in (404, 422, 500):
            p = self.cli(f'error/{code}', env={'SHIPYARD_API_TOKEN': 'forge-secret'})
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(f'HTTP {code}:', p.stderr)
            self.assertNotIn('forge-secret', p.stderr + p.stdout)
            self.assertNotIn('write-secret', p.stderr + p.stdout)

    def test_hub_compat_flags_binary_no_content_and_retry_after(self):
        # --allow-escape-sequences preserves ANSI escape codes verbatim
        p = self.cli('--allow-escape-sequences', 'raw-log')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout, '\x1b[31mERROR\x1b[0m\nline 2\n')

        # Raw non-UTF-8 binary payload (e.g. release asset download)
        environ = dict(os.environ, SHIPYARD_API_URL=self.url, GH_TOKEN='write-secret')
        environ.pop('SHIPYARD_API_TOKEN', None)
        pb = subprocess.run([str(HERE / 'shipyard'), 'api', '-H', 'Accept: application/octet-stream', 'binary'],
                            capture_output=True, env=environ)
        self.assertEqual(pb.returncode, 0, pb.stderr)
        self.assertEqual(pb.stdout, b'\x89PNG\r\n\x1a\n\xff\x00\xfe')

        # HTTP 204 No Content works plain and with --paginate / -q
        p204 = self.cli('-X', 'POST', 'no-content')
        self.assertEqual((p204.returncode, p204.stdout), (0, ''), p204.stderr)
        p204_pag = self.cli('--paginate', 'no-content')
        self.assertEqual((p204_pag.returncode, p204_pag.stdout), (0, ''), p204_pag.stderr)

        # --include prints status line and headers before body
        pinc = self.cli('-i', 'raw-log')
        self.assertEqual(pinc.returncode, 0, pinc.stderr)
        self.assertTrue(pinc.stdout.startswith('HTTP/1.1 200 '))
        self.assertIn('Content-Type: text/plain\n', pinc.stdout)
        self.assertIn('\n\n\x1b[31mERROR\x1b[0m\nline 2\n', pinc.stdout)

        # --silent suppresses stdout
        psil = self.cli('--silent', 'thing')
        self.assertEqual((psil.returncode, psil.stdout), (0, ''), psil.stderr)

        # Retry-After header is surfaced on stderr for rate-limit parsers (e.g. hub gh_auth)
        prl = self.cli('rate-limit')
        self.assertNotEqual(prl.returncode, 0)
        self.assertIn('HTTP 429:', prl.stderr)
        self.assertIn('Retry-After: 120', prl.stderr)

        # Invalid SHIPYARD_API_TIMEOUT fails cleanly
        pbad = self.cli('thing', env={'SHIPYARD_API_TIMEOUT': '0'})
        self.assertNotEqual(pbad.returncode, 0)
        self.assertIn('SHIPYARD_API_TIMEOUT', pbad.stderr)

    def test_cross_origin_links_and_redirects_do_not_leak_auth(self):
        for path, flags in (('external-link', ('--paginate',)), ('external-redirect', ())):
            self.server.calls.clear()
            p = self.cli(path, *flags)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn('different origin', p.stderr)
            self.assertEqual(len(self.server.calls), 1)
            self.assertNotIn('write-secret', p.stderr)

    def test_default_passthrough(self):
        with tempfile.TemporaryDirectory() as d:
            gh = Path(d) / 'gh'
            gh.write_text('#!/usr/bin/env python3\nimport json,sys\nprint(json.dumps(sys.argv[1:]))\n')
            gh.chmod(0o755)
            env = dict(os.environ, PATH=d + os.pathsep + os.environ['PATH'])
            env.pop('SHIPYARD_API_URL', None)
            p = subprocess.run([str(HERE / 'shipyard'), 'api', '--unknown', 'endpoint', '-f', 'x=y'],
                               env=env, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(p.stdout), ['api', '--unknown', 'endpoint', '-f', 'x=y'])

    def test_forge_token_read_routing_and_fallback(self):
        env = {'SHIPYARD_API_URL': self.url, 'GH_TOKEN': 'write-secret',
               'GH_READ_TOKEN': 'read-secret', 'SHIPYARD_API_TOKEN': 'forge-secret'}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(json.loads(gh_tokens.run_gh(['api', 'thing']))['auth'], 'Bearer read-secret')
            self.assertFalse(gh_tokens._read_token_disabled)
            self.assertEqual(json.loads(gh_tokens.run_gh(['api', 'thing', '-f', 'x=y']))['auth'], 'Bearer forge-secret')
            self.server.calls.clear()
            self.assertEqual(json.loads(gh_tokens.run_gh(['api', 'fallback']))['auth'], 'Bearer forge-secret')
            self.assertEqual([c[2].get('Authorization') for c in self.server.calls],
                             ['Bearer read-secret', 'Bearer forge-secret'])
            self.assertTrue(gh_tokens._read_token_disabled)
            self.assertEqual(json.loads(gh_tokens.run_gh(['api', 'thing']))['auth'], 'Bearer forge-secret')

    def test_forge_token_fallback_without_gh_token(self):
        env = {'SHIPYARD_API_URL': self.url, 'GH_READ_TOKEN': 'read-secret',
               'SHIPYARD_API_TOKEN': 'forge-secret'}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(json.loads(gh_tokens.run_gh(['api', 'fallback']))['auth'], 'Bearer forge-secret')
            self.assertEqual([c[2].get('Authorization') for c in self.server.calls],
                             ['Bearer read-secret', 'Bearer forge-secret'])
            self.assertTrue(gh_tokens._read_token_disabled)

    def test_read_token_equal_to_gh_token_still_overrides_forge_token(self):
        env = {'SHIPYARD_API_URL': self.url, 'GH_TOKEN': 'read-secret',
               'GH_READ_TOKEN': 'read-secret', 'SHIPYARD_API_TOKEN': 'forge-secret'}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(json.loads(gh_tokens.run_gh(['api', 'thing']))['auth'], 'Bearer read-secret')

    def test_copied_tools_resolution_and_redirect_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp) / "scripts"
            tools.mkdir()
            cli = (Path(tmp) / "shipyard").resolve()
            cli.write_text("#!/bin/sh\nexit 0\n")
            cli.chmod(0o755)
            with mock.patch.dict(os.environ, {"ORG_TOOLS": str(tools), "SHIPYARD_API_URL": self.url}, clear=True):
                self.assertEqual(gh_tokens.shipyard_cli(), str(cli))
                cli.unlink()
                self.assertEqual(gh_tokens.shipyard_cli(), str(cli))
                with self.assertRaises(FileNotFoundError):
                    gh_tokens.run_gh(["api", "thing"])
            with mock.patch.dict(os.environ, {"SHIPYARD_CLI": "gh", "SHIPYARD_API_URL": self.url}, clear=True):
                self.assertTrue(os.path.isabs(gh_tokens.shipyard_cli()))
                with self.assertRaises(FileNotFoundError):
                    gh_tokens.run_gh(["api", "thing"])
            with mock.patch.dict(os.environ, {"ORG_TOOLS": str(tools)}, clear=True):
                self.assertEqual(gh_tokens.shipyard_cli(), "gh")

    def test_agent_dispatches_workflows_via_rest(self):
        source = (HERE / "scripts" / "agent" / "run-agent").read_text()
        block = source[source.index('if [ "${DISPATCH_CI:-0}" = 1 ]; then'):source.index('OUTCOME=pr')]
        for workflow in ("studio-ci.yml", "ci.yml"):
            with self.subTest(workflow=workflow), tempfile.TemporaryDirectory() as tmp:
                workflows = Path(tmp) / ".github" / "workflows"
                workflows.mkdir(parents=True)
                (workflows / workflow).touch()
                self.server.calls.clear()
                env = dict(os.environ, DISPATCH_CI="1", REPO="org/repo", BRANCH="shipyard/issue-7",
                           SHIPYARD_CLI=str(HERE / "shipyard"), SHIPYARD_API_URL=self.url,
                           SHIPYARD_API_TOKEN="dispatch-token")
                p = subprocess.run(["bash", "-c", 'say() { echo "$*" >&2; };\n' + block],
                                   cwd=tmp, env=env, capture_output=True, text=True)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(len(self.server.calls), 1)
                method, path, headers, body = self.server.calls[0]
                self.assertEqual((method, path), ("POST", f"/repos/org/repo/actions/workflows/{workflow}/dispatches"))
                self.assertEqual(headers["Authorization"], "Bearer dispatch-token")
                self.assertEqual(json.loads(body), {"ref": "shipyard/issue-7"})

    def test_review_post_uses_redirect_and_forge_token(self):
        import importlib.machinery
        import importlib.util
        path = HERE / "scripts" / "review" / "post-review"
        loader = importlib.machinery.SourceFileLoader("redirect_post_review", str(path))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        post = importlib.util.module_from_spec(spec)
        loader.exec_module(post)
        env = {"SHIPYARD_API_URL": self.url, "SHIPYARD_API_TOKEN": "default", "GH_TOKEN": "write-secret"}
        with mock.patch.dict(os.environ, env, clear=True):
            result = post.gh_api("repos/org/repo/pulls/12/reviews", {"event": "COMMENT"}, "review-token")
        self.assertEqual(result.returncode, 0, result.stderr)
        method, path, headers, body = self.server.calls[-1]
        self.assertEqual((method, path), ("POST", "/repos/org/repo/pulls/12/reviews"))
        self.assertEqual(headers["Authorization"], "Bearer default")
        self.assertEqual(json.loads(body), {"event": "COMMENT"})
        with mock.patch.dict(os.environ, {"SHIPYARD_API_URL": self.url}, clear=True):
            result = post.gh_api("repos/org/repo/pulls/12/reviews", {"event": "COMMENT"}, "review-token")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.server.calls[-1][2]["Authorization"], "Bearer review-token")

    def test_gh_tokens_routing_fallback_and_scrub(self):
        env = {'SHIPYARD_API_URL': self.url, 'GH_TOKEN': 'write-secret', 'GH_READ_TOKEN': 'read-secret'}
        with mock.patch.dict(os.environ, env, clear=True):
            obj = json.loads(gh_tokens.run_gh(['api', 'fallback']))
            self.assertEqual(obj['auth'], 'Bearer write-secret')
            self.assertEqual([c[2].get('Authorization') for c in self.server.calls],
                             ['Bearer read-secret', 'Bearer write-secret'])
            self.assertTrue(gh_tokens._read_token_disabled)
            obj = json.loads(gh_tokens.run_gh(['api', 'thing', '-f', 'x=y']))
            self.assertEqual(obj['auth'], 'Bearer write-secret')
        self.assertEqual(gh_tokens.scrub_env({'SHIPYARD_API_TOKEN': 'secret', 'PATH': 'ok'}), {'PATH': 'ok'})
        cfg = models.ProviderConfig(name="test")
        self.assertNotIn('SHIPYARD_API_TOKEN', models.build_provider_env(cfg, {'SHIPYARD_API_TOKEN': 'secret'}))


class ForgeInvocationGuard(unittest.TestCase):
    @staticmethod
    def forbidden(text):
        import re
        # Covers shell invocations and the literal argument vectors used by Python
        # wrappers/subprocess calls (also inside shell heredocs).
        text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        shell = r"\bgh\s+(?:(?:-R|--repo)\s+\S+\s+)?(?:issue|pr|workflow|label)\b"
        vector = r'''(?:\[\s*["']gh["']\s*,\s*|\b(?:gh|gh_json|run_gh)\s*\(\s*\[?\s*)["'](?:issue|pr|workflow|label)["']'''
        direct_api = r"(?:^|[;|&($]\s*)gh\s+api\b"
        if re.search(shell + "|" + vector + "|" + direct_api, text, re.MULTILINE):
            return True
        # Also catch literal vectors with global flags before the subcommand.
        import ast
        try:
            tree = ast.parse(text)
        except SyntaxError:  # Shell scripts, including their heredocs, are covered above.
            return False
        banned = {"issue", "pr", "workflow", "label"}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            first = node.args[0]
            if len(node.args) > 1 and isinstance(first, ast.Constant) and first.value == "api" and isinstance(node.args[1], ast.Constant) and node.args[1].value == "graphql":
                return True
            if isinstance(first, (ast.List, ast.Tuple)):
                values = [v.value if isinstance(v, ast.Constant) else None for v in first.elts]
                if values and values[0] == "gh" and any(v in banned | {"api"} for v in values[1:] if isinstance(v, str)):
                    return True
                if values[:2] == ["api", "graphql"]:
                    return True
                if isinstance(node.func, ast.Attribute) and node.func.attr == "run_gh" and values and values[0] in banned:
                    return True
        return False

    def test_detector_catches_shell_and_python_calls(self):
        for bad in ('gh pr view 1', 'gh("issue", "list")', '["gh", "label", "create"]',
                    'run_gh(["workflow", "run"])', 'gh_json(\n "pr", "view")',
                    'gh -R org/repo pr view 1', 'subprocess.run(["gh", "-R", repo, "pr", "view"])',
                    'gh api repos/o/r', 'gh("api", "graphql")'):
            with self.subTest(bad=bad):
                self.assertTrue(self.forbidden(bad))
        self.assertFalse(self.forbidden('# gh pr view 1\ngh("api", "repos/x")'))

    def test_production_scripts_use_rest_not_gh_subcommands(self):
        bad = []
        for path in (HERE / "scripts").rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or path.name.startswith("test_") or path.name.endswith("_test.py"):
                continue
            try:
                text = path.read_text()
            except UnicodeDecodeError:
                continue
            if self.forbidden(text):
                bad.append(str(path.relative_to(HERE)))
        self.assertEqual(bad, [])


if __name__ == '__main__':
    unittest.main()
