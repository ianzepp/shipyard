"""Tests for the read-only issue research runner."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader('auditor_runner', str(HERE / 'run-needs-auditor'))
spec = importlib.util.spec_from_loader(loader.name, loader)
a = importlib.util.module_from_spec(spec)
loader.exec_module(a)


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = patch.dict(os.environ, {'RUNNER_TEMP': self.tmp.name, 'SHIPYARD_ORG_CONFIG_DIR': self.tmp.name, 'GH_TOKEN': 'secret', 'GH_READ_TOKEN': 'read-secret'}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.saved = (a.REPO, a.ISSUE, a.ACTOR, a.EVENT, a.RUN_ID, a.RUN_URL)
        a.REPO, a.ISSUE, a.ACTOR, a.EVENT, a.RUN_ID, a.RUN_URL = 'o/r', 1, 'actor', 'issues', '42', 'https://run'
        self.addCleanup(self.restore)
        self.issue = {'state': 'open', 'labels': [{'name': a.LABEL}], 'user': {'login': 'author'}, 'author_association': 'OWNER', 'body': 'references #2'}
        self.calls = []
        self.result = {'summary': 'Audited code.', 'audited_scope': 'src', 'findings_count': 1, 'report_markdown': 'High: src/a.py:1'}
        self.failure = False
        self.malformed = False
        self.public = False
        self.permissions = {'actor': 'write', 'author': 'write'}
        self.ghpatch = patch.object(a, 'gh', side_effect=self.gh)
        self.ghpatch.start()
        self.addCleanup(self.ghpatch.stop)
        self.gitpatch = patch.object(a.subprocess, 'check_output', side_effect=self.check_output)
        self.gitpatch.start()
        self.addCleanup(self.gitpatch.stop)
        self.runpatch = patch.object(a.subprocess, 'run', side_effect=self.run_pi)
        self.runpatch.start()
        self.addCleanup(self.runpatch.stop)
        self.overlay = patch.object(a.prompts, 'compose_role_overlay', return_value='overlay')
        self.overlay.start()
        self.addCleanup(self.overlay.stop)

    def test_ignored_issue_is_a_noop(self):
        self.issue['labels'].append({'name': 'status:ignore'})
        self.assertEqual(a.main(), 0)
        self.assertFalse(any('-X' in c or '-f' in c for c in self.calls))

    def restore(self):
        a.REPO, a.ISSUE, a.ACTOR, a.EVENT, a.RUN_ID, a.RUN_URL = self.saved

    def gh(self, *args, **kwargs):
        self.calls.append(args)
        if '-X' in args or '-f' in args:
            return ''
        path = args[-1]
        if '-H' in args:
            return 'diff --git a/file b/file'
        data = {
            'repos/o/r': {'private': not self.public},
            'repos/o/r/issues/1': self.issue,
            'repos/o/r/issues/1/comments?per_page=100': [[{'body': 'see #3 and #2'}]],
            'repos/o/r/issues/2': {'number': 2, 'pull_request': {}},
            'repos/o/r/issues/3': {'number': 3, 'body': 'referenced issue'},
            'repos/o/r/issues/2/comments?per_page=100': [],
            'repos/o/r/issues/3/comments?per_page=100': [],
            'repos/o/r/pulls/2': {'head': {'sha': 'abc'}},
            'repos/o/r/pulls/2/files?per_page=100': [{'filename': 'file'}],
            'repos/o/r/pulls/2/reviews?per_page=100': [{'state': 'APPROVED'}],
            'repos/o/r/commits/abc/check-runs?per_page=100': {'check_runs': []},
            'repos/o/r/issues?state=open&per_page=100': [{'number': 3, 'title': 'Work', 'labels': [], 'assignees': []}],
            'repos/o/r/issues/3/dependencies/blocked_by?per_page=100': [{'number': 4}],
            'repos/o/r/pulls?state=open&per_page=50': [{'number': 2, 'title': 'PR', 'head': {'ref': 'branch'}, 'draft': True, 'labels': []}],
        }
        if '/collaborators/' in path:
            return json.dumps({'permission': self.permissions.get(path.split('/')[4], 'read')})
        return json.dumps(data[path]) if path in data else ''

    def check_output(self, cmd, **kwargs):
        if 'issue-thread' in cmd[1]:
            return 'Issue body references #2 and #3; comment references #2.'
        if cmd[1] == 'rev-parse':
            return 'abcdef\n'
        if cmd[1] == 'log':
            return 'abcdef recent\n'
        raise AssertionError(cmd)

    def run_pi(self, cmd, **kwargs):
        self.assertNotIn('GH_TOKEN', kwargs['env'])
        self.assertNotIn('GH_READ_TOKEN', kwargs['env'])
        prompt = Path(cmd[-3]).read_text()
        self.assertIn('read-only', prompt)
        self.assertIn('overlay', prompt)
        directory = Path(cmd[-3]).parent
        self.assertIn('diff --git', (directory / 'reference-2.md').read_text())
        self.assertIn('APPROVED', (directory / 'reference-2.md').read_text())
        self.assertIn('filename', (directory / 'reference-2.md').read_text())
        self.assertIn('check_runs', (directory / 'reference-2.md').read_text())
        self.assertIn('referenced issue', (directory / 'reference-3.md').read_text())
        self.assertIn('blocked_by: 1', (directory / 'open-issues.md').read_text())
        self.assertIn('branch', (directory / 'open-prs.md').read_text())
        self.assertIn('abcdef recent', (directory / 'recent-commits.txt').read_text())
        Path(cmd[-1]).write_text('bad json' if self.malformed else json.dumps(self.result))
        return type('Proc', (), {'returncode': int(self.failure), 'stdout': '', 'stderr': ''})()

    def test_happy_path(self):
        self.assertEqual(a.main(), 0)
        mutations = [c for c in self.calls if '-f' in c or '-X' in c]
        self.assertEqual(len(mutations), 3)
        self.assertIn('<!-- auditor-report run:42 sha:abcdef -->', mutations[0][-1])
        self.assertIn('state=closed', mutations[1])
        self.assertIn('state_reason=completed', mutations[1])
        self.assertIn('needs%3Aauditor', mutations[2][-1])

    def test_model_failure_and_invalid_output_leave_open(self):
        for failure, malformed in ((True, False), (False, True)):
            with self.subTest(failure=failure, malformed=malformed):
                self.calls.clear()
                self.failure, self.malformed = failure, malformed
                self.assertEqual(a.main(), 2)
                mutations = [c for c in self.calls if '-f' in c or '-X' in c]
                self.assertEqual(len(mutations), 2)
                self.assertIn('Audit failed', mutations[0][-1])
                self.assertIn('https://run', mutations[0][-1])
                self.assertIn('DELETE', mutations[1])

    def test_invalid_schema_output_leaves_issue_open(self):
        self.result['findings_count'] = -1
        self.assertEqual(a.main(), 2)
        mutations = [c for c in self.calls if '-f' in c or '-X' in c]
        self.assertEqual(len(mutations), 2)
        self.assertIn('Audit failed', mutations[0][-1])
        self.assertIn('DELETE', mutations[1])

    def test_coverage_pagination_and_report(self):
        self.issue['body'] = ' '.join(f'#{n}' for n in range(2, 34))
        original = self.gh
        def gh(*args, **kwargs):
            path = args[-1]
            if path == 'repos/o/r/issues/2':
                self.calls.append(args)
                return json.dumps({'number': 2, 'pull_request': {}, 'comments': 205})
            if path in ('repos/o/r/issues/2/comments?per_page=100', 'repos/o/r/issues/2/comments?per_page=100&page=2'):
                self.calls.append(args)
                return json.dumps([{'body': 'comment'}] * 100)
            return original(*args, **kwargs)
        original_pi = self.run_pi
        def run_pi(cmd, **kwargs):
            prompt = Path(cmd[-3]).read_text()
            self.assertIn('Omitted references: #32, #33', prompt)
            self.assertIn('Reference #2 comments truncated: 5 omitted', prompt)
            return original_pi(cmd, **kwargs)
        with patch.object(a, 'gh', side_effect=gh), patch.object(a.subprocess, 'run', side_effect=run_pi):
            self.assertEqual(a.main(), 0)
        body = next(c[-1] for c in self.calls if 'body=<!-- auditor-report' in c[-1])
        self.assertIn('Omitted references: #32, #33', body)
        self.assertIn('Reference #2 comments truncated: 5 omitted', body)
        self.assertTrue(any(c[-1].endswith('comments?per_page=100&page=2') for c in self.calls))

    def test_snapshot_size_reports_complete_omitted_comments(self):
        original = self.gh
        def gh(*args, **kwargs):
            path = args[-1]
            if path == 'repos/o/r/issues/2':
                return json.dumps({'number': 2, 'pull_request': {}, 'comments': 205})
            if path in ('repos/o/r/issues/2/comments?per_page=100', 'repos/o/r/issues/2/comments?per_page=100&page=2'):
                return json.dumps([{'body': 'x' * 6000}] * 100)
            return original(*args, **kwargs)
        def run_pi(cmd, **kwargs):
            directory = Path(cmd[-3]).parent
            prompt = Path(cmd[-3]).read_text()
            snapshot = (directory / 'reference-2.md').read_text()
            comments = json.loads(snapshot.split('## Comments\n\n', 1)[1].split('\n\n## PR', 1)[0])
            self.assertGreater(len(comments), 0)
            self.assertLess(len(comments), 200)
            self.assertIn(f'Reference #2 comments truncated by snapshot size: {200 - len(comments)} omitted', prompt)
            self.assertIn('Reference #2 comments truncated: 5 omitted', prompt)
            self.omitted = 200 - len(comments)
            Path(cmd[-1]).write_text(json.dumps(self.result))
            return type('Proc', (), {'returncode': 0})()
        with patch.object(a, 'gh', side_effect=gh), patch.object(a.subprocess, 'run', side_effect=run_pi):
            self.assertEqual(a.main(), 0)
        body = next(c[-1] for c in self.calls if 'body=<!-- auditor-report' in c[-1])
        self.assertIn(f'Reference #2 comments truncated by snapshot size: {self.omitted} omitted', body)
        self.assertIn('Reference #2 comments truncated: 5 omitted', body)

    def test_oversized_reference_preserves_comment_omission_count(self):
        original = self.gh
        def gh(*args, **kwargs):
            if args[-1] == 'repos/o/r/issues/2':
                return json.dumps({'number': 2, 'body': 'x' * 500000})
            if args[-1] == 'repos/o/r/issues/2/comments?per_page=100':
                return json.dumps([{'body': 'comment'}])
            return original(*args, **kwargs)
        with patch.object(a, 'gh', side_effect=gh):
            coverage = a.write_context(Path(self.tmp.name), '', '#2')
        snapshot = (Path(self.tmp.name) / 'reference-2.md').read_text()
        self.assertLessEqual(len(snapshot), 500000)
        self.assertTrue(snapshot.endswith('## Comments\n\n[]'))
        self.assertIn('Reference #2 snapshot truncated', coverage)
        self.assertIn('Reference #2 comments truncated by snapshot size: 1 omitted', coverage)

    def test_configured_cap_and_unavailable_comment_page(self):
        original = self.gh
        def gh(*args, **kwargs):
            if args[-1] == 'repos/o/r/issues/2/comments?per_page=100':
                self.calls.append(args)
                return ''
            return original(*args, **kwargs)
        def run_pi(cmd, **kwargs):
            prompt = Path(cmd[-3]).read_text()
            self.assertIn('Omitted references: #3', prompt)
            self.assertIn('Reference #2 comments page 1 unavailable', prompt)
            Path(cmd[-1]).write_text(json.dumps(self.result))
            return type('Proc', (), {'returncode': 0})()
        with patch.dict(os.environ, {'AUDITOR_MAX_REFS': '1'}), patch.object(a, 'gh', side_effect=gh), patch.object(a.subprocess, 'run', side_effect=run_pi):
            self.assertEqual(a.main(), 0)
        body = next(c[-1] for c in self.calls if 'body=<!-- auditor-report' in c[-1])
        self.assertIn('Omitted references: #3', body)
        self.assertIn('Reference #2 comments page 1 unavailable', body)

    def test_mutation_failures_preserve_label(self):
        for failure in ('close', 'failure_comment'):
            with self.subTest(failure=failure):
                self.calls.clear()
                self.failure = failure == 'failure_comment'
                original = self.gh
                def gh(*args, **kwargs):
                    if ('state=closed' in args and failure == 'close') or (failure == 'failure_comment' and any('Audit failed' in x for x in args)):
                        self.calls.append(args)
                        raise RuntimeError('posting or close failed')
                    return original(*args, **kwargs)
                with patch.object(a, 'gh', side_effect=gh), self.assertRaises(RuntimeError):
                    a.main()
                self.assertFalse(any('DELETE' in c for c in self.calls))

    def test_public_disclosure_and_redaction(self):
        self.public = True
        token = 'ghp_' + 'a' * 30
        self.result['report_markdown'] = 'token ' + token
        original = self.run_pi
        def run_pi(cmd, **kwargs):
            prompt = Path(cmd[-3]).read_text()
            for text in ('raw unpatched exploit payloads', 'step-by-step vulnerability reproduction', 'needs:cso', 'private security escrow'):
                self.assertIn(text, prompt)
            return original(cmd, **kwargs)
        with patch.object(a.subprocess, 'run', side_effect=run_pi):
            self.assertEqual(a.main(), 0)
        body = next(c[-1] for c in self.calls if 'body=<!-- auditor-report' in c[-1])
        self.assertNotIn(token, body)
        self.assertIn('[REDACTED]', body)

    def test_wrapped_model_output(self):
        self.assertEqual(a.validate({'structured_output': self.result, 'model': 'test'}), self.result)

    def test_public_trust_and_state_guards(self):
        self.public = True
        for change in ('actor', 'author', 'closed', 'pr', 'missing-label'):
            with self.subTest(change=change):
                self.calls.clear()
                old = self.issue.copy()
                if change == 'actor': self.permissions['actor'] = 'read'
                if change == 'author':
                    self.issue['author_association'] = 'NONE'
                    self.permissions['author'] = 'read'
                if change == 'closed': self.issue['state'] = 'closed'
                if change == 'pr': self.issue['pull_request'] = {}
                if change == 'missing-label': self.issue['labels'] = []
                self.assertEqual(a.main(), 0)
                self.assertFalse(any('-f' in c or '-X' in c for c in self.calls))
                self.issue = old
                self.permissions = {'actor': 'write', 'author': 'write'}

    def test_role_fallback_and_override(self):
        file = Path(self.tmp.name) / 'models.toml'
        with patch.object(a.config, 'resolve_models_toml', return_value=file):
            with patch.dict(os.environ, {'AUDITOR_ROLE': ''}):
                for index, expected in enumerate(('auditor', 'pr-audit', 'cto', 'pr-review')):
                    names = ('auditor', 'pr-audit', 'cto', 'pr-review')
                    file.write_text(''.join(f'[[roles]]\nname = "{name}"\nenabled = {str(i >= index).lower()}\n' for i, name in enumerate(names)))
                    self.assertEqual(a.role(), expected)
            with patch.dict(os.environ, {'AUDITOR_ROLE': 'custom'}):
                self.assertEqual(a.role(), 'custom')

    def test_fresh_issue_prevents_closing_dequeued_or_closed_issue(self):
        for change in ('closed', 'removed'):
            with self.subTest(change=change):
                self.calls.clear()
                self.issue['state'], self.issue['labels'] = 'open', [{'name': a.LABEL}]
                def finish(*args, **kwargs):
                    result = self.run_pi(*args, **kwargs)
                    if change == 'closed':
                        self.issue['state'] = 'closed'
                    else:
                        self.issue['labels'] = []
                    return result
                with patch.object(a.subprocess, 'run', side_effect=finish):
                    self.assertEqual(a.main(), 0)
                self.assertFalse(any('-f' in c or '-X' in c for c in self.calls))

    def test_label_delete_404_only(self):
        with patch.object(a, 'gh', side_effect=RuntimeError('HTTP 404 Not Found')):
            a.remove_label()
        with patch.object(a, 'gh', side_effect=RuntimeError('HTTP 403')):
            with self.assertRaises(RuntimeError):
                a.remove_label()

    def test_public_trusted_author_permission_and_dispatch(self):
        self.public = True
        self.issue['author_association'] = 'NONE'
        self.issue['labels'] = []
        a.EVENT = 'workflow_dispatch'
        self.assertEqual(a.main(), 0)
        self.assertTrue(any('state=closed' in c for c in self.calls))

    def test_output_validation(self):
        for field, value in [('summary', ''), ('audited_scope', 3), ('findings_count', True), ('findings_count', -1), ('report_markdown', None)]:
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    a.validate({**self.result, field: value})

    def test_skip_and_hold_labels(self):
        self.assertIn(a.LABEL, a.config.skip_labels())
        import ast
        tree = ast.parse((HERE.parent / 'ready/run-status-ready').read_text())
        hold = next(n.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'HOLD_LABELS' for t in n.targets))
        self.assertIn(a.LABEL, ast.literal_eval(hold))


if __name__ == '__main__':
    unittest.main()
