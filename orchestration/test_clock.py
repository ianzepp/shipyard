import base64
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urlsplit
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

    def test_shared_workflow_tracks_independent_enabled_jobs(self):
        def schedule(target, **extra):
            return dict(workflow='corpus.yml', every='6h', inputs={'target': target}) | extra
        cfg = {'workflows': {
            'go': schedule('go'), 'rust': schedule('rust'), 'swift': schedule('swift', enabled=False),
            'ts': schedule('ts'), 'python': schedule('python', every='off'),
        }}
        runs = [
            dict(display_title='go', status='queued'),
            dict(display_title='rust', status='completed', head_branch='main', created_at=timestamp(20)),
            dict(display_title='ts', status='completed', head_branch='main', created_at=timestamp(24000)),
        ]
        for force, expected in [(False, ['ts']), (True, ['rust', 'ts'])]:
            with patch.object(clock, 'api', return_value={'workflow_runs': runs}) as api:
                clock.cadence('o/r', False, force, cfg=cfg)
            calls = api.call_args_list
            self.assertEqual(len(calls), 1 + len(expected))
            self.assertIn('/workflows/corpus.yml/runs?', calls[0].args[0])
            for call, target in zip(calls[1:], expected):
                self.assertEqual(call.args, ('repos/o/r/actions/workflows/corpus.yml/dispatches', 'POST',
                    {'ref': 'main', 'inputs': {'shipyard_job': target, 'target': target}}))

    def test_invalid_named_schedules(self):
        for override in [dict(workflow='../unsafe.yml'), dict(workflow=1), dict(enabled='false'),
                         dict(inputs={'shipyard_job': 'other'})]:
            settings = {'workflow': 'run.yml', 'every': '6h', **override}
            with self.assertRaises(ValueError):
                clock.config.scheduled_workflows(cfg={'workflows': {'job': settings}})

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
        return {'state': 'open', 'base': {'ref': 'main'}, 'number': number, 'created_at': timestamp(700), 'draft': False, 'labels': [],
                'head': {'sha': 'abc', 'ref': f'shipyard/issue-{issue}', 'repo': {'full_name': 'o/r'}}}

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

    def test_ignore_suppresses_claim_recovery_and_pr_dispatch(self):
        self.setup_data()
        self.prs = [self.pr(13, 3)]
        self.linked[3]['labels'].append({'name': 'status:ignore'})
        self.issues[0]['labels'].append({'name': 'status:ignore'})
        self.run_sweep()
        self.assertFalse(any(method != 'GET' for _, method, _ in self.calls))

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

    def test_protected_sweep_is_read_only(self):
        self.setup_data()
        self.prs[0]['base']['ref'] = 'other'
        self.prs[1]['assignees'] = [{'login': 'owner'}]
        self.linked[3]['labels'].append({'name': 'needs:human'})
        self.issues[0]['labels'].append({'name': 'needs:human'})
        self.run_sweep()
        self.assertFalse(any(method != 'GET' for _, method, _ in self.calls))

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


