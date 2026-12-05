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


if __name__ == '__main__':
    unittest.main()
