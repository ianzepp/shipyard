import base64
import io
import tarfile
import subprocess
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).parent


def load(name, filename):
    loader = importlib.machinery.SourceFileLoader(name, str(HERE / filename))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


resolver = load('resolve_pass', 'resolve-pass')
runner = load('run_pass', 'run-pass')


def issue(n=1, blocked=0, state='open', labels=('pass:a',)):
    return {'number': n, 'id': 1000 + n, 'state': state,
            'labels': [{'name': x} for x in labels], 'title': f'Issue {n}',
            'body': '', 'user': {'login': 'owner'},
            'issue_dependencies_summary': {'blocked_by': blocked}}


def child(key, deps=()):
    return {'key': key, 'title': key, 'body': 'Implement this. Done when tested.',
            'priority': 'priority:p2', 'depends_on': list(deps), 'files': ['src/a.py']}


class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.private = False
        self.issues = {1: issue(), 2: issue(2, state='closed', labels=())}
        self.parents = []
        self.parent = None
        self.permission = {'owner': 'admin', 'trusted': 'write', 'outsider': 'read'}
        self.comments = []
        self.timeline = [{'event': 'labeled', 'label': {'name': 'pass:a'}, 'actor': {'login': 'trusted'}}]
        self.config = '[passes."pass:a"]\n'
        self.calls = []
        self.patch = mock.patch.object(resolver, 'api', side_effect=self.api)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def api(self, path, *, paginate=False):
        self.calls.append(path)
        if '/contents/' in path:
            return {'content': base64.b64encode(self.config.encode()).decode()}
        if path == 'repos/o/r':
            return {'private': self.private}
        if '/collaborators/' in path:
            return {'permission': self.permission.get(path.split('/')[4], 'none')}
        if '/comments?' in path:
            return self.comments
        if '/timeline?' in path:
            return self.timeline
        if '/dependencies/blocking?' in path:
            return self.parents
        if path.endswith('/parent'):
            return self.parent
        if '/issues/' in path:
            return self.issues[int(path.split('/')[4])]
        raise AssertionError(path)

    def resolve(self, event='issues', action='labeled', n=1, label='pass:a', actor='trusted'):
        return resolver.resolve('o/r', event, action, n, label, actor)

    def test_labeled_config_trust_and_guards(self):
        self.assertEqual(self.resolve(), (1, 'pass:a'))
        self.assertIsNone(self.resolve(label='unknown'))
        self.assertIsNone(self.resolve(actor='outsider'))
        self.issues[1]['issue_dependencies_summary']['blocked_by'] = 1
        self.assertIsNone(self.resolve())
        self.issues[1] = issue()
        self.issues[1]['pull_request'] = {}
        self.assertIsNone(self.resolve())

    def test_dispatch_public_private_and_open(self):
        self.assertIsNone(self.resolve(event='workflow_dispatch', actor='outsider'))
        self.assertEqual(self.resolve(event='workflow_dispatch'), (1, 'pass:a'))
        self.issues[1]['labels'] = []
        self.assertEqual(self.resolve(event='workflow_dispatch'), (1, 'pass:a'))
        self.issues[1]['labels'] = [{'name': 'pass:a'}]
        self.private = True
        self.assertEqual(self.resolve(event='workflow_dispatch', actor='outsider'), (1, 'pass:a'))
        self.issues[1]['state'] = 'closed'
        self.assertIsNone(self.resolve(event='workflow_dispatch'))

    def test_dispatch_resolves_only_trusted_unfinished_plan_with_blockers(self):
        self.issues[1]['issue_dependencies_summary']['blocked_by'] = 1
        identity = 'a' * 32
        self.comments = [{'body': f'<!-- shipyard-pass-plan-ready:pass:a:{identity} -->',
                          'user': {'login': 'outsider'}}]
        self.assertIsNone(self.resolve(event='workflow_dispatch'))
        self.comments[0]['user']['login'] = 'trusted'
        self.assertEqual(self.resolve(event='workflow_dispatch'), (1, 'pass:a'))
        self.comments.append({'body': f'<!-- shipyard-pass-plan-finished:pass:a:{identity} -->',
                              'user': {'login': 'trusted'}})
        self.assertIsNone(self.resolve(event='workflow_dispatch'))

    def test_ignored_issue_never_resolves_dispatch_or_wake(self):
        self.issues[1]['labels'].append({'name': 'status:ignore'})
        self.assertIsNone(self.resolve())
        self.assertIsNone(self.resolve(event='workflow_dispatch'))
        self.issues[1]['labels'] = [{'name': 'pass:a'}]
        self.issues[2]['labels'].append({'name': 'status:ignore'})
        self.parents = [issue()]
        self.assertIsNone(self.resolve(action='closed', n=2))
        self.assertFalse(any('dependencies/blocking' in call for call in self.calls))

    def test_closed_parent_and_last_blocker(self):
        self.assertIsNone(self.resolve(action='closed', n=2))
        self.parents = [issue()]
        self.issues[1]['issue_dependencies_summary']['blocked_by'] = 1
        self.assertIsNone(self.resolve(action='closed', n=2))
        self.issues[1]['issue_dependencies_summary']['blocked_by'] = 0
        self.assertEqual(self.resolve(action='closed', n=2), (1, 'pass:a'))
        self.timeline[-1]['actor']['login'] = 'outsider'
        self.assertIsNone(self.resolve(action='closed', n=2))
        self.timeline[-1]['actor']['login'] = 'trusted'
        self.issues[1]['user']['login'] = 'outsider'
        self.assertIsNone(self.resolve(action='closed', n=2))
        self.issues[1]['user']['login'] = 'owner'
        self.timeline[-1]['actor']['login'] = 'outsider'
        self.timeline += [{'event': 'unlabeled', 'label': {'name': 'pass:a'}}]
        self.assertIsNone(self.resolve(action='closed', n=2))
        self.timeline[0]['actor']['login'] = 'trusted'
        self.assertIsNone(self.resolve(action='closed', n=2))
        self.parent, self.parents = issue(), []
        self.private = True
        self.assertEqual(self.resolve(action='closed', n=2), (1, 'pass:a'))

    def test_missing_config_and_permission_fail_closed(self):
        def absent(path, **kwargs):
            raise RuntimeError('HTTP 404 Not Found')
        with mock.patch.object(resolver, 'api', side_effect=absent):
            self.assertIsNone(self.resolve())
        original = self.api
        def missing_permission(path, **kwargs):
            if '/collaborators/' in path:
                raise RuntimeError('HTTP 404 Not Found')
            return original(path, **kwargs)
        with mock.patch.object(resolver, 'api', side_effect=missing_permission):
            self.assertIsNone(self.resolve())

    def test_no_config_and_output(self):
        self.config = ''
        self.assertIsNone(self.resolve())
        with tempfile.NamedTemporaryFile() as out, mock.patch.dict(os.environ, {'REPO': 'o/r', 'EVENT_NAME': 'issues', 'EVENT_ACTION': 'labeled', 'ISSUE': '1', 'GITHUB_OUTPUT': out.name}, clear=True):
            resolver.main()
            self.assertEqual(Path(out.name).read_text(), 'parent_issue=\npass_label=\n')


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.issues = {1: issue()}
        self.subs = []
        self.comments = []
        self.edges = {}
        self.timelines = {}
        self.context_subs = []
        self.calls = []
        self.result = {'outcome': 'plan_children', 'summary': 'Found work.', 'children': [child('a'), child('b', ['a'])]}
        self.config = '[passes."pass:a"]\nchild_labels = ["status:ready", "status:auto"]\non_complete_labels = ["done"]\n'
        self.env = mock.patch.dict(os.environ, {'REPO': 'o/r', 'ISSUE': '1', 'PASS_LABEL': 'pass:a'}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        for attr, fn in [('api', self.api), ('git_file', lambda *a: self.config), ('invoke', self.invoke)]:
            p = mock.patch.object(runner, attr, side_effect=fn)
            p.start()
            self.addCleanup(p.stop)
        self.phases = []

    def invoke(self, settings, phase, round_no, issue, comments, subs):
        self.phases.append((phase, round_no))
        self.context_subs = subs
        self.invoked_settings = settings
        return runner.validate(self.result)

    def api(self, path, method='GET', data=None, paginate=False):
        self.calls.append((method, path, data))
        if '/contents/' in path:
            raise RuntimeError('HTTP 404 Not Found')
        if '/collaborators/' in path:
            return {'permission': 'admin'}
        if '/pulls/' in path:
            return [{'filename': 'src/a.py'}] if '/files?' in path else {'number': 77, 'merged': True}
        if path.endswith('/issues') and method == 'POST':
            n = max(self.issues) + 1
            self.issues[n] = {**issue(n, labels=()), **data}
            return self.issues[n]
        if '/issues?state=all' in path:
            return list(self.issues.values())
        n = int(path.split('/')[4])
        if '/comments?' in path:
            return list(self.comments)
        if path.endswith('/comments'):
            self.comments.append({'body': data['body'], 'user': {'login': 'github-actions[bot]'}})
            return {}
        if path.endswith('/parent'):
            raise RuntimeError('HTTP 404 Not Found')
        if '/timeline?' in path:
            return self.timelines.get(n, [])
        if '/sub_issues?' in path:
            return list(self.subs)
        if path.endswith('/sub_issues'):
            item = next(i for i in self.issues.values() if i['id'] == data['sub_issue_id'])
            self.subs.append(item)
            return {}
        if '/dependencies/blocked_by' in path:
            if method == 'GET':
                return [self.issues[x] for x in self.edges.get(n, [])]
            item = next(i for i in self.issues.values() if i['id'] == data['issue_id'])
            self.edges.setdefault(n, []).append(item['number'])
            return {}
        if '/labels' in path:
            return {}
        if method == 'PATCH':
            self.issues[n].update(data)
            return self.issues[n]
        return self.issues[n]

    def round_marker(self, n=1, user='github-actions[bot]'):
        self.comments.append({'body': f'<!-- shipyard-pass:pass:a round:{n} -->', 'user': {'login': user}})

    def test_audit_wires_before_trigger_labels(self):
        self.assertEqual(runner.main(), 0)
        self.assertEqual(self.phases, [('audit', 0)])
        self.assertEqual(set(self.edges[1]), {2, 3})
        self.assertEqual(self.edges[3], [2])
        writes = [(method, path, data) for method, path, data in self.calls if method != 'GET']
        self.assertTrue(all('/labels' not in path for _, path, _ in writes[:7]))
        label_index = min(i for i, (_, p, _) in enumerate(writes) if p.endswith('/labels'))
        edge_indexes = [i for i, (_, p, _) in enumerate(writes) if 'blocked_by' in p or p.endswith('/sub_issues')]
        self.assertTrue(all(i < label_index for i in edge_indexes))
        marker_index = next(i for i, (_, p, d) in enumerate(writes) if p.endswith('/comments') and 'round:1 -->' in d['body'])
        self.assertLess(marker_index, label_index)
        self.assertTrue(any('<!-- shipyard-pass:pass:a round:1 -->' in c['body'] for c in self.comments))

    def test_plan_resumes_after_create_and_blocker_failures(self):
        for failure in ('sub_issues', 'dependencies/blocked_by', 'labels'):
            with self.subTest(failure=failure):
                self.issues = {1: issue()}
                self.subs, self.comments, self.calls, self.phases = [], [], [], []
                self.edges = {}
                failed = False
                def flaky(path, method='GET', data=None, paginate=False):
                    nonlocal failed
                    if not failed and method == 'POST' and path.endswith('/' + failure):
                        failed = True
                        raise RuntimeError('interrupted')
                    return self.api(path, method, data, paginate)
                with mock.patch.object(runner, 'api', side_effect=flaky):
                    with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                        runner.main()
                    self.issues[1]['issue_dependencies_summary']['blocked_by'] = 1
                    runner.main()
                self.assertEqual(len(self.phases), 1)
                self.assertEqual(len(self.issues), 3)
                self.assertEqual({i['number'] for i in self.subs}, {2, 3})
                self.assertEqual(set(self.edges[1]), {2, 3})
                self.assertEqual(self.edges[3], [2])
                self.assertTrue(any('plan-finished:' in c['body'] for c in self.comments))
                writes = [(m, p, d) for m, p, d in self.calls if m != 'GET']
                marker = next(i for i, (_, p, d) in enumerate(writes)
                              if p.endswith('/comments') and 'round:1 -->' in d['body'])
                first_label = next(i for i, (_, p, _) in enumerate(writes) if p.endswith('/labels'))
                self.assertLess(marker, first_label)

    def test_resume_when_create_succeeds_but_response_is_lost(self):
        failed = False
        def flaky(path, method='GET', data=None, paginate=False):
            nonlocal failed
            if method == 'POST' and path.endswith('/issues') and not failed:
                failed = True
                self.api(path, method, data, paginate)
                raise RuntimeError('response lost')
            return self.api(path, method, data, paginate)
        with mock.patch.object(runner, 'api', side_effect=flaky):
            with self.assertRaisesRegex(RuntimeError, 'response lost'):
                runner.main()
            runner.main()
        self.assertEqual(len(self.issues), 3)
        self.assertEqual({item['number'] for item in self.subs}, {2, 3})
        self.assertEqual(set(self.edges[1]), {2, 3})
        self.assertEqual(self.phases, [('audit', 0)])

    def test_ignored_parent_has_no_mutations_or_model(self):
        self.issues[1]['labels'].append({'name': 'status:ignore'})
        self.assertEqual(runner.main(), 0)
        self.assertFalse(self.phases)
        self.assertFalse([call for call in self.calls if call[0] != 'GET'])

    def test_ignored_existing_child_cannot_be_rewired_or_labeled(self):
        existing = issue(2, labels=['status:ignore'])
        existing['title'] = self.result['children'][0]['title']
        self.issues[2] = existing
        self.subs.append(existing)
        with self.assertRaisesRegex(ValueError, 'operator-ignored'):
            runner.main()
        self.assertFalse([call for call in self.calls if call[0] != 'GET'])

    def test_ignored_child_is_excluded_from_audit_and_verify_context(self):
        for verify in (False, True):
            with self.subTest(verify=verify):
                self.setUp_child_context(verify)
                self.assertEqual(runner.main(), 0)
                self.assertEqual([entry['issue']['number'] for entry in self.context_subs], [3])
                self.assertFalse(any('/issues/2/timeline?' in path or '/issues/2/comments?' in path
                                     or '/pulls/77' in path for _, path, _ in self.calls))
                self.calls.clear()
                self.comments.clear()
                self.issues[1]['state'] = 'open'

    def setUp_child_context(self, verify):
        ignored = issue(2, labels=['status:ignore'], state='closed')
        visible = issue(3, state='closed')
        self.issues.update({2: ignored, 3: visible})
        self.subs = [ignored, visible]
        self.timelines[2] = [{'event': 'cross-referenced', 'source': {'issue': {
            'number': 77, 'pull_request': {'url': 'https://api.github.com/repos/o/r/pulls/77'}}}}]
        if verify:
            self.round_marker(0)
        self.result = {'outcome': 'needs_human', 'summary': 'review', 'children': []}

    def test_last_child_wake_resumes_then_verifies(self):
        self.result['children'] = [child('a')]
        failed = False
        def flaky(path, method='GET', data=None, paginate=False):
            nonlocal failed
            if method == 'POST' and path.endswith('/comments') and 'plan-finished:' in data['body'] and not failed:
                failed = True
                raise RuntimeError('interrupted')
            return self.api(path, method, data, paginate)
        with mock.patch.object(runner, 'api', side_effect=flaky):
            with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                runner.main()
            self.issues[2]['state'] = 'closed'
            self.result = {'outcome': 'complete', 'summary': 'Verified.', 'children': []}
            runner.main()
        self.assertEqual(self.phases, [('audit', 0), ('verify', 1)])
        self.assertEqual(self.issues[1]['state_reason'], 'completed')

    def test_large_plan_is_journaled_in_bounded_chunks_and_resumed(self):
        self.result['children'][0]['body'] = 'x' * 30000
        self.result['children'][1]['body'] = 'y' * 30000
        failed = False
        def flaky(path, method='GET', data=None, paginate=False):
            nonlocal failed
            if method == 'POST' and path.endswith('/sub_issues') and not failed:
                failed = True
                raise RuntimeError('interrupted')
            return self.api(path, method, data, paginate)
        with mock.patch.object(runner, 'api', side_effect=flaky):
            with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                runner.main()
            runner.main()
        chunks = [c['body'] for c in self.comments if '<!-- shipyard-pass-plan:pass:a:' in c['body']]
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(c) < 65536 for c in chunks))
        self.assertEqual(len(self.issues), 3)
        self.assertTrue(any('plan-finished:' in c['body'] for c in self.comments))

    def test_interrupted_journal_is_not_resumed(self):
        self.comments.append({'body': '<!-- shipyard-pass-plan:pass:a:' + 'a' * 32 + ':0/2:AAAA -->',
                              'user': {'login': 'github-actions[bot]'}})
        self.assertIsNone(runner.pending_plan(self.comments, 'pass:a', 'repos/o/r', ['github-actions[bot]']))

    def test_completion_resumes_after_label_removal(self):
        self.round_marker()
        self.result = {'outcome': 'complete', 'summary': 'Verified.', 'children': []}
        failed = False
        def flaky(path, method='GET', data=None, paginate=False):
            nonlocal failed
            if method == 'DELETE':
                self.issues[1]['labels'] = []
            if method == 'PATCH' and not failed:
                failed = True
                raise RuntimeError('interrupted')
            return self.api(path, method, data, paginate)
        with mock.patch.object(runner, 'api', side_effect=flaky):
            with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                runner.main()
            runner.main()
        self.assertEqual(self.phases, [('verify', 1)])
        self.assertEqual(self.issues[1]['state_reason'], 'completed')
        self.assertEqual(len([c for c in self.comments if ' done -->' in c['body']]), 1)

    def test_dedup_and_caps_and_cycle(self):
        existing = issue(8, state='closed', labels=())
        existing.update(title='old title', body='<!-- shipyard-pass-child:pass:a:a -->')
        self.issues[8] = existing
        self.subs.append(existing)
        runner.main()
        self.assertEqual(len([c for c in self.calls if c[0] == 'POST' and c[1].endswith('/issues')]), 1)
        self.assertIn(8, self.edges[1])
        self.calls.clear()
        self.config += 'max_children = 1\n'
        with self.assertRaisesRegex(ValueError, 'max_children'):
            runner.apply_plan('repos/o/r', 1, 'pass:a', runner.config.pass_config('pass:a', cfg=__import__('tomllib').loads(self.config)), 0, self.result, [])
        self.assertFalse(any(m != 'GET' for m, _, _ in self.calls))
        self.result['children'][0]['depends_on'] = ['b']
        with self.assertRaisesRegex(ValueError, 'cycle'):
            runner.validate(self.result)

    def test_cycle_through_existing_blockers_rejected_before_writes(self):
        for n, key in ((8, 'a'), (9, 'b')):
            item = issue(n, labels=())
            item.update(title=key, body=f'<!-- shipyard-pass-child:pass:a:{key} -->')
            self.issues[n] = item
            self.subs.append(item)
        self.edges[8] = [9]
        with self.assertRaisesRegex(ValueError, 'cycle'):
            runner.main()
        self.assertFalse(any(m != 'GET' for m, _, _ in self.calls))

    def test_parent_child_dependency_cycle_rejected_before_writes(self):
        item = issue(8, labels=())
        item.update(title='a', body='<!-- shipyard-pass-child:pass:a:a -->')
        self.issues[8] = item
        self.subs.append(item)
        self.edges[8] = [1]
        self.result['children'] = [child('a')]
        with self.assertRaisesRegex(ValueError, 'cycle'):
            runner.main()
        self.assertFalse(any(m != 'GET' for m, _, _ in self.calls))

    def test_discovery_child_comments_and_zero_pr_completion(self):
        self.config = '[passes."pass:a"]\nchild_labels = ["discovery"]\n'
        self.subs = [issue(8, state='closed'), issue(9, state='closed')]
        self.round_marker(1)
        self.result = {'outcome': 'complete', 'summary': 'Synthesis of findings.', 'children': []}
        original = self.api
        comments = [
            {'body': '<!-- discovery-report run:1 -->\n' + 'x' * 30000, 'user': {'login': 'trusted'}},
            {'body': 'secret outsider content', 'user': {'login': 'outsider'}},
            {'body': '<!-- agent-status --> transient', 'user': {'login': 'trusted'}},
            {'body': '<!-- agent-outcome: discovery run:1 --> transient', 'user': {'login': 'trusted'}},
            {'body': 'recent substantive', 'user': {'login': 'trusted'}},
        ]
        def api(path, method='GET', data=None, paginate=False):
            if '/collaborators/outsider/' in path:
                return {'permission': 'read'}
            if '/issues/8/comments?' in path:
                self.assertTrue(paginate)
                return comments
            if '/issues/9/comments?' in path:
                return [{'body': 'second child', 'user': {'login': 'trusted'}}]
            return original(path, method, data, paginate)
        with mock.patch.object(runner, 'api', side_effect=api):
            runner.main()
        self.assertTrue(self.invoked_settings['_discovery'])
        first, second = self.context_subs
        self.assertEqual(first['linked_prs'], [])
        bodies = [c['body'] for c in first['comments']]
        self.assertTrue(bodies[0].startswith('<!-- discovery-report'))
        self.assertIn('recent substantive', bodies)
        self.assertNotIn('outsider', str(bodies))
        self.assertNotIn('agent-status', str(bodies))
        self.assertNotIn('agent-outcome', str(bodies))
        self.assertLess(len(json.dumps(first['comments']).encode()), 12000)
        self.assertEqual(second['comments'][0]['body'], 'second child')
        self.assertEqual(self.issues[1]['state'], 'closed')
        self.assertTrue(any('Synthesis of findings.' in c['body'] for c in self.comments))

    def test_child_reports_fit_small_and_multibyte_budgets(self):
        for body, budget in [('<!-- discovery-report -->\n' + 'x' * 4000, 60000 // 20),
                             ('<!-- discovery-report -->\n' + '😀' * 4000, 12000),
                             ('<!-- discovery-report -->\n' + '"\n' * 4000, 3000)]:
            comment = {'body': body, 'user': {'login': 'trusted'}}
            with self.subTest(budget=budget), mock.patch.object(runner, 'api', return_value=[comment]):
                selected = runner.child_comments('repos/o/r', 8, ['trusted'], {}, budget)
                self.assertEqual(len(selected), 1)
                self.assertTrue(selected[0]['body'].startswith('<!-- discovery-report -->'))
                self.assertLess(len(selected[0]['body']), len(body))
                size = len(json.dumps(selected, ensure_ascii=False).encode('utf-8'))
                self.assertLessEqual(size, budget)
                self.assertGreater(size, budget - 10)

    def test_child_trust_cache_is_scoped_to_repository(self):
        first, second = issue(8, state='closed'), issue(9, state='closed')
        second['repository_url'] = 'https://api.github.com/repos/other/repo'
        self.subs = [first, second]
        self.round_marker(1)
        self.result = {'outcome': 'complete', 'summary': 'done', 'children': []}
        original = self.api
        def api(path, method='GET', data=None, paginate=False):
            if '/collaborators/same/' in path:
                return {'permission': 'read' if path.startswith('repos/other/repo/') else 'write'}
            if ('/issues/8/comments?' in path or '/issues/9/comments?' in path):
                return [{'body': 'finding', 'user': {'login': 'same'}}]
            return original(path, method, data, paginate)
        with mock.patch.object(runner, 'api', side_effect=api):
            runner.main()
        self.assertEqual(len(self.context_subs[0]['comments']), 1)
        self.assertEqual(self.context_subs[1]['comments'], [])

    def test_discovery_ancestry_and_lookup_failure(self):
        original = self.api
        def api(path, method='GET', data=None, paginate=False):
            if path.endswith('/issues/1/parent'):
                return issue(20, labels=('discovery',))
            return original(path, method, data, paginate)
        with mock.patch.object(runner, 'api', side_effect=api):
            self.result = {'outcome': 'complete', 'summary': 'done', 'children': []}
            runner.main()
            self.assertTrue(self.invoked_settings['_discovery'])
        self.issues[1]['state'] = 'open'
        self.comments.clear()
        with mock.patch.object(runner.discovery, 'is_discovery', side_effect=runner.discovery.DiscoveryLookupError('failed')):
            with self.assertRaises(runner.discovery.DiscoveryLookupError):
                runner.main()

    def test_verify_receives_linked_pr_details_and_files(self):
        existing = issue(8, state='closed')
        self.issues[8] = existing
        self.subs.append(existing)
        self.timelines[8] = [{'event': 'cross-referenced', 'source': {'issue': {
            'number': 77, 'pull_request': {'url': 'https://api.github.com/repos/o/r/pulls/77'}}}}]
        self.round_marker(0)
        self.result = {'outcome': 'needs_human', 'summary': 'Need review.', 'children': []}
        runner.main()
        self.assertEqual(self.phases, [('verify', 0)])
        self.assertTrue(self.context_subs[0]['linked_prs'][0]['pull_request']['merged'])
        self.assertEqual(self.context_subs[0]['linked_prs'][0]['files'][0]['filename'], 'src/a.py')
        self.assertTrue(any(d == {'labels': ['needs:cto']} for m, p, d in self.calls))
        self.assertFalse(any(d == {'labels': ['needs:human']} for m, p, d in self.calls))
        self.assertEqual(self.issues[1]['state'], 'open')
        self.assertTrue(any('<!-- shipyard-pass:pass:a stopped -->' in c['body'] for c in self.comments))

    def test_stop_is_published_before_cto_and_comment_failure_blocks_route(self):
        self.result = {'outcome': 'needs_human', 'summary': 'Need review.', 'children': []}
        original_api = self.api
        def check_order(path, method='GET', data=None, **kwargs):
            if method == 'POST' and data == {'labels': ['needs:cto']}:
                self.assertTrue(any('Need review.\n\n<!-- shipyard-pass:pass:a stopped -->' in c['body'] for c in self.comments))
            return original_api(path, method, data, **kwargs)
        with mock.patch.object(runner, 'api', side_effect=check_order):
            runner.main()
        self.comments.clear(); self.calls.clear()
        def fail_comment(path, method='GET', data=None, **kwargs):
            if method == 'POST' and path.endswith('/comments'):
                raise RuntimeError('comment failed')
            return original_api(path, method, data, **kwargs)
        with mock.patch.object(runner, 'api', side_effect=fail_comment):
            with self.assertRaisesRegex(RuntimeError, 'comment failed'):
                runner.main()
        self.assertFalse(any(d == {'labels': ['needs:cto']} for _, _, d in self.calls))

    def test_failed_cto_route_preserves_terminal_stop(self):
        self.result = {'outcome': 'needs_human', 'summary': 'Need review.', 'children': []}
        original_api = self.api
        def fail_route(path, method='GET', data=None, **kwargs):
            if method == 'POST' and data == {'labels': ['needs:cto']}:
                raise RuntimeError('label write failed')
            return original_api(path, method, data, **kwargs)
        with mock.patch.object(runner, 'api', side_effect=fail_route):
            with self.assertRaisesRegex(RuntimeError, 'label write failed'):
                runner.main()
        self.assertTrue(any('Need review.\n\n<!-- shipyard-pass:pass:a stopped -->' in c['body'] for c in self.comments))
        self.assertFalse(any(' routed -->' in c['body'] for c in self.comments))

    def test_complete_and_round_limits(self):
        self.round_marker()
        self.result = {'outcome': 'complete', 'summary': 'Verified.', 'children': []}
        runner.main()
        self.assertEqual(self.phases, [('verify', 1)])
        self.assertIn('<!-- shipyard-pass:pass:a done -->', self.comments[-1]['body'])
        self.assertTrue(any(m == 'DELETE' and p.endswith('/labels/pass%3Aa') for m, p, d in self.calls))
        self.assertTrue(any(d == {'labels': ['done']} for m, p, d in self.calls))
        self.assertEqual(self.issues[1]['state_reason'], 'completed')

    def test_followup_and_max_rounds(self):
        self.round_marker()
        runner.main()
        self.assertTrue(any('round:2 -->' in c['body'] for c in self.comments))
        self.calls.clear()
        self.result['summary'] = 'More work.'
        runner.main()
        self.assertTrue(any(d == {'labels': ['needs:cto']} for _, _, d in self.calls))
        self.assertTrue(any('max_rounds' in c['body'] for c in self.comments))
        self.assertTrue(any('<!-- shipyard-pass:pass:a stopped -->' in c['body'] for c in self.comments))
        self.assertFalse(any(p.endswith('/issues') and m == 'POST' for m, p, d in self.calls))
        self.calls.clear(); self.phases.clear()
        runner.main()
        self.assertFalse(self.phases)
        self.assertFalse(any(m != 'GET' for m, _, _ in self.calls))

    def test_cross_repo_subissue_not_deduplicated_by_number_or_title(self):
        other = issue(2, labels=())
        other.update(id=9999, title='a', repository_url='https://api.github.com/repos/other/repo')
        self.subs.append(other)
        self.issues[2] = issue(2, state='closed')
        runner.main()
        creates = [d for m, p, d in self.calls if m == 'POST' and p.endswith('/issues')]
        self.assertEqual([x['title'] for x in creates], ['a', 'b'])
        self.assertIn(3, self.edges[1])

    def test_closed_missing_label_and_pr_skip(self):
        self.issues[1]['state'] = 'closed'
        runner.main()
        self.issues[1]['state'] = 'open'
        self.issues[1]['labels'] = []
        runner.main()
        self.issues[1]['labels'] = [{'name': 'pass:a'}]
        self.issues[1]['pull_request'] = {}
        runner.main()
        self.assertFalse(self.phases)
        self.assertFalse(any(m != 'GET' for m, _, _ in self.calls))

    def test_blocker_and_done_skip(self):
        self.issues[1]['issue_dependencies_summary']['blocked_by'] = 1
        runner.main()
        self.assertFalse(self.phases)
        self.issues[1]['issue_dependencies_summary']['blocked_by'] = 0
        self.comments.append({'body': '<!-- shipyard-pass:pass:a done -->', 'user': {'login': 'github-actions[bot]'}})
        runner.main()
        self.assertFalse(self.phases)

    def test_untrusted_markers_and_live_guard(self):
        with mock.patch.object(runner, 'trusted', return_value=False):
            self.round_marker(user='outsider')
            runner.main()
            self.assertEqual(self.phases, [('audit', 0)])
        self.calls.clear()
        self.issues[1]['issue_dependencies_summary']['blocked_by'] = 0
        def invoke(*args):
            self.issues[1]['issue_dependencies_summary']['blocked_by'] = 1
            return self.result
        with mock.patch.object(runner, 'invoke', side_effect=invoke):
            runner.main()
        self.assertFalse(any(m != 'GET' for m, _, _ in self.calls))


class InvocationTests(unittest.TestCase):
    def settings(self):
        return runner.config.pass_config('pass:a', cfg={'passes': {'pass:a': {}}})

    def test_discovery_prompts_for_audit_and_verify(self):
        settings = self.settings()
        settings['_discovery'] = True
        prompts = []
        def run(args, **kwargs):
            prompts.append(Path(args[-3]).read_text())
            Path(args[-1]).write_text(json.dumps({'outcome': 'complete', 'summary': 'ok', 'children': []}))
            return subprocess.CompletedProcess(args, 0, '', '')
        with tempfile.NamedTemporaryFile() as policy, \
             mock.patch.object(runner.config, 'resolve_models_toml', return_value=Path(policy.name)), \
             mock.patch.object(runner, 'snapshot'), mock.patch.object(runner, 'model_role', return_value='auditor'), \
             mock.patch.object(runner.subprocess, 'run', side_effect=run):
            runner.invoke(settings, 'audit', 0, issue(), [], [])
            runner.invoke(settings, 'verify', 1, issue(), [], [])
        for prompt in prompts:
            self.assertIn('scoped research or experiment', prompt)
            self.assertIn('synthesize trusted child comments', prompt)
            self.assertIn('zero linked PRs', prompt)
            self.assertIn('comprehensive final synthesis report', prompt)

    def test_credentials_scrubbed_and_verify_output_bounded(self):
        settings = self.settings()
        settings['verify_commands'] = [
            "python3 -c \"import os,sys; print(os.getenv('GH_TOKEN','missing'), os.getenv('SHIPYARD_LLM_ENV','missing')); print('x'*21000); print('diagnostic', file=sys.stderr); sys.exit(7)\""
        ]
        observed = {}
        real_run = subprocess.run
        def run(args, **kwargs):
            if isinstance(args, list) and len(args) >= 2 and args[1].endswith('pi-json'):
                observed['env'] = kwargs['env']
                observed['args'] = args
                observed['cwd'] = kwargs['cwd']
                observed['prompt'] = Path(args[-3]).read_text()
                Path(args[-1]).write_text(json.dumps({'outcome': 'complete', 'summary': 'ok', 'children': []}))
                return subprocess.CompletedProcess(args, 0, '', '')
            return real_run(args, **kwargs)
        env = {'GH_TOKEN': 'gh-secret', 'GH_READ_TOKEN': 'read-secret', 'REPO_DIR': '/secret-checkout',
               'SHIPYARD_LLM_ENV': json.dumps({'GH_TOKEN': 'gh-secret', 'ALIAS': 'gh-secret', 'MODEL_KEY': 'llm-secret'})}
        with tempfile.NamedTemporaryFile() as policy, mock.patch.dict(os.environ, env), \
             mock.patch.object(runner.config, 'resolve_models_toml', return_value=Path(policy.name)), \
             mock.patch.object(runner, 'snapshot'), mock.patch.object(runner, 'model_role', return_value='auditor'), \
             mock.patch.object(runner.subprocess, 'run', side_effect=run):
            parent = issue()
            parent['body'] = 'z' * 100000
            result = runner.invoke(settings, 'verify', 1, parent, [], [])
        self.assertEqual(result['outcome'], 'complete')
        self.assertTrue(str(observed['cwd']).endswith('/checkout'))
        self.assertTrue(observed['env']['MODELS_TOML'].endswith('/models.toml'))
        self.assertNotIn('SHIPYARD_MODELS_TOML', observed['env'])
        self.assertNotIn('GH_TOKEN', observed['env'])
        self.assertNotIn('GH_READ_TOKEN', observed['env'])
        self.assertNotIn('REPO_DIR', observed['env'])
        self.assertEqual(json.loads(observed['env']['SHIPYARD_LLM_ENV']), {'MODEL_KEY': 'llm-secret'})
        self.assertIn('missing missing', observed['prompt'])
        self.assertIn('diagnostic', observed['prompt'])
        self.assertIn('"exit_code": 7', observed['prompt'])
        self.assertIn('[output truncated]', observed['prompt'])
        self.assertNotIn('gh-secret', observed['prompt'])
        self.assertIn('[section truncated]', observed['prompt'])
        self.assertLess(len(observed['prompt']), 85000)

    def test_model_invocation_failure_raises(self):
        settings = self.settings()
        with tempfile.NamedTemporaryFile() as policy, \
             mock.patch.object(runner.config, 'resolve_models_toml', return_value=Path(policy.name)), \
             mock.patch.object(runner, 'snapshot'), mock.patch.object(runner, 'model_role', return_value='auditor'), \
             mock.patch.object(runner.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, '', 'boom')) as run:
            with self.assertRaisesRegex(ValueError, 'model invocation failed'):
                runner.invoke(settings, 'audit', 0, issue(), [], [])
            self.assertEqual(run.call_count, 1)
            self.assertTrue(run.call_args.args[0][1].endswith('pi-json'))

    def test_real_pi_harness_uses_materialized_policy_and_scrubbed_driver(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            capture = root / 'driver-env.json'
            stub = root / 'driver.py'
            stub.write_text('''import json, os
from pathlib import Path
Path(os.environ['CAPTURE']).write_text(json.dumps({'gh': os.environ.get('GH_TOKEN'), 'llm': os.environ.get('SHIPYARD_LLM_ENV'), 'read_only': os.environ.get('SHIPYARD_READ_ONLY')}))
answer = json.dumps({'outcome':'complete','summary':'verified','children':[]})
print(json.dumps({'type':'agent_end','messages':[{'role':'assistant','content':[{'type':'text','text':answer}]}]}))
''')
            policy = root / 'policy.toml'
            policy.write_text('[providers.mock]\ndriver = "command"\ncommand = ' + json.dumps([__import__('sys').executable, str(stub)]) +
                              '\n[[roles]]\nname = "auditor"\ntier = "t1"\n[[models]]\ntier = "t1"\nprovider = "mock"\nmodel = "test"\n')
            with mock.patch.dict(os.environ, {'GH_TOKEN': 'gh-secret', 'CAPTURE': str(capture),
                                              'SHIPYARD_LLM_ENV': '{"GH_TOKEN":"gh-secret"}'}), \
                 mock.patch.object(runner.config, 'resolve_models_toml', return_value=policy), \
                 mock.patch.object(runner, 'snapshot'):
                result = runner.invoke(self.settings(), 'audit', 0, issue(), [], [])
            self.assertEqual(result['summary'], 'verified')
            self.assertEqual(json.loads(capture.read_text()), {'gh': None, 'llm': None, 'read_only': '1'})

    def test_validation_enforces_schema_file(self):
        schema = json.loads(runner.SCHEMA.read_text())
        schema['properties']['outcome']['enum'] = ['needs_human']
        with tempfile.NamedTemporaryFile(mode='w') as f:
            json.dump(schema, f)
            f.flush()
            with mock.patch.object(runner, 'SCHEMA', Path(f.name)):
                with self.assertRaisesRegex(ValueError, 'schema enum'):
                    runner.validate({'outcome': 'complete', 'summary': 'ok', 'children': []})
                self.assertEqual(runner.validate({'outcome': 'needs_human', 'summary': 'ok', 'children': []})['outcome'], 'needs_human')

    def test_roles_fall_back_to_first_enabled_role(self):
        with tempfile.NamedTemporaryFile(mode='w') as f:
            f.write('[[roles]]\nname = "auditor"\nenabled = false\n[[roles]]\nname = "cto"\n')
            f.flush()
            with mock.patch.object(runner.config, 'resolve_models_toml', return_value=Path(f.name)):
                self.assertEqual(runner.model_role('missing'), 'cto')
                self.assertEqual(runner.model_role('cto'), 'cto')

    def test_rest_uses_input_json_and_slurped_pages(self):
        with mock.patch.object(runner.gh_tokens, 'run_gh', return_value='[[{"id": 1}], [{"id": 2}]]') as gh:
            self.assertEqual(runner.api('repos/o/r/issues?per_page=100', paginate=True), [{'id': 1}, {'id': 2}])
            gh.assert_called_once_with(['api', 'repos/o/r/issues?per_page=100', '--paginate', '--slurp'], inp=None, retry_not_found=False)
        with mock.patch.object(runner.gh_tokens, 'run_gh', return_value='{}') as gh:
            runner.api('repos/o/r/issues/1/labels', 'POST', {'labels': ['ready']})
            self.assertEqual(gh.call_args.kwargs['inp'], '{"labels": ["ready"]}')
            self.assertIn('--input', gh.call_args.args[0])

    def test_inline_prompt_and_existing_path_with_spaces(self):
        with mock.patch.object(runner.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1)):
            self.assertEqual(runner.configured_prompt('Audit security and/or performance'), 'Audit security and/or performance')
        with mock.patch.object(runner.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)), \
             mock.patch.object(runner, 'git_file', return_value='from main') as read:
            self.assertEqual(runner.configured_prompt('docs/my pass'), 'from main')
            read.assert_called_once_with('docs/my pass')

    def test_files_read_at_main_with_limit(self):
        def output(args):
            self.assertEqual(args[-1], 'origin/main:docs/pass.md')
            return b'4' if 'cat-file' in args else b'test'
        with mock.patch.object(runner.subprocess, 'check_output', side_effect=output):
            self.assertEqual(runner.git_file('docs/pass.md', 4), 'test')
            with self.assertRaisesRegex(ValueError, 'exceeds'):
                runner.git_file('docs/pass.md', 3)
        with self.assertRaises(ValueError):
            runner.git_file('../outside')

    def test_snapshot_allows_internal_links_but_rejects_escape(self):
        def archive(target):
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode='w') as tar:
                entry = tarfile.TarInfo('file')
                entry.size = 4
                tar.addfile(entry, io.BytesIO(b'test'))
                link = tarfile.TarInfo('link')
                link.type = tarfile.SYMTYPE
                link.linkname = target
                tar.addfile(link)
            return stream.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(runner.subprocess, 'check_output', return_value=archive('file')):
                runner.snapshot(Path(tmp))
            self.assertEqual((Path(tmp) / 'link').read_text(), 'test')
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(runner.subprocess, 'check_output', return_value=archive('../outside')):
                with self.assertRaisesRegex(ValueError, 'unsafe link'):
                    runner.snapshot(Path(tmp))

    def test_org_pass_config_and_assets_resolution(self):
        with tempfile.TemporaryDirectory() as org:
            root = Path(org)
            conf = root / '.github/shipyard/config.toml'
            conf.parent.mkdir(parents=True)
            conf.write_text('[passes."org:explain"]\nprompt = "org:prompts/explain.md"\nskills = ["org:guides/style.md"]\n')
            (root / 'prompts').mkdir()
            (root / 'prompts/explain.md').write_text('Explain clearly.')
            (root / 'guides').mkdir()
            (root / 'guides/style.md').write_text('Use # line comments.')
            def absent_cfg(args, **kwargs):
                return subprocess.CompletedProcess(args, 0, '', '')
            with mock.patch.dict(os.environ, {'REPO': 'o/r', 'SHIPYARD_ORG_CONFIG_DIR': org}, clear=True), \
                 mock.patch.object(runner, 'git_file', side_effect=subprocess.CalledProcessError(128, 'git')), \
                 mock.patch.object(runner.subprocess, 'run', side_effect=absent_cfg):
                cfg = runner.load_pass_config('o/r')
                settings = runner.config.pass_config('org:explain', cfg=cfg)
                self.assertIsNotNone(settings)
                self.assertEqual(runner.configured_prompt(settings['prompt']), 'Explain clearly.')
                self.assertEqual(runner.load_skills(settings['skills']), [('org:guides/style.md', 'Use # line comments.')])
        payload = base64.b64encode(b'[passes."org:opt"]\nmax_rounds = 3\n').decode()
        with mock.patch.dict(os.environ, {'REPO': 'o/r'}, clear=True), \
             mock.patch.object(runner, 'git_file', side_effect=subprocess.CalledProcessError(128, 'git')), \
             mock.patch.object(runner.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '', '')), \
             mock.patch.object(runner, 'api', return_value={'content': payload}) as api_call:
            cfg = runner.load_pass_config('o/r')
            self.assertEqual(runner.config.pass_config('org:opt', cfg=cfg)['max_rounds'], 3)
            api_call.assert_called_once_with('repos/o/.github/contents/.github/shipyard/config.toml?ref=main')
        with mock.patch.dict(os.environ, {'REPO': 'o/r'}, clear=True), \
             mock.patch.object(runner, 'git_file', side_effect=subprocess.CalledProcessError(128, 'git')), \
             mock.patch.object(runner.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, '', '')):
            with self.assertRaises(subprocess.CalledProcessError):
                runner.load_pass_config('o/r')


if __name__ == '__main__':
    unittest.main()
