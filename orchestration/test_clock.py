import base64
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
loader = importlib.machinery.SourceFileLoader('clock', str(ROOT / 'clock'))
spec = importlib.util.spec_from_loader(loader.name, loader)
clock = importlib.util.module_from_spec(spec)
loader.exec_module(clock)


def timestamp(seconds):
    return (clock.NOW - dt.timedelta(seconds=seconds)).isoformat()


def content(text):
    return {'content': base64.b64encode(text.encode()).decode()}


class CadenceTests(unittest.TestCase):
    def run_cadence(self, runs, force=False):
        calls = []
        def api(endpoint, method='GET', body=None, **kw):
            calls.append((endpoint, method, body))
            if '/contents/' in endpoint:
                return content('[workflows."job.yml"]\nevery="1h"\nref="stable"\n')
            if '/runs?' in endpoint:
                return {'workflow_runs': runs}
        with patch.object(clock, 'api', side_effect=api):
            clock.cadence('o/r', False, force)
        return [c for c in calls if c[1] == 'POST']

    def test_inherited_schedule_and_repo_disable(self):
        def api(endpoint, method='GET', body=None, **kw):
            if 'repos/o/.github/contents/' in endpoint:
                return content('[workflows."job.yml"]\nevery="1h"\n')
            if '/contents/' in endpoint:
                return content('[workflows."job.yml"]\nenabled=false\n')
            self.fail(f'unexpected call: {endpoint}')
        with patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': ''}), patch.object(clock, 'api', side_effect=api):
            cfg = clock.read_repo_config('o/r')
            self.assertEqual(cfg['workflows']['job.yml'], {'every': '1h', 'enabled': False})
            clock.cadence('o/r', False, False, cfg=cfg)

    def test_due_never_active_not_due_force_and_ref(self):
        run = lambda seconds, status='completed', conclusion='success', ref='stable': {
            'created_at': timestamp(seconds), 'status': status, 'conclusion': conclusion, 'head_branch': ref}
        self.assertEqual(len(self.run_cadence([])), 1)
        self.assertEqual(len(self.run_cadence([run(4000)])), 1)
        self.assertEqual(len(self.run_cadence([run(20)])), 0)
        self.assertEqual(len(self.run_cadence([run(20)], True)), 1)
        for status in clock.ACTIVE:
            self.assertEqual(len(self.run_cadence([run(5000, status)], True)), 0)
        self.assertEqual(len(self.run_cadence([run(20, conclusion='skipped')])), 1)
        self.assertEqual(len(self.run_cadence([run(20, ref='other')])), 1)

    def test_isolation_and_missing_config(self):
        calls = []
        def api(endpoint, method='GET', body=None, **kw):
            calls.append((endpoint, method))
            if '/contents/' in endpoint:
                return content('[workflows."bad.yml"]\nevery="invalid"\n[workflows."broken.yml"]\nevery="1h"\n[workflows."good.yml"]\nevery="1h"\n')
            if 'broken.yml' in endpoint:
                raise clock.APIError('broken')
            if '/runs?' in endpoint:
                return {'workflow_runs': []}
        with patch.object(clock, 'api', side_effect=api):
            clock.cadence('o/r', False, False)
        self.assertTrue(any('good.yml/dispatches' in url for url, _ in calls))
        with patch.object(clock, 'api', return_value=None):
            clock.cadence('o/r', False, False)


