import base64
import copy
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import unittest
from unittest import mock

loader = importlib.machinery.SourceFileLoader('run_pr_reconcile', str(Path(__file__).with_name('run-pr-reconcile')))
spec = importlib.util.spec_from_loader(loader.name, loader)
runner = importlib.util.module_from_spec(spec)
loader.exec_module(runner)

SHA = 'a' * 40
MAIN = 'b' * 40


class ReconcileTest(unittest.TestCase):
    def setUp(self):
        self.pr = {'number': 9, 'state': 'open', 'draft': False, 'assignees': [],
                   'labels': [], 'created_at': '2020-01-01T00:00:00Z',
                   'user': {'login': 'writer'}, 'mergeable': True, 'mergeable_state': 'clean',
                   'head': {'ref': 'shipyard/issue-4', 'sha': SHA, 'repo': {'full_name': 'org/repo'}}}
        self.issue = {'number': 4, 'state': 'open', 'assignees': [], 'labels': [{'name': 'status:pick'}]}
        self.issue_comments = [self.comment('<!-- agent-outcome: pr run:1 -->')]
        self.pr_comments = []
        self.checks = [{'name': 'pr-review / pr-review', 'status': 'completed', 'conclusion': 'success', 'id': 1}]
        self.statuses = []
        self.runs = []
        self.reviews = []
        self.review_runs = []
        self.calls = []
        self.locks = {}
        self.commits = {x * 40: {'tree': {'sha': 'tree'}, 'message': 'head'} for x in 'acde'}
        self.run_status = 'in_progress'
        self.permissions = {'writer': 'write', 'bad': 'read'}
        self.cfg = {}
        self.patch = mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=self.gh)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.env = mock.patch.dict(os.environ, {'RUN_ID': '999'}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def comment(self, body, user='github-actions[bot]'):
        return {'body': body, 'user': {'login': user}}

    def gh(self, args, **kwargs):
        self.assertEqual(args[0], 'api')
        path = args[1]
        if path.startswith("repos/org/.github/contents/"):
            raise RuntimeError("HTTP 404")
        method = args[args.index('-X') + 1] if '-X' in args else 'GET'
        data = json.loads(kwargs['inp']) if kwargs.get('inp') else None
        self.calls.append((path, method, data))
        prefix = 'repos/org/repo'
        suffix = path[len(prefix):]
        if suffix == '/git/commits' and method == 'POST':
            sha = f'{len(self.commits):040x}'
            self.commits[sha] = {'tree': {'sha': data['tree']}, 'message': data['message'],
                                 'parents': data['parents']}
            return json.dumps({'sha': sha})
        if suffix.startswith('/git/commits/') and method == 'GET':
            return json.dumps(self.commits[suffix.rsplit('/', 1)[-1]])
        if suffix == '/git/refs' and method == 'POST':
            ref = data['ref'].removeprefix('refs/')
            if ref in self.locks:
                raise RuntimeError('HTTP 422 reference already exists')
            self.locks[ref] = data['sha']
            return '{}'
        if suffix.startswith('/git/ref/heads/shipyard-reconcile-lock/'):
            ref = suffix.removeprefix('/git/ref/')
            if ref not in self.locks:
                raise RuntimeError('HTTP 404')
            return json.dumps({'object': {'sha': self.locks[ref]}})
        if suffix.startswith('/git/refs/heads/shipyard-reconcile-lock/') and method == 'PATCH':
            ref = suffix.removeprefix('/git/refs/')
            if ref not in self.locks:
                raise RuntimeError('HTTP 404')
            if self.locks[ref] not in self.commits[data['sha']]['parents']:
                raise RuntimeError('HTTP 422 not a fast forward')
            self.locks[ref] = data['sha']
            return '{}'
        if suffix.startswith('/git/refs/heads/shipyard-reconcile-lock/') and method == 'DELETE':
            del self.locks[suffix.removeprefix('/git/refs/')]
            return '{}'
        if method != 'GET':
            if suffix == '/issues/4/comments':
                self.issue_comments.append(self.comment(data['body']))
            if suffix == '/issues/9/comments':
                self.pr_comments.append(self.comment(data['body']))
            return json.dumps({'merged': True} if suffix.endswith('/merge') else {})
        if suffix.startswith('/collaborators/'):
            result = {'permission': self.permissions.get(suffix.split('/')[2], 'none')}
        elif suffix == '/pulls/9': result = self.pr
        elif suffix == '/issues/4': result = self.issue
        elif suffix == '/issues/4/parent': raise RuntimeError('HTTP 404')
        elif suffix.startswith('/issues/4/comments?'): result = [self.issue_comments]
        elif suffix.startswith('/issues/9/comments?'): result = [self.pr_comments]
        elif suffix.startswith('/actions/workflows/pr-review.yml/runs?'): result = [{'workflow_runs': self.review_runs}]
        elif suffix.startswith('/actions/runs?'): result = [{'workflow_runs': self.runs}]
        elif suffix.startswith('/actions/runs/'): result = {'status': self.run_status}
        elif suffix == '/commits/main': result = {'sha': MAIN}
        elif suffix.startswith('/compare/'): result = {'status': 'diverged'}
        elif '/check-runs?' in suffix: result = [{'check_runs': self.checks}]
        elif '/statuses?' in suffix: result = [self.statuses]
        elif suffix.startswith('/pulls/9/reviews?'): result = [self.reviews]
        elif suffix == '/contents/.github/shipyard/config.toml?ref=main':
            result = {'content': base64.b64encode(self.cfg.get('toml', b'')).decode()}
        elif suffix == '': result = {'private': False}
        elif suffix.startswith('/pulls?'): result = [[self.pr]]
        else: raise AssertionError((path, method))
        return json.dumps(result)

    def run_pr(self, public=True):
        runner.Reconciler('org/repo', {}, public).reconcile(copy.deepcopy(self.pr))

    def writes(self, suffix):
        return [(m, d) for p, m, d in self.calls if p.endswith(suffix) and m != 'GET']

    def test_discovery_blocks_merge_and_dispatch_and_warns_once(self):
        for inherited in (False, True):
            for condition in ('green', 'failed', 'conflict'):
                with self.subTest(inherited=inherited, condition=condition):
                    self.calls.clear()
                    self.pr_comments.clear()
                    self.pr['labels'] = [{'name': 'status:stuck'}]
                    self.pr['mergeable'] = condition != 'conflict'
                    self.checks[0]['conclusion'] = 'failure' if condition == 'failed' else 'success'
                    self.issue['labels'] = [{'name': 'status:pick'}] + ([] if inherited else [{'name': 'discovery'}])
                    original = runner.api
                    def api(path, *args, **kwargs):
                        if inherited and path.endswith('/issues/4/parent'):
                            return {'number': 3, 'labels': [{'name': 'discovery'}]}
                        return original(path, *args, **kwargs)
                    with mock.patch.object(runner, 'api', side_effect=api):
                        self.run_pr()
                        self.run_pr()
                    self.assertFalse(self.writes('/pulls/9/merge'))
                    self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))
                    self.assertEqual(len(self.writes('/issues/9/comments')), 1)
                    self.assertIn('prohibited', self.pr_comments[0]['body'])
                    self.assertEqual(self.writes('/issues/9/labels')[0][1], {'labels': ['needs:human']})

    def test_discovery_lookup_failure_fails_closed(self):
        for condition in ('green', 'failed', 'conflict'):
            with self.subTest(condition=condition):
                self.calls.clear()
                self.pr['mergeable'] = condition != 'conflict'
                self.checks[0]['conclusion'] = 'failure' if condition == 'failed' else 'success'
                original = runner.api
                def api(path, *args, **kwargs):
                    if path.endswith('/issues/4/parent'):
                        raise RuntimeError('HTTP 503')
                    return original(path, *args, **kwargs)
                with mock.patch.object(runner, 'api', side_effect=api):
                    self.run_pr()
                self.assertFalse(self.writes('/pulls/9/merge'))
                self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))
                self.assertFalse(self.writes('/issues/9/labels'))

    def test_discovery_adds_both_labels_and_warns_when_already_labeled(self):
        self.issue['labels'].append({'name': 'discovery'})
        self.run_pr()
        self.assertEqual(self.writes('/issues/9/labels'),
                         [('POST', {'labels': ['needs:human', 'status:stuck']})])
        self.pr['labels'] = [{'name': 'needs:human'}, {'name': 'status:stuck'}]
        self.pr_comments.clear()
        self.calls.clear()
        self.run_pr()
        self.assertFalse(self.writes('/issues/9/labels'))
        self.assertEqual(len(self.writes('/issues/9/comments')), 1)

    def test_green_pinned_merge_and_branch_delete(self):
        self.run_pr()
        self.assertEqual(self.writes('/pulls/9/merge'), [('PUT', {'merge_method': 'squash', 'sha': SHA})])
        self.assertEqual(self.writes('/git/refs/heads/shipyard/issue-4'), [('DELETE', None)])

    def test_pending_or_missing_waits_and_latest_wins(self):
        self.checks.append({'name': 'pr-review / pr-review', 'status': 'in_progress', 'id': 2})
        self.run_pr()
        self.assertFalse(self.writes('/pulls/9/merge'))
        self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))
        self.checks = []
        self.run_pr()
        self.assertFalse(self.writes('/pulls/9/merge'))

    def test_fix_escalation_dedup_and_bounce(self):
        self.checks[0]['conclusion'] = 'failure'
        self.reviews = [{'state': 'CHANGES_REQUESTED', 'body': 'Fix the test', 'user': {'login': 'writer'}}]
        self.run_pr()
        dispatch = self.writes('/actions/workflows/agent.yml/dispatches')
        self.assertEqual(dispatch[-1][1]['inputs']['agent'], 't1')
        self.assertEqual(dispatch[-1][1]['inputs']['round'], '2')
        self.assertIn('Fix the test', dispatch[-1][1]['inputs']['feedback'])
        self.run_pr()
        self.assertEqual(len(self.writes('/actions/workflows/agent.yml/dispatches')), 1)
        self.issue_comments.append(self.comment('<!-- agent-outcome: pr run:2 -->'))
        self.pr['head']['sha'] = 'c' * 40
        self.run_pr()
        dispatch = self.writes('/actions/workflows/agent.yml/dispatches')
        self.assertEqual(dispatch[-1][1]['inputs']['agent'], 't1')
        self.assertEqual(dispatch[-1][1]['inputs']['round'], '3')
        self.issue_comments.append(self.comment('<!-- agent-outcome: pr run:3 -->'))
        self.pr['head']['sha'] = 'd' * 40
        self.run_pr()
        self.assertEqual(self.writes('/pulls/9'), [('PATCH', {'state': 'closed'})])
        self.assertEqual(self.writes('/issues/4/labels')[-1][1]['labels'], ['status:triage', 'status:auto'])
        self.assertTrue(self.writes('/issues/4/labels/status%3Apick'))
        self.assertTrue(self.writes('/issues/4/labels/status%3Aclaimed'))
        self.assertIn('<!-- agent-bounced -->', self.issue_comments[-1]['body'])

    def test_review_comment_blockers_and_merge_outcomes_do_not_consume_fix_rounds(self):
        self.checks[0]['conclusion'] = 'failure'
        self.issue_comments = [self.comment('<!-- agent-outcome: pr run:1 -->\n**Agent: done** · round 1/3'),
                               self.comment('<!-- agent-outcome: pr run:2 -->\n**Agent: done** · round 1/3')]
        self.reviews = [{'state': 'COMMENTED', 'body': '**PR review: 1 blocking** — repair it',
                         'user': {'login': 'github-actions[bot]'}}]
        self.run_pr()
        inputs = self.writes('/actions/workflows/agent.yml/dispatches')[0][1]['inputs']
        self.assertEqual(inputs['round'], '2')
        self.assertIn('repair it', inputs['feedback'])

    def test_each_matching_required_check_must_pass(self):
        self.checks += [{'name': 'other / pr-review', 'status': 'completed', 'conclusion': 'failure', 'id': 2}]
        self.run_pr()
        self.assertFalse(self.writes('/pulls/9/merge'))
        self.assertTrue(self.writes('/actions/workflows/agent.yml/dispatches'))

    def test_failed_dispatch_leaves_no_marker_and_retries_for_fix_and_merge(self):
        for conflict in (False, True):
            with self.subTest(conflict=conflict):
                self.pr['mergeable_state'] = 'dirty' if conflict else 'clean'
                self.checks[0]['conclusion'] = 'failure'
                original = runner.gh_tokens.run_gh
                def fail_dispatch(args, **kwargs):
                    if args[1].endswith('/dispatches'):
                        raise RuntimeError('HTTP 422 rejected')
                    return original(args, **kwargs)
                with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=fail_dispatch):
                    with self.assertRaisesRegex(RuntimeError, '422'):
                        self.run_pr()
                self.assertFalse(self.locks)
                comments = self.pr_comments if conflict else self.issue_comments
                self.assertFalse(any('pr-reconcile-' in c['body'] for c in comments))
                self.run_pr()
                self.assertEqual(len(self.writes('/actions/workflows/agent.yml/dispatches')), 1)
                self.run_pr()
                self.assertEqual(len(self.writes('/actions/workflows/agent.yml/dispatches')), 1)
                self.calls.clear()

    def test_overlapping_reconcile_is_excluded_until_marker_is_visible(self):
        for conflict in (False, True):
            with self.subTest(conflict=conflict):
                self.pr['mergeable_state'] = 'dirty' if conflict else 'clean'
                self.checks[0]['conclusion'] = 'failure'
                original = runner.gh_tokens.run_gh
                nested = []
                def overlap(args, **kwargs):
                    result = original(args, **kwargs)
                    target = '/issues/9/comments?' if conflict else '/issues/4/comments?'
                    if target in args[1] and not nested:
                        nested.append(True)
                        self.run_pr()  # concurrent reader races with this stale snapshot
                    return result
                with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=overlap):
                    self.run_pr()
                self.assertTrue(nested)
                self.assertEqual(len(self.writes('/actions/workflows/agent.yml/dispatches')), 1)
                self.assertFalse(self.locks)
                self.calls.clear()

    def test_claim_commits_are_unique_within_same_run(self):
        instance = runner.Reconciler('org/repo', {}, True)
        first = instance.lock_commit(SHA, 'working')
        second = instance.lock_commit(SHA, 'working')
        self.assertNotEqual(self.commits[first]['message'], self.commits[second]['message'])

    def test_abandoned_working_lock_recovers_only_after_owner_finishes(self):
        instance = runner.Reconciler('org/repo', {}, True)
        ref = 'heads/shipyard-reconcile-lock/pr-9'
        self.locks[ref] = instance.lock_commit(SHA, 'working')
        self.run_pr()
        self.assertFalse(self.writes('/pulls/9/merge'))
        self.assertIn(ref, self.locks)
        self.run_status = 'completed'
        with mock.patch.dict(os.environ, {'RUN_ID': '1000'}):
            self.run_pr()
        self.assertEqual(len(self.writes('/pulls/9/merge')), 1)
        self.assertFalse(self.locks)

    def test_ambiguous_dispatch_and_interruption_keep_claim_for_fix_and_merge(self):
        import subprocess
        errors = (RuntimeError('HTTP 503'), RuntimeError('HTTP 408'), RuntimeError('HTTP 429'),
                  RuntimeError('connection reset'), subprocess.TimeoutExpired('gh', 90), KeyboardInterrupt())
        for conflict in (False, True):
            for error in errors:
                with self.subTest(conflict=conflict, error=str(error)):
                    self.pr['mergeable_state'] = 'dirty' if conflict else 'clean'
                    self.checks[0]['conclusion'] = 'failure'
                    original = runner.gh_tokens.run_gh
                    def fail_after_accept(args, **kwargs):
                        if args[1].endswith('/dispatches'):
                            original(args, **kwargs)  # GitHub accepted, response lost
                            raise error
                        return original(args, **kwargs)
                    with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=fail_after_accept):
                        expected = KeyboardInterrupt if isinstance(error, KeyboardInterrupt) else RuntimeError
                        with self.assertRaises(expected):
                            self.run_pr()
                    self.assertTrue(self.locks)
                    self.run_status = 'completed'
                    with mock.patch.dict(os.environ, {'RUN_ID': '1000'}):
                        self.run_pr()
                    self.assertEqual(len(self.writes('/actions/workflows/agent.yml/dispatches')), 1)
                    self.assertTrue(self.locks)
                    self.locks.clear()
                    self.calls.clear()
                    self.run_status = 'in_progress'

    def test_unknown_and_legacy_claims_are_not_stolen(self):
        ref = 'heads/shipyard-reconcile-lock/pr-9'
        instance = runner.Reconciler('org/repo', {}, True)
        self.run_status = 'completed'
        for sha in (SHA, instance.lock_commit(SHA, 'unrecognized')):
            with self.subTest(sha=sha):
                self.locks[ref] = sha
                self.run_pr()
                self.assertEqual(self.locks[ref], sha)
                self.assertFalse(self.writes('/pulls/9/merge'))

    def test_completed_dispatch_marker_allows_abandoned_lock_recovery(self):
        self.checks[0]['conclusion'] = 'failure'
        original = runner.gh_tokens.run_gh
        def interrupt_after_marker(args, **kwargs):
            result = original(args, **kwargs)
            if args[1].endswith('/issues/4/comments'):
                raise KeyboardInterrupt()
            return result
        with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=interrupt_after_marker):
            with self.assertRaises(KeyboardInterrupt):
                self.run_pr()
        self.assertTrue(self.locks)
        self.run_status = 'completed'
        with mock.patch.dict(os.environ, {'RUN_ID': '1000'}):
            self.run_pr()
        self.assertFalse(self.locks)
        self.assertEqual(len(self.writes('/actions/workflows/agent.yml/dispatches')), 1)

    def test_competing_recoveries_cannot_both_acquire(self):
        instance = runner.Reconciler('org/repo', {}, True)
        ref = 'heads/shipyard-reconcile-lock/pr-9'
        self.locks[ref] = instance.lock_commit(SHA, 'working')
        self.run_status = 'completed'
        original = runner.gh_tokens.run_gh
        nested = []
        def race(args, **kwargs):
            if '/git/refs/' + ref in args[1] and 'PATCH' in args and not nested:
                nested.append(True)
                with mock.patch.dict(os.environ, {'RUN_ID': '1001'}):
                    self.run_pr()
            return original(args, **kwargs)
        with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=race):
            with mock.patch.dict(os.environ, {'RUN_ID': '1000'}):
                self.run_pr()
        self.assertTrue(nested)
        self.assertEqual(len(self.writes('/pulls/9/merge')), 1)
        self.assertFalse(self.locks)

    def test_competing_recovery_cannot_overwrite_live_successor(self):
        instance = runner.Reconciler('org/repo', {}, True)
        ref = 'heads/shipyard-reconcile-lock/pr-9'
        self.locks[ref] = instance.lock_commit(SHA, 'working')
        self.run_status = 'completed'
        original = runner.gh_tokens.run_gh
        successor = []
        def race(args, **kwargs):
            if '/git/refs/' + ref in args[1] and 'PATCH' in args and not successor:
                with mock.patch.dict(os.environ, {'RUN_ID': '1001'}):
                    successor.append(instance.lock_commit(self.locks[ref], 'working'))
                self.locks[ref] = successor[0]
            return original(args, **kwargs)
        with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=race):
            with mock.patch.dict(os.environ, {'RUN_ID': '1000'}):
                self.run_pr()
        self.assertEqual(self.locks[ref], successor[0])
        self.assertFalse(self.writes('/pulls/9/merge'))

    def test_lock_errors_do_not_mask_unrelated_failures(self):
        original = runner.gh_tokens.run_gh
        def bad_ref(args, **kwargs):
            if args[1].endswith('/git/refs'):
                raise RuntimeError('HTTP 422 invalid sha')
            return original(args, **kwargs)
        with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=bad_ref):
            with self.assertRaisesRegex(RuntimeError, '404'):
                self.run_pr()
        self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))

    def test_marker_failure_retains_lock_after_dispatch(self):
        self.checks[0]['conclusion'] = 'failure'
        original = runner.gh_tokens.run_gh
        def fail_comment(args, **kwargs):
            if args[1].endswith('/issues/4/comments'):
                raise RuntimeError('HTTP 503')
            return original(args, **kwargs)
        with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=fail_comment):
            with self.assertRaisesRegex(RuntimeError, 'inspect dispatch before removing lock'):
                self.run_pr()
        self.assertTrue(self.locks)
        self.assertEqual(len(self.writes('/actions/workflows/agent.yml/dispatches')), 1)
        self.run_pr()
        self.assertEqual(len(self.writes('/actions/workflows/agent.yml/dispatches')), 1)

    def test_conflict_dedup_and_limit(self):
        self.pr['mergeable_state'] = 'dirty'
        self.run_pr()
        dispatch = self.writes('/actions/workflows/agent.yml/dispatches')
        self.assertEqual(dispatch[0][1]['inputs']['mode'], 'merge')
        self.assertEqual(dispatch[0][1]['inputs']['agent'], 't1')
        self.run_pr()
        self.assertEqual(len(self.writes('/actions/workflows/agent.yml/dispatches')), 1)
        self.pr_comments.extend([self.comment(f'<!-- pr-reconcile-merge sha:{x * 40} main:{MAIN} -->') for x in 'cd'])
        self.pr['head']['sha'] = 'e' * 40
        self.run_pr()
        self.assertTrue(self.writes('/pulls/9'))

    def test_ineligible_issue_stuck_and_young_wait(self):
        self.issue['labels'] = []
        self.run_pr()
        self.assertEqual(self.writes('/issues/9/labels'), [('POST', {'labels': ['status:stuck']})])
        self.calls.clear()
        import datetime
        self.pr['created_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.run_pr()
        self.assertFalse(self.writes('/issues/9/labels'))

    def test_hardware_gates(self):
        self.pr['labels'] = [{'name': 'needs:cuda'}]
        self.run_pr()
        self.assertFalse(self.writes('/pulls/9/merge'))
        self.pr['labels'] = []
        self.pr_comments = [self.comment('<!-- hw-verify-fail sha:' + SHA[:12] + ' -->')]
        self.run_pr()
        self.assertFalse(self.writes('/pulls/9/merge'))
        self.pr_comments[0]['user']['login'] = 'bad'
        self.run_pr()
        self.assertTrue(self.writes('/pulls/9/merge'))

    def test_active_run_by_issue_or_branch(self):
        self.runs = [{'id': 2, 'path': '.github/workflows/status-claimed.yml', 'display_title': 'Status Claimed #4'}]
        self.run_pr()
        self.assertFalse(self.writes('/pulls/9/merge'))
        self.runs = [{'id': 3, 'path': '.github/workflows/agent.yml', 'head_branch': 'shipyard/issue-4'}]
        self.run_pr()
        self.assertFalse(self.writes('/pulls/9/merge'))

    def test_fork_and_untrusted_are_skipped(self):
        self.pr['head']['repo']['full_name'] = 'fork/repo'
        self.run_pr()
        self.pr['head']['repo']['full_name'] = 'org/repo'
        self.pr['user']['login'] = 'bad'
        self.run_pr()
        self.assertFalse(self.writes('/pulls/9/merge'))
        self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))

    def test_main_loads_remote_config_and_rejects_untrusted_actor(self):
        self.cfg['toml'] = b'[repo]\nrequired_checks=["ci"]\n'
        with mock.patch.dict(os.environ, {'REPO': 'org/repo', 'PR': '9', 'EVENT_NAME': 'workflow_dispatch', 'ACTOR': 'bad'}):
            runner.main()
        self.assertFalse(self.writes('/pulls/9/merge'))
        self.assertFalse(any('/pulls/9' in p for p, _, _ in self.calls))
        with mock.patch.dict(os.environ, {'REPO': 'org/repo', 'PR': '9', 'EVENT_NAME': 'workflow_dispatch', 'ACTOR': 'writer'}):
            runner.main()
        self.assertFalse(self.writes('/pulls/9/merge'))  # remote policy requires ci

    def test_untrusted_markers_do_not_block_or_spend_rounds(self):
        self.checks[0]['conclusion'] = 'failure'
        self.issue_comments += [self.comment('<!-- agent-outcome: pr run:2 -->', 'bad'),
                                self.comment(f'<!-- pr-reconcile-dispatch sha:{SHA} round:2 -->', 'bad')]
        self.run_pr()
        dispatch = self.writes('/actions/workflows/agent.yml/dispatches')
        self.assertEqual(dispatch[0][1]['inputs']['round'], '2')

    def test_status_pending_blocks_a_failed_check(self):
        self.checks[0]['conclusion'] = 'failure'
        self.statuses = [{'context': 'pr-review', 'state': 'pending', 'id': 2}]
        self.run_pr()
        self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))
        self.assertFalse(self.writes('/pulls/9/merge'))

    def test_missing_config_defaults_and_other_errors_propagate(self):
        original = runner.gh_tokens.run_gh
        def missing(args, **kwargs):
            if '/contents/' in args[1]:
                raise RuntimeError('HTTP 404')
            return original(args, **kwargs)
        with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=missing):
            with mock.patch.dict(os.environ, {'REPO': 'org/repo', 'PR': '9', 'EVENT_NAME': 'push'}):
                runner.main()
        self.assertTrue(self.writes('/pulls/9/merge'))
        def forbidden(args, **kwargs):
            raise RuntimeError('HTTP 403')
        with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=forbidden):
            with mock.patch.dict(os.environ, {'REPO': 'org/repo'}), self.assertRaises(RuntimeError):
                runner.main()

    def test_unconfirmed_merge_never_deletes_branch(self):
        original = runner.gh_tokens.run_gh
        def unconfirmed(args, **kwargs):
            if args[1].endswith('/merge'):
                return '{"merged": false}'
            return original(args, **kwargs)
        with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=unconfirmed):
            with self.assertRaises(RuntimeError):
                self.run_pr()
        self.assertFalse(self.writes('/git/refs/heads/shipyard/issue-4'))

    def test_remote_policy_controls_prefix_bots_and_limits(self):
        self.pr['head']['ref'] = 'custom/issue-4'
        self.pr['user']['login'] = 'automation[bot]'
        self.issue_comments = [self.comment('<!-- agent-outcome: pr run:1 -->', 'automation[bot]')]
        self.checks[0]['conclusion'] = 'failure'
        cfg = {'repo': {'trusted_bots': ['automation[bot]'], 'branch_prefix': 'custom', 'max_rounds': 1}}
        runner.Reconciler('org/repo', cfg, True).reconcile(self.pr)
        self.assertTrue(self.writes('/pulls/9'))
        self.assertTrue(self.writes('/issues/4/labels'))
        self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))

    def test_sweep_and_ruled_gate(self):
        self.cfg['toml'] = b'[repo]\ngate_label="policy"\n'
        self.issue['labels'] += [{'name': 'policy'}, {'name': 'policy:ruled'}]
        with mock.patch.dict(os.environ, {'REPO': 'org/repo', 'PR': '', 'EVENT_NAME': 'push'}):
            runner.main()
        self.assertTrue(self.writes('/pulls/9/merge'))
        self.assertTrue(any(p.endswith('/pulls?state=open&per_page=100') for p, _, _ in self.calls))

    def test_issue_missing_is_stuck_and_errors_are_not_hidden(self):
        original = runner.gh_tokens.run_gh
        def missing(args, **kwargs):
            if args[1].endswith('/issues/4'):
                raise RuntimeError('HTTP 404')
            return original(args, **kwargs)
        with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=missing):
            self.run_pr()
        self.assertTrue(self.writes('/issues/9/labels'))
        def denied(args, **kwargs):
            if args[1].endswith('/issues/4'):
                raise RuntimeError('HTTP 403')
            return original(args, **kwargs)
        with mock.patch.object(runner.gh_tokens, 'run_gh', side_effect=denied):
            with self.assertRaises(RuntimeError):
                self.run_pr()

    def test_status_check_and_gate_policy(self):
        self.checks = []
        self.statuses = [{'context': 'pr-review', 'state': 'success', 'id': 4}]
        self.run_pr()
        self.assertTrue(self.writes('/pulls/9/merge'))
        self.calls.clear()
        self.issue['labels'].append({'name': 'policy'})
        runner.Reconciler('org/repo', {'repo': {'gate_label': 'policy'}}, True).reconcile(self.pr)
        self.assertTrue(self.writes('/issues/9/labels'))

    def test_overrule_review_rerun_uses_reconciler_and_waits_for_new_attempt(self):
        self.pr_comments.append(self.comment(f'<!-- judge-verdict sha:{SHA} -->\n'
                                             '<!-- judge-outcome: overrule -->'))
        self.checks[0]['conclusion'] = 'failure'
        self.review_runs = [{'id': 42, 'head_sha': SHA, 'status': 'completed', 'run_attempt': 1,
                             'pull_requests': [{'number': 9}]}]
        self.run_pr()
        self.assertEqual(len(self.writes('/actions/runs/42/rerun')), 1)
        self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))
        self.assertIn(f'<!-- pr-reconcile-review sha:{SHA} run:42 attempt:1 -->', self.pr_comments[-1]['body'])
        self.run_pr()
        self.assertEqual(len(self.writes('/actions/runs/42/rerun')), 1)
        self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))
        self.review_runs[0].update(status='in_progress', run_attempt=2)
        self.run_pr()
        self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))
        self.review_runs[0]['status'] = 'completed'
        self.checks[0]['conclusion'] = 'success'
        self.run_pr()
        self.assertTrue(self.writes('/pulls/9/merge'))

    def test_overrule_waits_for_matching_completed_review(self):
        self.pr_comments.append(self.comment(f'<!-- judge-verdict sha:{SHA} -->\n'
                                             '<!-- judge-outcome: overrule -->'))
        self.review_runs = [{'id': 42, 'head_sha': SHA, 'status': 'completed',
                             'pull_requests': [{'number': 8}]}]
        self.run_pr()
        self.assertFalse(self.writes('/actions/runs/42/rerun'))
        self.assertFalse(self.writes('/pulls/9/merge'))
        self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))

    def test_overrule_rechecks_head_before_rerun(self):
        self.pr_comments.append(self.comment(f'<!-- judge-verdict sha:{SHA} -->\n'
                                             '<!-- judge-outcome: overrule -->'))
        self.review_runs = [{'id': 42, 'head_sha': SHA, 'status': 'completed',
                             'pull_requests': [{'number': 9}]}]
        original = runner.api
        pulls = 0
        def changed(path, *args, **kwargs):
            nonlocal pulls
            if path.endswith('/pulls/9'):
                pulls += 1
                if pulls == 2:
                    pr = copy.deepcopy(self.pr)
                    pr['head']['sha'] = MAIN
                    return pr
            return original(path, *args, **kwargs)
        with mock.patch.object(runner, 'api', side_effect=changed):
            self.run_pr()
        self.assertFalse(self.writes('/actions/runs/42/rerun'))

    def test_rerun_failure_keeps_lock_to_prevent_duplicate_request(self):
        self.pr_comments.append(self.comment(f'<!-- judge-verdict sha:{SHA} -->\n'
                                             '<!-- judge-outcome: overrule -->'))
        self.review_runs = [{'id': 42, 'head_sha': SHA, 'status': 'completed',
                             'pull_requests': [{'number': 9}]}]
        original = runner.api
        def fail(path, *args, **kwargs):
            if path.endswith('/actions/runs/42/rerun'):
                raise RuntimeError('timeout')
            return original(path, *args, **kwargs)
        with mock.patch.object(runner, 'api', side_effect=fail):
            with self.assertRaisesRegex(RuntimeError, 'review rerun or marker write uncertain'):
                self.run_pr()
        self.assertTrue(self.locks)
        self.assertFalse(self.writes('/pulls/9/merge'))

    def test_untrusted_overrule_does_not_request_review(self):
        self.pr_comments.append(self.comment(f'<!-- judge-verdict sha:{SHA} -->\n'
                                             '<!-- judge-outcome: overrule -->', 'bad'))
        self.run_pr()
        self.assertTrue(self.writes('/pulls/9/merge'))
        self.assertFalse(self.writes('/actions/runs/42/rerun'))

    def test_needs_judge_pauses_dispatch_and_bounce(self):
        self.issue['labels'] = [{'name': 'status:pick'}, {'name': 'needs:judge'}]
        self.checks[0]['conclusion'] = 'failure'
        self.reviews = [{'state': 'CHANGES_REQUESTED', 'body': 'Fix the test', 'user': {'login': 'writer'}}]
        self.run_pr()
        self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))
        self.assertFalse(self.writes('/pulls/9'))
        self.assertFalse(self.writes('/issues/4/labels'))
        self.pr['mergeable_state'] = 'dirty'
        self.run_pr()
        self.assertFalse(self.writes('/actions/workflows/agent.yml/dispatches'))
        self.assertFalse(self.writes('/pulls/9'))
        self.issue['labels'] = [{'name': 'status:pick'}]
        self.checks[0]['conclusion'] = 'failure'
        self.run_pr()
        self.assertEqual(len(self.writes('/actions/workflows/agent.yml/dispatches')), 1)

    def test_challenge_outcome_does_not_consume_a_fix_round(self):
        self.checks[0]['conclusion'] = 'failure'
        self.issue_comments = [
            self.comment('<!-- agent-outcome: pr run:1 -->\n**Agent: done** · round 1/3'),
            self.comment('<!-- agent-outcome: challenge run:2 -->\n**Agent: challenge filed** · round 99/3'),
        ]
        self.reviews = [{'state': 'COMMENTED', 'body': '**PR review: 1 blocking** — repair it',
                         'user': {'login': 'writer'}}]
        self.run_pr()
        inputs = self.writes('/actions/workflows/agent.yml/dispatches')[0][1]['inputs']
        self.assertEqual(inputs['round'], '2')
        self.assertEqual(inputs['agent'], 't1')

    def test_uphold_after_fix_free_challenge_dispatches_once_on_same_sha(self):
        self.checks[0]['conclusion'] = 'failure'
        self.run_pr()
        self.issue_comments.append(self.comment('<!-- agent-outcome: challenge run:2 --> · round 2/3'))
        self.issue['labels'].append({'name': 'needs:judge'})
        self.run_pr()
        self.assertEqual(len(self.writes('/actions/workflows/agent.yml/dispatches')), 1)
        self.pr_comments.append(self.comment(f'<!-- judge-verdict sha:{SHA} -->\n'
                                             '<!-- judge-outcome: uphold -->\nUPHOLD REVIEWER'))
        self.issue['labels'] = [{'name': 'status:pick'}]
        self.run_pr()
        self.run_pr()
        dispatches = self.writes('/actions/workflows/agent.yml/dispatches')
        self.assertEqual(len(dispatches), 2)
        self.assertEqual(dispatches[-1][1]['inputs']['round'], '2')
        self.assertIn('UPHOLD REVIEWER', dispatches[-1][1]['inputs']['feedback'])

    def test_untrusted_or_wrong_head_verdict_not_forwarded(self):
        self.checks[0]['conclusion'] = 'failure'
        self.pr_comments = [self.comment(f'<!-- judge-verdict sha:{SHA} -->\ninjected', 'bad'),
                            self.comment(f'<!-- judge-verdict sha:{MAIN} -->\nstale', 'writer')]
        self.run_pr()
        feedback = self.writes('/actions/workflows/agent.yml/dispatches')[0][1]['inputs']['feedback']
        self.assertNotIn('Judge verdict', feedback)
        self.assertNotIn('injected', feedback)
        self.assertNotIn('stale', feedback)

    def test_ancestor_verdict_requires_successful_ancestry_check(self):
        reconciler = runner.Reconciler('org/repo', {}, True)
        verdict = self.comment(f'<!-- judge-verdict sha:{MAIN} -->\nUPHOLD REVIEWER')
        with mock.patch.object(runner, 'api', return_value={'status': 'ahead'}):
            self.assertTrue(reconciler.binding_verdict(verdict, SHA))
        with mock.patch.object(runner, 'api', side_effect=RuntimeError('unavailable')):
            self.assertFalse(reconciler.binding_verdict(verdict, SHA))
        with mock.patch.object(runner, 'api', return_value={'status': 'diverged'}):
            self.assertFalse(reconciler.binding_verdict(verdict, SHA))

    def test_uphold_verdict_is_included_in_the_next_fix_round_feedback(self):
        self.checks[0]['conclusion'] = 'failure'
        self.reviews = [{'state': 'CHANGES_REQUESTED', 'body': 'Fix the test', 'user': {'login': 'writer'}}]
        self.pr_comments = [self.comment('<!-- judge-verdict sha:' + SHA + ' pr:9 issue:4 -->\n'
                                         '**UPHOLD REVIEWER** repair the real defect')]
        self.run_pr()
        feedback = self.writes('/actions/workflows/agent.yml/dispatches')[0][1]['inputs']['feedback']
        self.assertIn('Judge verdict (binding):', feedback)
        self.assertIn('UPHOLD REVIEWER', feedback)


    def test_explicit_t0_issue_stays_on_t0_for_fix_rounds(self):
        self.checks[0]['conclusion'] = 'failure'
        self.issue['labels'].append({'name': 'agent:t0'})
        self.run_pr()
        dispatch = self.writes('/actions/workflows/agent.yml/dispatches')
        self.assertEqual(dispatch[-1][1]['inputs']['agent'], 't0')
        self.assertEqual(dispatch[-1][1]['inputs']['round'], '2')


if __name__ == '__main__':
    unittest.main()