class PassSweepTests(unittest.TestCase):
    def setUp(self):
        self.cfg = {'passes': {'pass:a': {}}}
        self.issue = {'number': 10, 'state': 'open', 'labels': [{'name': 'pass:a'}],
                      'issue_dependencies_summary': {'blocked_by': 0}}
        self.comments = []
        self.subs = []
        self.runs = []
        self.available = True
        self.private = True
        self.repo_config = '[passes."pass:a"]\n[passes."pass:b"]\n'
        self.timeline = []
        self.writes = []

    def api(self, endpoint, method='GET', body=None, **kw):
        if method != 'GET':
            self.writes.append((endpoint, body))
            return None
        if '/contents/.github/shipyard/config.toml?ref=main' in endpoint:
            return content(self.repo_config) if self.repo_config is not None else None
        if endpoint == 'repos/o/r':
            return {'private': self.private}
        if '/timeline?' in endpoint:
            return self.timeline
        if '/runs?' in endpoint:
            return {'workflow_runs': self.runs}
        if endpoint.endswith('/pass.yml'):
            return {} if self.available else None
        if '/sub_issues?' in endpoint:
            return self.subs
        if '/comments?' in endpoint:
            return self.comments
        if '/issues?' in endpoint:
            return [self.issue]
        if endpoint.endswith('/issues/10'):
            return self.issue
        if '/collaborators/' in endpoint:
            return {'permission': 'read'}
        raise AssertionError(endpoint)

    def run_pass(self, dry=False):
        with patch.object(clock, 'api', side_effect=self.api):
            clock.sweep_passes('o/r', dry, self.cfg)

    def round(self):
        self.comments = [{'body': '- [ ] #11 Fix\n\n<!-- shipyard-pass:pass:a round:1 -->',
                          'user': {'login': 'github-actions[bot]'}}]
        self.subs = [{'number': 11, 'state': 'closed'}]

    def test_ignored_pass_issue_is_never_dispatched(self):
        self.issue['labels'].append({'name': 'status:ignore'})
        self.run_pass()
        self.assertFalse(self.writes)

    def test_due_never_run_and_closed_round(self):
        self.run_pass()
        self.assertEqual(self.writes[0][1], {'ref': 'main', 'inputs': {'issue': '10', 'label': 'pass:a'}})
        self.writes.clear()
        self.round()
        self.run_pass()
        self.assertEqual(len(self.writes), 1)

    def test_closed_round_dispatch_resolves_parent(self):
        self.round()
        self.run_pass()
        inputs = self.writes[0][1]['inputs']
        loader = importlib.machinery.SourceFileLoader('resolve_pass_clock_test', str(ROOT / 'scripts/pass/resolve-pass'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        resolve = importlib.util.module_from_spec(spec)
        loader.exec_module(resolve)
        with patch.object(resolve, 'load_config', return_value=self.cfg), \
             patch.object(resolve, 'api', side_effect=self.api):
            self.assertEqual(resolve.resolve('o/r', 'workflow_dispatch', '', inputs['issue'],
                                             inputs['label'], 'clock'), (10, 'pass:a'))

    def test_guards_and_dry_run(self):
        self.round()
        for case in ('blocked', 'missing_summary', 'human', 'human_dash', 'done', 'stopped', 'active', 'open_child', 'missing_child', 'workflow_missing', 'dry'):
            with self.subTest(case=case):
                self.setUp()
                self.round()
                if case == 'blocked': self.issue['issue_dependencies_summary']['blocked_by'] = 1
                if case == 'missing_summary': self.issue.pop('issue_dependencies_summary')
                if case == 'human': self.issue['labels'].append({'name': 'needs:human'})
                if case == 'human_dash': self.issue['labels'].append({'name': 'needs-human'})
                if case == 'done': self.comments.append({'body': '<!-- shipyard-pass:pass:a done -->', 'user': {'login': 'github-actions[bot]'}})
                if case == 'stopped': self.comments.append({'body': '<!-- shipyard-pass:pass:a stopped -->\n<!-- shipyard-pass:pass:a routed -->', 'user': {'login': 'github-actions[bot]'}})
                if case == 'active': self.runs = [{'status': 'queued'}]
                if case == 'open_child': self.subs[0]['state'] = 'open'
                if case == 'missing_child': self.subs = []
                if case == 'workflow_missing': self.available = False
                self.run_pass(case == 'dry')
                self.assertFalse(self.writes)

    def test_stopped_route_is_retried_without_dispatch(self):
        self.comments = [{'body': 'Review needed.\n<!-- shipyard-pass:pass:a stopped -->',
                          'user': {'login': 'github-actions[bot]'}}]
        self.run_pass(dry=True)
        self.assertFalse(self.writes)
        self.run_pass()
        self.assertEqual(self.writes, [
            ('repos/o/r/issues/10/labels', {'labels': ['needs:cto']}),
            ('repos/o/r/issues/10/comments', {'body': '<!-- shipyard-pass:pass:a routed -->'}),
        ])
        self.comments.append({'body': self.writes[-1][1]['body'], 'user': {'login': 'github-actions[bot]'}})
        self.writes.clear()
        self.run_pass()
        self.assertFalse(self.writes)

    def test_failed_stop_route_retries_next_sweep(self):
        self.comments = [{'body': '<!-- shipyard-pass:pass:a stopped -->',
                          'user': {'login': 'github-actions[bot]'}}]
        def fail_label(endpoint, method='GET', body=None, **kw):
            if method == 'POST' and endpoint.endswith('/labels'):
                raise clock.APIError('label failed')
            return self.api(endpoint, method, body, **kw)
        with patch.object(clock, 'api', side_effect=fail_label):
            clock.sweep_passes('o/r', False, self.cfg)
        self.assertFalse(self.writes)
        self.run_pass()
        self.assertEqual(self.writes[0][1], {'labels': ['needs:cto']})
        self.assertTrue(self.writes[1][0].endswith('/comments'))

    def test_failed_route_ack_is_retried_even_if_blocked(self):
        self.comments = [{'body': '<!-- shipyard-pass:pass:a stopped -->',
                          'user': {'login': 'github-actions[bot]'}}]
        self.issue['issue_dependencies_summary']['blocked_by'] = 1
        def fail_ack(endpoint, method='GET', body=None, **kw):
            if method == 'POST' and endpoint.endswith('/comments'):
                raise clock.APIError('comment failed')
            return self.api(endpoint, method, body, **kw)
        with patch.object(clock, 'api', side_effect=fail_ack):
            clock.sweep_passes('o/r', False, self.cfg)
        self.assertEqual(self.writes, [('repos/o/r/issues/10/labels', {'labels': ['needs:cto']})])
        self.writes.clear()
        self.run_pass()
        self.assertEqual(self.writes[0][1], {'labels': ['needs:cto']})
        self.assertTrue(self.writes[1][0].endswith('/comments'))

    def test_failed_comment_or_child_read_never_dispatches(self):
        self.round()
        for part in ('comments?', 'sub_issues?'):
            with self.subTest(part=part):
                def failed(endpoint, method='GET', body=None, **kw):
                    if part in endpoint:
                        raise clock.APIError('HTTP 500')
                    return self.api(endpoint, method, body, **kw)
                with patch.object(clock, 'api', side_effect=failed):
                    clock.sweep_passes('o/r', False, self.cfg)
                self.assertFalse(self.writes)

    def test_latest_round_and_active_statuses(self):
        self.round()
        self.comments.append({'body': '- [ ] #12 Fix again\n\n<!-- shipyard-pass:pass:a round:2 -->',
                              'user': {'login': 'github-actions[bot]'}})
        self.subs.append({'number': 12, 'state': 'open'})
        self.run_pass()
        self.assertFalse(self.writes)
        self.subs[-1]['state'] = 'closed'
        for status in clock.ACTIVE:
            self.runs = [{'status': status}]
            self.run_pass()
            self.assertFalse(self.writes, status)
        self.runs = []
        self.run_pass()
        self.assertEqual(len(self.writes), 1)

    def test_sweep_integration_and_one_dispatch_cap(self):
        self.cfg['passes']['pass:b'] = {}
        self.issue['labels'].append({'name': 'pass:b'})
        original = self.api
        def api(endpoint, method='GET', body=None, **kw):
            if '/pulls?' in endpoint or ('/issues?' in endpoint and 'status%3Aclaimed' in endpoint):
                return []
            if '/runs?' in endpoint and 'pass.yml' not in endpoint:
                return {'workflow_runs': []}
            return original(endpoint, method, body, **kw)
        with patch.object(clock, 'api', side_effect=api):
            clock.sweep('o/r', False, cfg=self.cfg)
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.writes[0][1]['inputs'], {'issue': '10', 'label': 'pass:a'})

    def test_untrusted_done_cannot_suppress(self):
        self.comments = [{'body': '<!-- shipyard-pass:pass:a done -->', 'user': {'login': 'outsider'}}]
        self.run_pass()
        self.assertEqual(len(self.writes), 1)

    def test_requires_repo_config_on_main(self):
        for value in (None, '', '[passes."pass:b"]\n'):
            self.repo_config = value
            self.run_pass()
            self.assertFalse(self.writes)

    def test_public_dispatch_requires_trusted_author_and_latest_label_event(self):
        self.private = False
        self.issue['user'] = {'login': 'github-actions[bot]'}
        self.timeline = [{'event': 'labeled', 'label': {'name': 'pass:a'},
                          'actor': {'login': 'outsider'}}]
        self.run_pass()
        self.assertFalse(self.writes)
        self.timeline[0]['actor']['login'] = 'github-actions[bot]'
        self.issue['user']['login'] = 'outsider'
        self.run_pass()
        self.assertFalse(self.writes)
        self.issue['user']['login'] = 'github-actions[bot]'
        self.run_pass()
        self.assertEqual(len(self.writes), 1)

    def test_sweep_called_from_main_with_config(self):
        with patch.object(clock, 'read_repo_config', return_value=self.cfg), \
             patch.object(clock, 'sweep') as sweep, \
             patch.object(sys, 'argv', ['clock', '--repo', 'o/r', '--no-cadence']):
            self.assertEqual(clock.main(), 0)
        self.assertEqual(sweep.call_args.kwargs['cfg'], self.cfg)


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


class StageRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.stage = 'status:triage'
        self.wf = 'status-triage.yml'
        self.issues = {n: {'number': n, 'state': 'open', 'updated_at': timestamp(4000),
                           'labels': [{'name': self.stage}], 'assignees': [],
                           'user': {'login': 'author'}} for n in (1, 2, 3)}
        self.events = {n: [{'event': 'labeled', 'label': {'name': self.stage},
                            'created_at': timestamp(6000), 'actor': {'login': 'labeler'}}]
                       for n in self.issues}
        self.runs = []
        self.calls = []
        self.private = True
        self.permissions = {'author': 'write', 'labeler': 'write'}
        self.prs = []

    def run_record(self, n, conclusion, seconds, status='completed', prefix='Status Triage'):
        return {'display_title': f'{prefix} #{n}', 'status': status, 'conclusion': conclusion,
                'created_at': timestamp(seconds), 'updated_at': timestamp(seconds)}

    def api(self, endpoint, method='GET', body=None, **kwargs):
        self.calls.append((endpoint, method, body))
        if method != 'GET':
            return None
        if endpoint == 'repos/o/r':
            return {'private': self.private}
        if '/collaborators/' in endpoint:
            login = endpoint.split('/collaborators/')[1].split('/')[0]
            return {'permission': self.permissions.get(login, 'read')}
        if '/workflows/' in endpoint:
            wf = endpoint.split('/workflows/')[1].split('/')[0]
            if '/runs?' in endpoint:
                # Deliberately ignore the filter, like a forge that includes skipped noise.
                return {'workflow_runs': self.runs}
            return {} if wf == self.wf else None
        if '/timeline?' in endpoint:
            return self.events[int(endpoint.split('/issues/')[1].split('/')[0])]
        if '/issues?' in endpoint:
            return list(self.issues.values())
        if '/issues/' in endpoint:
            return self.issues[int(endpoint.rsplit('/', 1)[1])].copy()
        if '/pulls?' in endpoint:
            return self.prs
        raise AssertionError(endpoint)

    def recover(self, dry=False):
        with patch.object(clock, 'api', side_effect=self.api):
            clock.recover_stages('o/r', dry, {})
        return [b['inputs']['issue'] for e, m, b in self.calls if m == 'POST' and '/dispatches' in e]

    def test_partitioned_history_keeps_old_successful_decline(self):
        # GitHub caps each filtered search at 1000, even when more exist.
        self.issues = {1: self.issues[1]}
        self.events[1][0]['created_at'] = timestamp(200000)
        self.runs = [self.run_record(99, 'success', 1000 + n * 60) for n in range(1100)]
        self.runs.append(self.run_record(1, 'success', 100000))
        original = self.api
        queries = []
        def capped(endpoint, method='GET', body=None, **kw):
            if '/runs?' not in endpoint:
                return original(endpoint, method, body, **kw)
            query = parse_qs(urlsplit(endpoint).query)
            queries.append(query)
            rows = [r for r in self.runs if r['conclusion'] == query['status'][0]]
            if 'created' in query:
                start, end = (dt.datetime.fromisoformat(v.replace('Z', '+00:00'))
                              for v in query['created'][0].split('..'))
                rows = [r for r in rows if start.timestamp() <= int(clock.run_started(r).timestamp()) <= end.timestamp()]
            page = int(query['page'][0])
            return {'workflow_runs': rows[(page - 1) * 100:min(page * 100, 1000)]}
        with patch.object(clock, 'api', side_effect=capped):
            clock.recover_stages('o/r', False, {})
        self.assertFalse(any(m == 'POST' for _, m, _ in self.calls))
        self.assertTrue(any('created' in q for q in queries))
        with patch.object(clock, 'api', side_effect=capped):
            self.assertEqual(len(clock.stage_runs('o/r', self.wf)), 1101)

    def test_overflowing_single_second_fails_closed(self):
        run = self.run_record(1, 'success', 1000)
        def dense(endpoint, **kw):
            query = parse_qs(urlsplit(endpoint).query)
            if query['status'][0] != 'success':
                return {'workflow_runs': []}
            if 'created' in query:
                start, end = (dt.datetime.fromisoformat(v.replace('Z', '+00:00'))
                              for v in query['created'][0].split('..'))
                if not start.timestamp() <= int(clock.run_started(run).timestamp()) <= end.timestamp():
                    return {'workflow_runs': []}
            return {'workflow_runs': [run] * 100}
        with patch.object(clock, 'api', side_effect=dense):
            with self.assertRaisesRegex(clock.APIError, 'one second'):
                clock.stage_runs('o/r', self.wf)

    def test_ignored_creation_filter_fails_closed(self):
        run = self.run_record(1, 'success', 1000)
        with patch.object(clock, 'api', return_value={'workflow_runs': [run] * 100}):
            with self.assertRaisesRegex(clock.APIError, 'creation filter was ignored'):
                clock.stage_runs('o/r', self.wf)

    def test_dropped_trigger_and_skipped_noise(self):
        self.runs = [self.run_record(1, 'skipped', 100), self.run_record(2, None, 100, 'queued')]
        self.assertEqual(self.recover(), ['1', '3'])
        urls = [e for e, _, _ in self.calls]
        self.assertTrue(any('status=failure' in e for e in urls))
        self.assertTrue(any('status=success' in e for e in urls))

    def test_latest_non_skipped_run_includes_other_conclusions(self):
        self.runs = [self.run_record(1, 'success', 2000), self.run_record(1, 'cancelled', 1000),
                     self.run_record(2, 'failure', 2000), self.run_record(2, 'success', 1000),
                     self.run_record(3, 'success', 2000), self.run_record(3, 'skipped', 1000)]
        self.assertEqual(self.recover(), ['1'])

    def test_success_decline_only_after_latest_label(self):
        self.runs = [self.run_record(1, 'success', 2000), self.run_record(2, 'success', 7000),
                     self.run_record(3, 'failure', 1000), self.run_record(3, 'success', 2000)]
        self.assertEqual(self.recover(), ['2', '3'])

    def test_breaker_backoff_rotation_and_reset(self):
        self.runs = [self.run_record(1, 'failure', 4000), self.run_record(2, 'failure', 3000)]
        self.assertEqual(self.recover(), ['3'])
        self.calls.clear()
        self.runs.append(self.run_record(3, 'failure', 100))
        self.assertEqual(self.recover(), [])
        self.calls.clear()
        self.runs[-1] = self.run_record(3, 'failure', 2000)
        self.assertEqual(self.recover(), ['1'])
        self.calls.clear()
        self.runs.append(self.run_record(9, 'success', 50))
        self.assertEqual(self.recover(), ['1', '2', '3'])

    def test_healthy_issue_retry_cap_and_active(self):
        self.runs = [self.run_record(1, 'failure', 3000), self.run_record(1, 'failure', 2000),
                     self.run_record(9, 'success', 1000), self.run_record(2, None, 10, 'in_progress')]
        with patch('sys.stderr', new_callable=io.StringIO) as stderr:
            self.assertEqual(self.recover(), ['3'])
        self.assertIn('issue #1: retry cap reached', stderr.getvalue())
        self.assertTrue(all('/dispatches' in e for e, m, _ in self.calls if m != 'GET'))

    def test_retry_cap_expires_after_six_hours(self):
        self.events[1][0]['created_at'] = timestamp(30000)
        self.runs = [self.run_record(1, 'failure', 23000), self.run_record(1, 'failure', 22000),
                     self.run_record(9, 'success', 1000)]
        self.assertEqual(self.recover(), ['2', '3', '1'])

    def test_public_trust_and_reverification(self):
        self.private = False
        self.permissions['author'] = 'read'
        self.assertEqual(self.recover(), [])
        self.calls.clear()
        self.permissions['author'] = 'write'
        self.permissions['labeler'] = 'read'
        self.assertEqual(self.recover(), [])
        self.calls.clear()
        self.permissions['labeler'] = 'write'
        original = self.api
        reads = {'count': 0}
        def race(endpoint, method='GET', body=None, **kw):
            if endpoint == 'repos/o/r/issues/1':
                reads['count'] += 1
                if reads['count'] == 2:
                    self.issues[1]['assignees'] = [{'login': 'someone'}]
            return original(endpoint, method, body, **kw)
        with patch.object(clock, 'api', side_effect=race):
            clock.recover_stages('o/r', False, {})
        self.assertNotIn('1', [b['inputs']['issue'] for e, m, b in self.calls if m == 'POST'])

    def test_new_pr_prevents_dispatch_on_recheck(self):
        original = self.api
        reads = {'count': 0}
        def race(endpoint, method='GET', body=None, **kw):
            if '/pulls?' in endpoint:
                reads['count'] += 1
                if reads['count'] == 2:
                    self.prs = [{'number': 50, 'body': 'Fixes #1', 'head': {}}]
            return original(endpoint, method, body, **kw)
        with patch.object(clock, 'api', side_effect=race):
            clock.recover_stages('o/r', False, {})
        self.assertEqual([b['inputs']['issue'] for e, m, b in self.calls if m == 'POST'], ['2', '3'])

    def test_failed_history_read_never_dispatches(self):
        original = self.api
        def broken(endpoint, method='GET', body=None, **kw):
            if '/runs?' in endpoint and 'status=failure' in endpoint:
                raise clock.APIError('outage')
            return original(endpoint, method, body, **kw)
        with patch.object(clock, 'api', side_effect=broken), patch('sys.stderr', new_callable=io.StringIO):
            clock.recover_stages('o/r', False, {})
        self.assertFalse(any(m == 'POST' for _, m, _ in self.calls))

    def test_six_dispatch_limit_across_workflows(self):
        stage_one = self.issues.copy()
        stage_two = {n + 10: {**issue, 'number': n + 10, 'labels': [{'name': 'status:plan'}]}
                     for n, issue in self.issues.items()}
        self.issues.update(stage_two)
        self.events.update({n: [{'event': 'labeled', 'label': {'name': 'status:plan'},
                                 'created_at': timestamp(6000)}] for n in stage_two})
        # Four plan candidates follow three triage candidates; only three fit.
        self.issues[14] = {**stage_two[11], 'number': 14}
        self.events[14] = self.events[11]
        original = self.api
        def api(endpoint, method='GET', body=None, **kw):
            if '/issues?' in endpoint:
                self.calls.append((endpoint, method, body))
                return list((stage_two if 'status%3Aplan' in endpoint else stage_one).values()) + (
                    [self.issues[14]] if 'status%3Aplan' in endpoint else [])
            if '/workflows/status-plan.yml' in endpoint and '/runs?' not in endpoint and method == 'GET':
                self.calls.append((endpoint, method, body))
                return {}
            if '/workflows/status-plan.yml/runs?' in endpoint:
                self.calls.append((endpoint, method, body))
                return {'workflow_runs': []}
            return original(endpoint, method, body, **kw)
        with patch.object(clock, 'api', side_effect=api):
            clock.recover_stages('o/r', False, {})
        posts = [(e, b['inputs']['issue']) for e, m, b in self.calls if m == 'POST']
        self.assertEqual(len(posts), 6)
        self.assertEqual([n for _, n in posts], ['1', '2', '3', '11', '12', '13'])

    def test_new_workflow_run_invalidates_decision(self):
        original = self.api
        queries = {'count': 0}
        def race(endpoint, method='GET', body=None, **kw):
            if '/runs?' in endpoint:
                queries['count'] += 1
                if queries['count'] == len(clock.TERMINAL) + len(clock.ACTIVE) + 1:
                    self.runs.append(self.run_record(1, None, 0, 'queued'))
            return original(endpoint, method, body, **kw)
        with patch.object(clock, 'api', side_effect=race):
            clock.recover_stages('o/r', False, {})
        self.assertFalse(any(m == 'POST' for _, m, _ in self.calls))

    def test_final_issue_read_before_dispatch(self):
        original = self.api
        reads = {'count': 0}
        def race(endpoint, method='GET', body=None, **kw):
            if endpoint == 'repos/o/r/issues/1':
                reads['count'] += 1
                if reads['count'] == 3:
                    self.issues[1]['labels'] = []
            return original(endpoint, method, body, **kw)
        with patch.object(clock, 'api', side_effect=race):
            clock.recover_stages('o/r', False, {})
        self.assertEqual([b['inputs']['issue'] for e, m, b in self.calls if m == 'POST'], ['2', '3'])

    def test_guards_and_dry_run(self):
        self.issues[1]['labels'].append({'name': 'peer:x'})
        self.issues[2]['labels'].append({'name': 'epic'})
        self.issues[2]['sub_issues_summary'] = {'total': 2, 'completed': 1}
        self.prs = [{'head': {'repo': {'full_name': 'o/r'}, 'ref': 'agent/issue-3'}}]
        self.assertEqual(self.recover(), [])
        self.prs = []
        self.calls.clear()
        self.assertEqual(self.recover(dry=True), [])
        self.assertFalse(any(m != 'GET' for _, m, _ in self.calls))

    def test_opt_in_default(self):
        with patch.object(clock, 'read_repo_config', return_value={}), \
             patch.object(clock, 'sweep'), patch.object(clock, 'cadence'), \
             patch.object(clock, 'recover_stages') as recovery, \
             patch.object(sys, 'argv', ['clock', '--repo', 'o/r']):
            self.assertEqual(clock.main(), 0)
            recovery.assert_not_called()
        with patch.object(clock, 'read_repo_config', return_value={}), \
             patch.object(clock, 'sweep'), patch.object(clock, 'cadence'), \
             patch.object(clock, 'recover_stages') as recovery, \
             patch.object(sys, 'argv', ['clock', '--repo', 'o/r', '--recover-stages', '--dry-run']):
            self.assertEqual(clock.main(), 0)
            recovery.assert_called_once_with('o/r', True, {})

    def test_each_stage_and_batch_limit(self):
        for label, wf, prefix, skip_pr in clock.STAGES:
            with self.subTest(label=label):
                self.setUp()
                self.stage, self.wf = label, wf
                self.issues = {n: {'number': n, 'state': 'open', 'updated_at': timestamp(4000),
                                   'labels': [{'name': label}], 'assignees': []} for n in range(1, 9)}
                self.events = {n: [{'event': 'labeled', 'label': {'name': label},
                                    'created_at': timestamp(6000)}] for n in self.issues}
                self.runs = [self.run_record(1, 'success', 1000, prefix=prefix)]
                self.assertEqual(self.recover(), [str(n) for n in range(2, 8)])

    def test_needs_stages_allow_open_pr(self):
        for label, wf, prefix, _ in clock.STAGES[-2:]:
            with self.subTest(label=label):
                self.setUp()
                self.wf = wf
                self.issues[1]['labels'] = [{'name': label}]
                self.issues = {1: self.issues[1]}
                self.events[1][0]['label']['name'] = label
                self.prs = [{'number': 20, 'body': 'Fixes #1', 'head': {}}]
                self.assertEqual(self.recover(), ['1'])

    def test_backoff_maximum_and_active_canary(self):
        self.runs = [self.run_record(1, 'failure', 4000), self.run_record(2, 'failure', 3900),
                     self.run_record(1, 'failure', 3800), self.run_record(2, 'failure', 3500)]
        self.assertEqual(self.recover(), [])  # four failures require 60 minutes
        self.calls.clear()
        self.runs[-1] = self.run_record(2, 'failure', 3700)
        self.runs.append(self.run_record(3, None, 50, 'queued'))
        self.assertEqual(self.recover(), [])
        self.calls.clear()
        self.runs.pop()
        self.assertEqual(self.recover(), ['3'])

    def test_ignored_issue_is_not_dispatched(self):
        self.issues[1]['labels'].append({'name': 'status:ignore'})
        self.assertEqual(self.recover(), ['2', '3'])
        self.assertFalse(any('/issues/1/timeline?' in e for e, _, _ in self.calls))

    def test_skip_guards_and_linked_pr(self):
        self.issues[1]['labels'].append({'name': 'custom:hold'})
        self.issues[2]['assignees'] = [{'login': 'dev'}]
        self.events[3].append({'event': 'cross-referenced', 'source': {'issue': {
            'state': 'open', 'pull_request': {}, 'number': 42}}})
        with patch.object(clock, 'api', side_effect=self.api):
            clock.recover_stages('o/r', False, {'repo': {'skip_labels': ['custom:hold']}})
        self.assertFalse(any(m == 'POST' for _, m, _ in self.calls))

    def test_review_followup_recovers_after_source_pr_closes(self):
        self.issues = {1: dict(self.issues[1], body='<!-- pr-followup pr:22 key:abcd123456 -->')}
        self.runs = [self.run_record(1, 'success', 3900)]
        source = {'number': 22, 'state': 'open'}
        original = self.api

        def api(endpoint, *args, **kw):
            if endpoint == 'repos/o/r/pulls/22':
                return source
            return original(endpoint, *args, **kw)

        with patch.object(self, 'api', side_effect=api):
            self.assertEqual(self.recover(), [])
            source.update(state='closed', closed_at=timestamp(1800))
            self.assertEqual(self.recover(), ['1'])
            self.calls.clear()
            self.runs.append(self.run_record(1, 'success', 1200))
            self.assertEqual(self.recover(), [])

    def test_open_pr_body_and_connected_event(self):
        self.prs = [{'number': 22, 'body': 'Fixes #1', 'head': {}},
                    {'number': 23, 'body': '', 'head': {}}]
        self.events[2].append({'event': 'connected', 'subject': {'url': 'https://api.github.com/repos/o/r/pulls/23'}})
        self.assertEqual(self.recover(), ['3'])

    def test_equal_timestamp_label_events_use_last_actor(self):
        self.private = False
        self.events[1].append({'event': 'labeled', 'label': {'name': self.stage},
                               'created_at': timestamp(6000), 'actor': {'login': 'stranger'}})
        self.assertEqual(self.recover(), ['2', '3'])

    def test_epic_without_summary_fetches_children(self):
        self.issues[1]['labels'].append({'name': 'epic'})
        original = self.api
        def api(endpoint, method='GET', body=None, **kw):
            if '/sub_issues?' in endpoint:
                return [{'state': 'open'}]
            return original(endpoint, method, body, **kw)
        with patch.object(clock, 'api', side_effect=api):
            clock.recover_stages('o/r', False, {})
        self.assertEqual([b['inputs']['issue'] for e, m, b in self.calls if m == 'POST'], ['2', '3'])

    def test_stage_gate_and_other_repo_rules(self):
        self.issues[1]['labels'].append({'name': 'language'})
        self.issues[2]['labels'].append({'name': 'other-repo'})
        self.issues[3]['labels'].extend([{'name': 'language'}, {'name': 'language:ruled'}])
        self.assertEqual(self.recover(), ['3'])

    def test_latest_run_is_ordered_by_start_not_completion(self):
        older = self.run_record(1, 'failure', 3000)
        older['updated_at'] = timestamp(100)
        self.runs = [older, self.run_record(1, 'success', 2000)]
        self.assertEqual(self.recover(), ['2', '3'])

    def test_latest_label_event_must_be_trusted_and_current(self):
        self.private = False
        self.events[1].append({'event': 'unlabeled', 'label': {'name': self.stage},
                               'created_at': timestamp(5000), 'actor': {'login': 'labeler'}})
        self.events[2].append({'event': 'labeled', 'label': {'name': self.stage},
                               'created_at': timestamp(5000), 'actor': {'login': 'stranger'}})
        self.assertEqual(self.recover(), ['3'])

    def test_no_success_before_relabel_suppresses_retry(self):
        self.runs = [self.run_record(1, 'success', 7000), self.run_record(2, 'success', 5000)]
        self.assertEqual(self.recover(), ['1', '3'])


if __name__ == '__main__':
    unittest.main()