class SweepTests(unittest.TestCase):
    def setup_data(self):
        self.prs = [self.pr(11, 1), self.pr(12, 2), self.pr(13, 3)]
        self.issues = [{'number': 4, 'updated_at': timestamp(1000), 'labels': [{'name': 'status:pick'}, {'name': 'status:claimed'}]}]
        self.linked = {4: {'state': 'open', 'labels': [{'name': 'status:pick'}]}, 1: {'state': 'closed', 'labels': []}, 2: {'state': 'open', 'labels': []},
                       3: {'state': 'open', 'labels': [{'name': 'status:pick'}]}}
        self.available = {'status-pick.yml', 'pr-reconcile.yml'}
        self.runs = {}
        self.calls = []

    def pr(self, number, issue):
        return {'number': number, 'created_at': timestamp(700), 'draft': False, 'labels': [],
                'head': {'ref': f'shipyard/issue-{issue}', 'repo': {'full_name': 'o/r'}}}

    def api(self, endpoint, method='GET', body=None, **kw):
        self.calls.append((endpoint, method, body))
        if method != 'GET':
            return None
        if '/pulls?' in endpoint:
            return self.prs
        if '/issues?' in endpoint:
            return self.issues
        if '/issues/' in endpoint:
            return self.linked[int(endpoint.rsplit('/', 1)[1])]
        if '/runs?' in endpoint:
            wf = endpoint.split('/workflows/')[1].split('/')[0]
            return {'workflow_runs': self.runs.get(wf, [])}
        if '/workflows/' in endpoint:
            return {} if endpoint.rsplit('/', 1)[1] in self.available else None
        raise AssertionError(endpoint)

    def run_sweep(self, dry=False):
        with patch.object(clock, 'api', side_effect=self.api):
            clock.sweep('o/r', dry)

    def test_all_sweeps(self):
        self.setup_data()
        self.run_sweep()
        writes = [(e, m, b) for e, m, b in self.calls if m != 'GET']
        self.assertEqual(len(writes), 5)
        self.assertTrue(any('/issues/11/labels' in e and b == {'labels': ['status:stuck']} for e, m, b in writes))
        self.assertTrue(any('/issues/12/labels' in e for e, m, b in writes))
        self.assertTrue(any('pr-reconcile.yml/dispatches' in e and b['inputs'] == {'pr': '13'} for e, m, b in writes))
        self.assertTrue(any(m == 'DELETE' and '/issues/4/labels/status%3Aclaimed' in e for e, m, b in writes))
        self.assertTrue(any('status-pick.yml/dispatches' in e and b['inputs'] == {'issue': '4'} for e, m, b in writes))

    def test_failed_pick_dispatch_restores_claim_and_retries(self):
        self.setup_data()
        original = self.api
        failures = {'remaining': 1}

        def failing_dispatch(endpoint, method='GET', body=None, **kw):
            issue = self.issues[0]
            if method == 'GET' and '/issues?' in endpoint:
                self.calls.append((endpoint, method, body))
                return [issue] if {'status:pick', 'status:claimed'} <= clock.labels(issue) else []
            if method == 'DELETE' and endpoint.endswith('/issues/4/labels/status%3Aclaimed'):
                issue['labels'] = [label for label in issue['labels'] if label['name'] != 'status:claimed']
            if method == 'POST' and endpoint.endswith('/issues/4/labels'):
                issue['labels'].extend({'name': label} for label in body['labels'])
                issue['updated_at'] = timestamp(0)
            if '/status-pick.yml/dispatches' in endpoint and method == 'POST' and failures['remaining']:
                failures['remaining'] -= 1
                self.calls.append((endpoint, method, body))
                self.assertNotIn('status:claimed', clock.labels(issue))
                raise clock.APIError('HTTP 500')
            return original(endpoint, method=method, body=body, **kw)

        with patch.object(clock, 'api', side_effect=failing_dispatch):
            clock.sweep('o/r', False)
            writes = [(e, m, b) for e, m, b in self.calls if m != 'GET']
            self.assertTrue(any(m == 'DELETE' and '/issues/4/labels/status%3Aclaimed' in e for e, m, b in writes))
            self.assertTrue(any(m == 'POST' and e.endswith('/issues/4/labels') and b == {'labels': ['status:claimed']} for e, m, b in writes))
            self.assertIn('status:claimed', clock.labels(self.issues[0]))

            # The restored label makes the issue eligible again once it becomes stale.
            self.issues[0]['updated_at'] = timestamp(1000)
            self.calls.clear()
            clock.sweep('o/r', False)
        writes = [(e, m, b) for e, m, b in self.calls if m != 'GET']
        self.assertTrue(any(m == 'DELETE' and '/issues/4/labels/status%3Aclaimed' in e for e, m, b in writes))
        self.assertTrue(any('status-pick.yml/dispatches' in e and b['inputs'] == {'issue': '4'} for e, m, b in writes))
        self.assertNotIn('status:claimed', clock.labels(self.issues[0]))

    def test_absent_workflows_and_dry_run(self):
        self.setup_data()
        self.available.clear()
        self.run_sweep()
        self.assertFalse(any('/dispatches' in e for e, _, _ in self.calls))
        self.calls.clear()
        self.run_sweep(True)
        self.assertFalse(any(m != 'GET' for _, m, _ in self.calls))

    def test_busy_forks_drafts_age_and_managed_pr(self):
        self.setup_data()
        self.prs = [self.pr(20, 4), self.pr(21, 3), self.pr(22, 3), self.pr(23, 3)]
        self.prs[0]['draft'] = True
        self.prs[1]['head']['repo']['full_name'] = 'fork/r'
        self.prs[2]['draft'] = True
        self.prs[3]['created_at'] = timestamp(50)
        self.runs['agent.yml'] = [{'status': 'in_progress'}]
        self.run_sweep()
        self.assertFalse(any(m != 'GET' for _, m, _ in self.calls))
        self.runs.clear()
        self.calls.clear()
        self.run_sweep()
        self.assertFalse(any('/issues/4/labels' in e for e, _, _ in self.calls))
        self.assertFalse(any('/dispatches' in e for e, _, _ in self.calls))

    def test_reconcile_busy_does_not_block_claim_recovery(self):
        self.setup_data()
        self.prs = []
        self.runs['pr-reconcile.yml'] = [{'status': 'queued'}]
        self.run_sweep()
        self.assertTrue(any(m == 'DELETE' for _, m, _ in self.calls))

    def test_all_guards(self):
        self.setup_data()
        self.prs = [self.pr(30, 3), self.pr(31, 3), self.pr(32, 3), self.pr(33, 3), self.pr(34, 3)]
        self.prs[0]['labels'] = [{'name': 'status:stuck'}]
        self.prs[1]['labels'] = [{'name': 'needs:human'}]
        self.prs[2]['draft'] = True
        self.prs[3]['head']['ref'] = 'other/issue-3'
        self.prs[4]['head']['repo'] = None
        self.issues = [
            {'number': 5, 'updated_at': timestamp(900), 'labels': [{'name': 'status:pick'}, {'name': 'status:claimed'}]},
            {'number': 6, 'updated_at': timestamp(2000), 'labels': [{'name': 'status:pick'}]},
            {'number': 7, 'updated_at': timestamp(2000), 'labels': [{'name': 'status:pick'}, {'name': 'status:claimed'}], 'pull_request': {}},
        ]
        self.run_sweep()
        self.assertFalse(any(m != 'GET' for _, m, _ in self.calls))

    def test_failed_issue_read_does_not_label_orphan(self):
        self.setup_data()
        self.prs = [self.pr(40, 99)]
        self.issues = []
        self.linked[99] = None
        original = self.api
        def failing_api(endpoint, *args, **kwargs):
            if endpoint.endswith('/issues/99'):
                raise clock.APIError('HTTP 403')
            return original(endpoint, *args, **kwargs)
        with patch.object(clock, 'api', side_effect=failing_api):
            clock.sweep('o/r', False)
        self.assertFalse(any(m != 'GET' for _, m, _ in self.calls))

    def test_pagination(self):
        calls = []
        def api(endpoint, **kwargs):
            calls.append(endpoint)
            return list(range(100)) if endpoint.endswith('&page=1') else [100]
        with patch.object(clock, 'api', side_effect=api):
            self.assertEqual(len(clock.pages('repos/o/r/pulls?per_page=100')), 101)
        self.assertEqual(len(calls), 2)

    def test_drain_mode_keeps_pr_reconcile_and_claim_cleanup_without_dispatching_pick(self):
        for label, imp, cfg in (
            ('repos_file_false', False, {'repo': {'implement': True}}),
            ('repo_config_false', True, {'repo': {'implement': False}}),
        ):
            with self.subTest(label=label):
                self.setup_data()
                with patch.object(clock, 'api', side_effect=self.api):
                    clock.sweep('o/r', False, implement=imp, cfg=cfg)
                writes = [(e, m, b) for e, m, b in self.calls if m != 'GET']
                self.assertTrue(any('pr-reconcile.yml/dispatches' in e and b['inputs'] == {'pr': '13'} for e, m, b in writes))
                self.assertTrue(any(m == 'DELETE' and '/issues/4/labels/status%3Aclaimed' in e for e, m, b in writes))
                self.assertFalse(any('status-pick.yml/dispatches' in e for e, m, b in writes))

    def test_main_config_error_and_invalid_implement_still_reconcile_prs_fail_closed_on_pick(self):
        # 1. Invalid [repo].implement = "no" -> exit 1, still sweeps PRs, blocks status-pick dispatch.
        self.setup_data()
        with patch.object(clock, 'read_repo_config', return_value={'repo': {'implement': 'no'}}), \
             patch.object(clock, 'api', side_effect=self.api), \
             patch.object(sys, 'argv', ['clock', '--repo', 'o/r', '--no-cadence']):
            rc = clock.main()
        self.assertEqual(rc, 1)
        writes = [(e, m, b) for e, m, b in self.calls if m != 'GET']
        self.assertTrue(any('pr-reconcile.yml/dispatches' in e for e, m, b in writes))
        self.assertFalse(any('status-pick.yml/dispatches' in e for e, m, b in writes))

        # 2. Config API error -> exit 1, still sweeps PRs, fails closed on status-pick dispatch.
        self.setup_data()
        with patch.object(clock, 'read_repo_config', side_effect=clock.APIError('HTTP 500')), \
             patch.object(clock, 'api', side_effect=self.api), \
             patch.object(sys, 'argv', ['clock', '--repo', 'o/r', '--no-cadence']):
            rc = clock.main()
        self.assertEqual(rc, 1)
        writes = [(e, m, b) for e, m, b in self.calls if m != 'GET']
        self.assertTrue(any('pr-reconcile.yml/dispatches' in e for e, m, b in writes))
        self.assertFalse(any('status-pick.yml/dispatches' in e for e, m, b in writes))

        # 3. Missing config.toml ({}) -> exit 0, allows normal status-pick recovery dispatch.
        self.setup_data()
        with patch.object(clock, 'read_repo_config', return_value={}), \
             patch.object(clock, 'api', side_effect=self.api), \
             patch.object(sys, 'argv', ['clock', '--repo', 'o/r', '--no-cadence']):
            rc = clock.main()
        self.assertEqual(rc, 0)
        writes = [(e, m, b) for e, m, b in self.calls if m != 'GET']
        self.assertTrue(any('status-pick.yml/dispatches' in e for e, m, b in writes))


