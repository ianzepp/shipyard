import base64
import hashlib
import importlib.machinery
import importlib.util
import json
import io
from contextlib import redirect_stdout
import os
import re
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader('cso_runner', str(HERE / 'run-needs-cso'))
spec = importlib.util.spec_from_loader(loader.name, loader)
cso = importlib.util.module_from_spec(spec)
loader.exec_module(cso)


def finding(severity='high', title='Authorization bypass', path='src/app.py'):
    return dict(title=title, severity=severity, path=path, line=12,
                body='An attacker bypasses authorization. Fix the check. Done when access is denied.')


class FindingTests(unittest.TestCase):
    def setUp(self):
        self.f = finding()
        self.key = cso.finding_key(self.f)

    def test_ignored_tracking_issue_is_noop(self):
        issue = {'state': 'open', 'labels': [{'name': 'needs:cso'}, {'name': 'status:ignore'}]}
        with patch.object(cso, 'REPO', 'o/r'), patch.object(cso, 'ISSUE', '1'), \
             patch.object(cso, 'main_config', return_value={}), \
             patch.object(cso, 'api', side_effect=[{'private': True}, issue]), \
             patch.object(cso, 'gh') as write, patch.object(cso.subprocess, 'run') as model:
            self.assertEqual(cso.main(), 0)
        write.assert_not_called(); model.assert_not_called()

    def test_private_issue_and_dedup(self):
        selected = cso.select([self.f, self.f], {}, set())
        self.assertEqual(len(selected), 1)
        calls = []
        with patch.object(cso, 'gh', side_effect=lambda *args: calls.append(args)):
            self.assertEqual([], cso.file_findings(selected, True, True))
        self.assertEqual(len(calls), 1)
        self.assertIn('labels[]=priority:p1', calls[0])
        self.assertIn('labels[]=status:triage', calls[0])
        self.assertIn('labels[]=status:auto', calls[0])
        self.assertIn(f'<!-- cso-finding key:{self.key} -->', ' '.join(calls[0]))
        self.assertEqual([], cso.select([self.f], {}, {self.key}))

    def test_private_priorities_and_auto_triage(self):
        for severity, priority, triage in [('critical', 'p0', True), ('high', 'p1', True), ('medium', 'p2', False), ('low', 'p2', False)]:
            with self.subTest(severity=severity), patch.object(cso, 'gh') as gh:
                f = finding(severity)
                cso.file_findings([(cso.finding_key(f), f)], True, True)
                args = gh.call_args.args
                self.assertIn('labels[]=priority:' + priority, args)
                self.assertEqual(triage, 'labels[]=status:auto' in args)
        with patch.object(cso, 'gh') as gh:
            cso.file_findings([(self.key, self.f)], True, False)
            self.assertNotIn('labels[]=status:triage', gh.call_args.args)

    def test_public_advisory_and_redaction(self):
        calls = []
        with patch.object(cso, 'gh', side_effect=lambda *args: calls.append(args)):
            self.assertEqual([], cso.file_findings([(self.key, self.f)], False, False))
        self.assertIn('security-advisories', calls[0][3])
        self.assertFalse(any('/issues' in x for x in calls[0]))
        with patch.object(cso, 'gh', side_effect=RuntimeError('permission denied')) as gh:
            self.assertEqual([(self.key, self.f)], cso.file_findings([(self.key, self.f)], False, False))
        self.assertEqual(1, gh.call_count)

    def test_public_low_severity_is_also_private(self):
        f = finding("low")
        with patch.object(cso, "gh") as gh:
            cso.file_findings([(cso.finding_key(f), f)], False, False)
        self.assertIn("security-advisories", " ".join(gh.call_args.args))
        self.assertNotIn("/issues", " ".join(gh.call_args.args))

    def test_severity_waivers_and_cap(self):
        self.assertEqual([], cso.select([self.f], {'min_severity': 'critical'}, set()))
        for waiver in (self.key, self.f['title'], self.f['path'], {'key': self.key}, {'path': self.f['path']}):
            self.assertEqual([], cso.select([self.f], {'accepted_risks': [waiver]}, set()))
        fs = [finding('medium', str(i)) for i in range(8)]
        self.assertEqual(5, len(cso.select(fs, {}, set())))
        with self.assertRaises(ValueError):
            cso.select([self.f], {'min_severity': 'unknown'}, set())
        with self.assertRaises(ValueError):
            cso.select([dict(self.f, severity='unknown')], {}, set())

    def test_invalid_output_is_rejected(self):
        for bad in (dict(self.f, line=0), dict(self.f, body='No remediation'),
                    dict(self.f, path=''), dict(self.f, title='multiple\nlines')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cso.select([bad], {}, set())

    def test_config_reads_main_not_worktree(self):
        with tempfile.TemporaryDirectory() as org, patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': org}), \
             patch.object(cso, 'git', return_value='[cso]\nmin_severity = "high"') as git:
            self.assertEqual('high', cso.main_config()['cso']['min_severity'])
            git.assert_called_once_with('show', 'main:.github/shipyard/config.toml')

    def test_config_layers_org_with_trusted_main(self):
        with tempfile.TemporaryDirectory() as org:
            path = Path(org) / '.github/shipyard/config.toml'
            path.parent.mkdir(parents=True)
            path.write_text('[cso]\nmin_severity="medium"\naccepted_risks=["risk"]\n')
            with patch.dict(os.environ, {'SHIPYARD_ORG_CONFIG_DIR': org}), \
                 patch.object(cso, 'git', return_value='[cso]\nmin_severity="high"\n'):
                self.assertEqual(cso.main_config()['cso'], {'min_severity': 'high', 'accepted_risks': ['risk']})

    def test_last_closed_report_sha(self):
        sha = 'a' * 40
        issues = [dict(number=1, closed_at='2024-01-01'), dict(number=2, closed_at='2025-01-01')]
        with patch.object(cso, 'pages', return_value=[{'body': f'<!-- cso-report sha:{sha} -->'}]) as pages:
            self.assertEqual(sha, cso.last_sha(issues))
            self.assertIn('/2/comments', pages.call_args.args[0])
        with patch.object(cso, 'pages', return_value=[{'body': '<!-- cso-report sha:not-a-sha -->'}]):
            self.assertIsNone(cso.last_sha(issues))

    def test_delta_invalid_and_valid(self):
        with patch.object(cso, 'git', side_effect=['', 'commit', 'file.py']):
            self.assertIn('file.py', cso.delta('a' * 40))
        with patch.object(cso, 'git', side_effect=subprocess.CalledProcessError(1, 'git')):
            self.assertIn('entire repository', cso.delta('a' * 40))


class RunnerTests(unittest.TestCase):
    def run_case(self, private, advisory_fails=False, advisories=(), listing_fails=False, human_pending=False, escrow_fails=False):
        issue = {'state': 'open', 'labels': [{'name': 'needs:cso'}, {'name': 'cso-report'}]}
        if human_pending:
            issue['labels'].append({'name': 'needs:human'})
        requests = []
        events = []
        prompt = []
        def escrow_write(*args):
            events.append("escrow")
            if escrow_fails:
                raise RuntimeError("escrow unavailable")
            return "digest"
        original_file_findings = cso.file_findings
        def file_findings(*args):
            events.append("disclosure")
            return original_file_findings(*args)
        def api(path):
            if path.endswith('/permission'):
                return {'permission': 'write'}
            if path.endswith('/issues/1'):
                return issue
            return {'private': private}
        def gh(*args):
            requests.append(args)
            if advisory_fails and 'security-advisories' in ' '.join(args):
                raise RuntimeError('403')
            return '{}'
        def pages(path):
            if 'security-advisories' in path:
                if listing_fails:
                    raise RuntimeError('403')
                return advisories
            return []
        def run(args, **kwargs):
            if args[0] == 'openssl':
                return subprocess.CompletedProcess(args, 0)
            self.assertNotIn('GH_TOKEN', kwargs['env'])
            prompt.append(Path(args[-3]).read_text())
            Path(args[-1]).write_text(json.dumps({'findings': [finding()]}))
            return subprocess.CompletedProcess(args, 0)
        tools = HERE.parents[1] / 'scripts'
        cfg = {'accepted_risks': ['risk to ignore'], 'min_severity': 'medium', 'escrow_certificate': 'test cert'}
        with patch.object(cso, 'REPO', 'owner/repo'), patch.object(cso, 'ISSUE', '1'), \
             patch.object(cso, 'TOOLS', tools), patch.object(cso, 'api', side_effect=api), \
             patch.object(cso, 'pages', side_effect=pages), patch.object(cso, 'gh', side_effect=gh), \
             patch.object(cso, 'escrow_findings', side_effect=escrow_write) as escrow, \
             patch.object(cso, 'file_findings', side_effect=file_findings), \
             patch.object(cso, 'main_config', return_value={'cso': cfg}), patch.object(cso, 'git', return_value='a' * 40), \
             patch.object(cso.prompts, 'compose_role_overlay', return_value='overlay') as overlay, \
             patch.object(cso.subprocess, 'run', side_effect=run), \
             patch.dict(os.environ, {'ACTOR': 'owner', 'EVENT_NAME': 'issues', 'GH_TOKEN': 'secret'}):
            if escrow_fails:
                with self.assertRaisesRegex(RuntimeError, "escrow unavailable"):
                    cso.main()
                self.assertEqual(["escrow"], events)
                return requests
            self.assertEqual(0, cso.main())
            if not private and escrow.called:
                self.assertEqual(["escrow", "disclosure"], events)
            self.assertEqual('main', overlay.call_args.kwargs['from_ref'])
        self.assertIn('risk to ignore', prompt[0])
        self.assertIn('overlay', prompt[0])
        self.saved = escrow.call_args.args[0] if escrow.called else []
        return requests

    def test_escrow_survives_runner_teardown_and_decrypts(self):
        f = finding()
        f['body'] += 'x' * 50000
        calls = []
        with tempfile.TemporaryDirectory() as td:
            key, cert = Path(td) / 'key.pem', Path(td) / 'cert.pem'
            subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                            '-keyout', str(key), '-out', str(cert), '-subj', '/CN=CSO',
                            '-days', '1'], check=True, capture_output=True)
            log = io.StringIO()
            with patch.object(cso, 'gh', side_effect=lambda *args: calls.append(args)), \
                 patch.object(cso, 'REPO', 'owner/repo'), patch.object(cso, 'ISSUE', '1'), \
                 redirect_stdout(log):
                digest = cso.escrow_findings([('key', f)], cert.read_text())
            self.assertNotIn(f['title'], log.getvalue())
            for call in calls:
                self.assertIn(call[-1][5:], log.getvalue())
            self.assertGreater(len(calls), 1)
            text = repr(calls)
            self.assertNotIn(f['title'], text)
            self.assertNotIn(f['path'], text)
            chunks = [call[-1].split('```\n')[1].split('\n```')[0] for call in calls]
            ciphertext = base64.b64decode(''.join(chunks))
            self.assertEqual(digest, hashlib.sha256(ciphertext).hexdigest())
            for index, call in enumerate(calls, 1):
                self.assertIn(f'part:{index}/{len(calls)}', call[-1])
            decrypted = subprocess.run(['openssl', 'cms', '-decrypt', '-binary', '-inform', 'DER',
                                        '-recip', str(cert), '-inkey', str(key)], input=ciphertext,
                                       capture_output=True, check=True)
            self.assertEqual(f, json.loads(decrypted.stdout)['findings'][0][1])
            failed_log = io.StringIO()
            with patch.object(cso, 'gh', side_effect=RuntimeError('issue write denied')), \
                 redirect_stdout(failed_log), self.assertRaises(RuntimeError):
                cso.escrow_findings([('key', f)], cert.read_text())
            logged = base64.b64decode(''.join(re.findall(r'```\n([^`]+)\n```', failed_log.getvalue())))
            recovered = subprocess.run(['openssl', 'cms', '-decrypt', '-binary', '-inform', 'DER',
                                        '-recip', str(cert), '-inkey', str(key)], input=logged,
                                       capture_output=True, check=True)
            self.assertEqual(f, json.loads(recovered.stdout)['findings'][0][1])

    def test_escrow_failure_stops_disclosure(self):
        with patch.object(cso.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1)), \
             patch.object(cso, 'gh') as gh:
            with self.assertRaises(RuntimeError):
                cso.escrow_findings([('key', finding())], 'bad certificate')
            gh.assert_not_called()

    def test_failed_escrow_never_attempts_advisory(self):
        calls = self.run_case(False, escrow_fails=True)
        self.assertFalse(any('security-advisories' in ' '.join(call) for call in calls))
        self.assertNotIn('state=closed', repr(calls))

    def test_public_requires_certificate_before_model(self):
        issue = {'state': 'open', 'labels': [{'name': 'needs:cso'}]}
        with patch.object(cso, 'api', side_effect=[{'private': False}, {'permission': 'write'}, issue]), \
             patch.object(cso, 'main_config', return_value={}), patch.object(cso.subprocess, 'run') as run, \
             patch.dict(os.environ, {'ACTOR': 'owner', 'EVENT_NAME': 'issues'}):
            with self.assertRaisesRegex(ValueError, 'escrow_certificate'):
                cso.main()
            run.assert_not_called()

    def test_advisory_dedup_and_closed_advisories(self):
        marker = '<!-- cso-finding key:' + cso.finding_key(finding()) + ' -->'
        for state in ('draft', 'triage'):
            calls = self.run_case(False, advisories=[{'state': state, 'description': marker}])
            self.assertFalse(any('security-advisories' in ' '.join(c) for c in calls))
        calls = self.run_case(False, advisories=[{'state': 'closed', 'description': marker}])
        self.assertTrue(any('security-advisories' in ' '.join(c) for c in calls))

    def test_unavailable_advisory_listing_fails_closed(self):
        calls = self.run_case(False, listing_fails=True)
        text = repr(calls)
        self.assertNotIn('security-advisories', text)
        self.assertNotIn('state=closed', text)
        self.assertIn('needs:human', text)
        self.assertEqual(finding(), self.saved[0][1])

    def test_public_rejects_untrusted_trigger(self):
        def api(path):
            return {'permission': 'read'} if path.endswith('/permission') else {'private': False}
        with patch.object(cso, 'api', side_effect=api), patch.object(cso, 'main_config', return_value={}), \
             patch.object(cso, 'gh') as gh, patch.dict(os.environ, {'ACTOR': 'outsider'}):
            with self.assertRaises(ValueError):
                cso.main()
            gh.assert_not_called()

    def test_visibility_failure_is_closed(self):
        with patch.object(cso, 'api', return_value={}), patch.object(cso, 'gh') as gh:
            with self.assertRaises(ValueError):
                cso.main()
            gh.assert_not_called()

    def test_public_fallback_never_exposes_finding(self):
        calls = self.run_case(False, True)
        public = [args for args in calls if 'security-advisories' not in ' '.join(args)]
        text = repr(public)
        self.assertNotIn('Authorization bypass', text)
        self.assertNotIn('src/app.py', text)
        self.assertIn('needs:human', text)
        self.assertIn('cso-report sha:', text)
        self.assertNotIn('state=closed', text)
        self.assertIn('sha256:digest', text)
        self.assertEqual(finding(), self.saved[0][1])

    def test_existing_human_request_is_not_closed_on_rerun(self):
        calls = self.run_case(False, human_pending=True)
        self.assertNotIn('state=closed', repr(calls))

    def test_public_success_only_advisory_contains_details(self):
        calls = self.run_case(False)
        self.assertEqual(1, sum('security-advisories' in ' '.join(c) for c in calls))
        self.assertNotIn('Authorization bypass', repr([c for c in calls if 'security-advisories' not in ' '.join(c)]))

    def test_private_runner_files_issue(self):
        self.assertIn('Authorization bypass', repr(self.run_case(True)))



