import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent


def git(repo, *args):
    return subprocess.run(['git', *args], cwd=repo, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


class DiscoveryDiffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        git(self.repo, 'init', '-q')
        git(self.repo, 'config', 'user.email', 'test@example.com')
        git(self.repo, 'config', 'user.name', 'Test')
        (self.repo / 'tracked').write_text('before\n')
        (self.repo / 'binary').write_bytes(b'\0before')
        git(self.repo, 'add', '.')
        git(self.repo, 'commit', '-qm', 'initial')

    def diff(self):
        return subprocess.check_output(['python3', str(HERE / 'discovery-diff'), 'HEAD'], cwd=self.repo)

    def test_clean_and_filtered_diffs_with_redaction(self):
        self.assertEqual(self.diff(), b'')
        (self.repo / 'tracked').write_text('staged\n')
        git(self.repo, 'add', 'tracked')
        (self.repo / 'tracked').write_text('changed ghp_' + 'A' * 25 + '\n')
        (self.repo / 'binary').write_bytes(b'\0after')
        (self.repo / 'new file').write_text('hello Bearer secret-value\n')
        (self.repo / 'bytes').write_bytes(b'\0private')
        (self.repo / '.done-when').write_text('HANDIN SECRET')
        (self.repo / 'target').mkdir()
        (self.repo / 'target' / 'ignore').write_text('BUILD SECRET')
        result = self.diff().decode()
        self.assertIn('git status --short', result)
        self.assertIn('-before', result)
        self.assertIn('+changed [REDACTED]', result)
        self.assertIn('+hello Bearer [REDACTED]', result)
        self.assertNotIn('HANDIN SECRET', result)
        self.assertNotIn('BUILD SECRET', result)
        self.assertNotIn('private', result)
        self.assertNotIn('Binary files', result)

    def test_staged_edit_hidden_by_worktree_is_still_reported(self):
        (self.repo / 'tracked').write_text('staged experiment\n')
        git(self.repo, 'add', 'tracked')
        (self.repo / 'tracked').write_text('before\n')
        result = self.diff().decode()
        self.assertIn('Staged experiment:', result)
        self.assertIn('+staged experiment', result)

    def test_truncation_is_byte_bounded(self):
        (self.repo / 'tracked').write_text('é' * 20000)
        result = self.diff()
        self.assertLessEqual(len(result), 12000)
        self.assertIn(b'[... diff truncated ...]', result)
        result.decode('utf-8')


class DiscoveryAgentTests(unittest.TestCase):
    def run_agent(self, driver_rc=0, lookup_error=False, done=None, kind="normal"):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            repo, remote, temp = root / 'repo', root / 'remote.git', root / 'temp'
            repo.mkdir(); temp.mkdir()
            git(root, 'init', '-q', '--bare', str(remote))
            git(repo, 'init', '-q', '-b', 'main')
            git(repo, 'config', 'user.email', 'test@example.com')
            git(repo, 'config', 'user.name', 'Test')
            (repo / 'tracked').write_text('base\n')
            overlay = repo / '.github/shipyard/prompts/discovery.md'
            overlay.parent.mkdir(parents=True)
            overlay.write_text('LOCAL DISCOVERY POLICY')
            git(repo, 'add', '.')
            git(repo, 'commit', '-qm', 'initial')
            git(repo, 'remote', 'add', 'origin', str(remote))
            git(repo, 'push', '-q', 'origin', 'main')
            tools = root / 'tools'
            (tools / 'agent').mkdir(parents=True)
            shutil.copytree(TOOLS / 'lib', tools / 'lib')
            for name in ('done-when', 'discovery-diff', 'bundled-issues'):
                shutil.copy(HERE / name, tools / 'agent' / name)
            proof = tools / 'agent' / 'check-changed'
            proof.write_text('#!/bin/sh\necho invoked > "$TEST_ROOT/proof-called"\nexit 99\n')
            proof.chmod(0o755)
            (tools / 'agent' / 'issue-thread').write_text('print("issue thread")\n')
            (tools / 'agent' / 'ruling').write_text('import sys; sys.exit(1)\n')
            (tools / 'agent' / 'approved-plan').write_text('print("")\n')
            (tools / 'agent' / 'run-driver').write_text('''import os, pathlib, sys
if sys.argv[1] == '--resolve':
 print("PI_MODEL=test; PI_THINKING=''; TOML_BUDGET_S=10; FORMAT=pi-json")
 sys.exit(0)
pathlib.Path(os.environ['TEST_ROOT'], 'brief').write_text(pathlib.Path(sys.argv[2]).read_text())
if os.environ['TEST_KIND'] == 'ignore_after': pathlib.Path(os.environ['TEST_ROOT'], 'ignore_now').touch()
if os.environ['TEST_KIND'] != 'clean':
 pathlib.Path('tracked').write_text('experiment ' + 'x'*15000)
 pathlib.Path('new').write_text('local experiment')
if os.environ['TEST_KIND'] not in ('clean', 'empty'):
 pathlib.Path('.discovery-report.md').write_text('Findings with citations')
if os.environ.get('TEST_DONE'): pathlib.Path('.done-when').write_text(os.environ['TEST_DONE'])
pathlib.Path(sys.argv[4]).write_text('' if os.environ['TEST_KIND'] == 'empty' else 'final reply')
if os.environ['TEST_KIND'] == 'provider': pathlib.Path(sys.argv[4] + '.error').write_text('provider error')
sys.exit(int(os.environ['TEST_RC']))
''')
            cli = root / 'cli'
            cli.write_text('''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ['TEST_ROOT'] + '/calls', 'a') as f: f.write(json.dumps(args)+'\\n')
if any('pulls' in x for x in args): sys.exit(42)
if os.environ['TEST_KIND'] == 'postfail' and any(x.startswith('body=<!-- discovery-report') for x in args): sys.exit(1)
if any(x.endswith('/issues/123') for x in args):
 if os.environ.get('LOOKUP_ERROR'):
  print('HTTP 500', file=sys.stderr); sys.exit(1)
 if '-q' in args: print('status:ignore' if os.environ['TEST_KIND'] == 'ignored' or (os.environ['TEST_KIND'] == 'ignore_after' and os.path.exists(os.environ['TEST_ROOT'] + '/ignore_now')) else 'issue')
 else: print(json.dumps({'number':123,'labels':[{'name':'discovery'}]}))
elif any('/comments' in x for x in args) and '-f' in args: print('42')
''')
            cli.chmod(0o755)
            bindir = root / 'bin'; bindir.mkdir()
            wrapper = bindir / 'git'
            wrapper.write_text('''#!/bin/sh
printf '%s\\n' "$*" >> "$TEST_ROOT/gitcalls"
case "$1" in push|commit) exit 99;; esac
exec "$REAL_GIT" "$@"
''')
            wrapper.chmod(0o755)
            env = dict(os.environ, REPO='example/app', ISSUE='123', AGENT='t2', RUNNER_TEMP=str(temp),
                       ORG_TOOLS=str(tools), SHIPYARD_CLI=str(cli), GITHUB_RUN_ID='77', RUN_URL='url',
                       TEST_ROOT=str(root), TEST_RC=str(driver_rc), TEST_KIND=kind, REAL_GIT=shutil.which('git'), SHIPYARD_ORG_CONFIG_DIR=str(root),
                       PATH=str(bindir) + os.pathsep + os.environ['PATH'], BUDGET_S='10', MODE='implement')
            if lookup_error: env['LOOKUP_ERROR'] = '1'
            if done is not None: env['TEST_DONE'] = done
            with (root / 'stdout').open('w+') as out, (root / 'stderr').open('w+') as err:
                result = subprocess.run(['bash', str(HERE / 'run-agent')], cwd=repo, env=env, stdout=out, stderr=err, timeout=20)
                out.seek(0); err.seek(0)
                result.stdout = out.read(); result.stderr = err.read()
            calls = [json.loads(x) for x in (root / 'calls').read_text().splitlines()]
            gitcalls = (root / 'gitcalls').read_text()
            brief = (root / 'brief').read_text() if (root / 'brief').exists() else ''
            clean = git(repo, 'status', '--porcelain')
            self.assertFalse((root / 'proof-called').exists())
            return result, calls, gitcalls, brief, clean

    def test_complete_and_cutoff_report_without_push_or_pr(self):
        for rc, expected in [(0, 'discovery'), (124, 'discovery-incomplete'), (1, 'discovery-incomplete')]:
            with self.subTest(rc=rc):
                result, calls, gitcalls, brief, clean = self.run_agent(rc)
                self.assertEqual(result.returncode, 0 if rc == 0 else 1, result.stdout + result.stderr)
                bodies = [arg[5:] for call in calls for arg in call if arg.startswith('body=')]
                reports = [b for b in bodies if b.startswith('<!-- discovery-report run:77 sha:')]
                self.assertEqual(len(reports), 1)
                self.assertIn('Findings with citations', reports[0])
                self.assertIn('[... diff truncated ...]', reports[0])
                self.assertIn('Local experiment diff (discarded)', reports[0])
                self.assertTrue(any(f'<!-- agent-outcome: {expected} run:77 -->' in b for b in bodies))
                self.assertIn('LOCAL DISCOVERY POLICY', brief)
                self.assertIn('cannot become a pull request', brief)
                self.assertNotIn('push ', gitcalls)
                self.assertNotIn('commit ', gitcalls)
                self.assertNotIn('ls-remote', gitcalls)
                self.assertNotIn('refs/heads/shipyard/issue', gitcalls)
                self.assertFalse(any('pulls' in arg for call in calls for arg in call))
                self.assertFalse(clean)

    def test_malformed_and_partial_account_are_incomplete(self):
        for done in ('not json', json.dumps({'items': [{'item': 'x', 'met': False, 'evidence': 'unfinished'}]})):
            result, calls, _, _, _ = self.run_agent(done=done)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertTrue(any('agent-outcome: discovery-incomplete' in a for c in calls for a in c))

    def test_final_fallback_clean_diff_and_valid_account(self):
        done = json.dumps({'items': [{'item': 'x', 'met': True, 'evidence': 'measured'}]})
        result, calls, _, _, clean = self.run_agent(kind='clean', done=done)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        reports = [a for c in calls for a in c if a.startswith('body=<!-- discovery-report')]
        self.assertEqual(len(reports), 1)
        self.assertIn('final reply', reports[0])
        self.assertNotIn('Local experiment diff', reports[0])
        self.assertIn('measured', reports[0])
        self.assertFalse(clean)

    def test_empty_findings_and_provider_errors_are_incomplete(self):
        for kind in ('empty', 'provider'):
            result, calls, _, _, clean = self.run_agent(kind=kind)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertTrue(any('agent-outcome: discovery-incomplete' in a for c in calls for a in c))
            self.assertFalse(clean)

    def test_failed_report_post_cleans_and_records_incomplete(self):
        result, calls, _, _, clean = self.run_agent(kind='postfail')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(any('agent-outcome: discovery-incomplete' in a for c in calls for a in c))
        self.assertFalse(clean)

    def test_ignore_added_during_agent_prevents_report_and_dispatch(self):
        result, calls, _, brief, _ = self.run_agent(kind='ignore_after')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(brief)
        self.assertFalse(any('body=<!-- discovery-report' in arg for call in calls for arg in call))
        self.assertFalse(any('pulls' in arg for call in calls for arg in call))
        last_read = max(i for i, call in enumerate(calls) if any(x.endswith('/issues/123') for x in call))
        self.assertFalse(any('-f' in call or '-X' in call for call in calls[last_read + 1:]))

    def test_ignored_issue_never_invokes_agent_or_posts(self):
        result, calls, _, brief, _ = self.run_agent(kind='ignored')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(brief, '')
        self.assertFalse(any('-f' in call or '-X' in call for call in calls))

    def test_lookup_error_fails_before_agent(self):
        result, calls, gitcalls, brief, _ = self.run_agent(lookup_error=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('discovery lookup failed', result.stderr)
        self.assertTrue(any('repos/example/app/issues/123' in c for c in calls))
        self.assertEqual(brief, '')
        self.assertNotIn('push ', gitcalls)
        self.assertFalse(any('pulls' in arg for call in calls for arg in call))


if __name__ == '__main__':
    unittest.main()