class DiscoveryTests(unittest.TestCase):
    def test_sources_flags_validation_and_deduplication(self):
        from argparse import Namespace
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'repos.toml'
            path.write_text('[repos."o/a"]\nclock=false\nreconciler=true\nimplement=false\n[repos."o/b"]\nenabled=false\n[repos."o/c"]\nreconciler=false\n')
            args = Namespace(repo=['o/a'], repos_file=str(path))
            with patch.dict(os.environ, {'SHIPYARD_REPOS': 'o/d, o/a'}):
                self.assertEqual(clock.repositories(args), {'o/a': (True, True, False), 'o/c': (True, False, True), 'o/d': (True, True, True)})
            path.write_text('repos=["o/e", "o/f"]')
            args.repo = []
            with patch.dict(os.environ, {'SHIPYARD_REPOS': ''}):
                self.assertEqual(set(clock.repositories(args)), {'o/e', 'o/f'})
                path.write_text('[repos."o/e"]\nclock="yes"')
                with self.assertRaises(ValueError):
                    clock.repositories(args)
                path.write_text('[repos."o/e"]\nimplement="no"')
                with self.assertRaises(ValueError):
                    clock.repositories(args)
                path.write_text('repos=["../bad"]')
                with self.assertRaises(ValueError):
                    clock.repositories(args)