class ScheduledCsoTests(unittest.TestCase):
    def test_dedup_skips_open_issue(self):
        with patch.object(cso, 'REPO', 'o/r'), patch.object(cso, 'ISSUE', ''), \
             patch.object(cso, 'api', return_value={'private': True}), \
             patch.object(cso, 'main_config', return_value={}), \
             patch.object(cso, 'pages', return_value=[{'pull_request': {}}, {'number': 4}]), \
             patch.object(cso, 'gh') as gh, patch.dict(os.environ, {'EVENT_NAME': 'workflow_dispatch'}):
            self.assertEqual(0, cso.main())
            gh.assert_not_called()

    def test_create_run_and_close(self):
        calls = []
        issue = {'state': 'open', 'labels': [{'name': 'cso-report'}]}
        def api(path):
            return {'private': True} if path == 'repos/o/r' else issue
        def pages(path):
            return [{'pull_request': {}}] if 'labels=needs%3Acso' in path else []
        def gh(*args):
            calls.append(args)
            return '{"number": 10}' if args[:2] == ('api', 'repos/o/r/issues') else '{}'
        def run(args, **kwargs):
            Path(args[-1]).write_text('{"findings": []}')
            return subprocess.CompletedProcess(args, 0)
        with patch.object(cso, 'REPO', 'o/r'), patch.object(cso, 'ISSUE', ''), \
             patch.object(cso, 'api', side_effect=api), patch.object(cso, 'pages', side_effect=pages), \
             patch.object(cso, 'gh', side_effect=gh), patch.object(cso, 'main_config', return_value={}), \
             patch.object(cso, 'git', return_value='a' * 40), patch.object(cso.subprocess, 'run', side_effect=run), \
             patch.object(cso.prompts, 'compose_role_overlay', return_value=''), \
             patch.dict(os.environ, {'EVENT_NAME': 'workflow_dispatch'}):
            self.assertEqual(0, cso.main())
        text = repr(calls)
        self.assertIn('labels[]=cso-report', text)
        self.assertIn('CSO Security Audit (', text)
        self.assertIn('<!-- cso-report -->', text)
        self.assertIn('state=closed', text)


if __name__ == "__main__":
    unittest.main()