class LiveTests(unittest.TestCase):
    def test_cli_via_http(self):
        calls = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                calls.append((self.command, self.path, self.headers.get('Authorization')))
                if '/missing/' in self.path:
                    self.send_response(404)
                    self.end_headers()
                    return
                if '/contents/' in self.path:
                    obj = content('[workflows."job.yml"]\nevery="1h"\n')
                else:
                    obj = {'workflow_runs': []}
                data = json.dumps(obj).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(data)
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                calls.append((self.command, self.path, body))
                self.send_response(204)
                self.end_headers()
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            env = {**os.environ, 'SHIPYARD_API_URL': f'http://127.0.0.1:{server.server_port}', 'SHIPYARD_API_TOKEN': 'token', 'SHIPYARD_REPOS': ''}
            result = subprocess.run([str(ROOT / 'clock'), '--repo', 'o/r', '--no-sweep'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(any(c[0] == 'POST' and c[2] == {'ref': 'main', 'inputs': {}} for c in calls))
            self.assertTrue(any(c[0] == 'GET' and c[2] == 'Bearer token' for c in calls))
            calls.clear()
            result = subprocess.run([str(ROOT / 'clock'), '--repo', 'o/missing', '--no-sweep'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(any(c[0] == 'POST' for c in calls))
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


if __name__ == '__main__':
    unittest.main()
