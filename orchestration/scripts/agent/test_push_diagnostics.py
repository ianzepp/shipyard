import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("run-agent")


class PushDiagnosticsTest(unittest.TestCase):
    def run_push(self, stderr, succeed_on=0):
        script = SCRIPT.read_text()
        helpers = script[script.index('sanitize_push_stderr()'):script.index('save_wip()')]
        start = script.index('# Only emit recognized diagnostics')
        loop = script[start:script.index('START=$(git rev-parse HEAD)', start)]
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ, RUNNER_TEMP=td, STDERR=stderr, SUCCEED_ON=str(succeed_on))
            harness = '''
BRANCH=test-branch
count=0
sleep() { echo "sleep:$1"; }
say() { echo "say:$*"; }
fail() { printf 'FAIL:%s\\n' "$1"; exit 1; }
git() {
  count=$((count + 1))
  printf '%s' "$STDERR" >&2
  [ "$count" -eq "$SUCCEED_ON" ]
}
''' + helpers + loop + '\necho SUCCESS\n'
            result = subprocess.run(['bash', '-c', harness], env=env, text=True, capture_output=True)
            self.assertEqual(result.stderr, '')
            self.assertEqual(list(Path(td).iterdir()), [])
            return result

    def test_failure_handler_sanitizes_both_saved_work_pushes(self):
        script = SCRIPT.read_text()
        functions = script[script.index('sanitize_push_stderr()'):script.index('# A run stopped at its budget')]
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ, RUNNER_TEMP=td)
            harness = r'''
AGENT_RAN=1 START=old WIP_SAVED= JOIN=joined BRANCH=branch WIP_PREFIX=wip
GIT_COMMIT_NAME=name GIT_COMMIT_EMAIL=email FINAL=/dev/null WIP_RESUMES=resumes
say() { echo "say:$*"; }
status() { echo "status:$*"; }
rebase_in_progress() { return 1; }
rejoin_history() { return 0; }
git() {
  case "$1" in
    rev-parse) echo "$RUNNER_TEMP" ;;
    merge-base) return 0 ;;
    push) echo 'remote: without `workflows` permission Authorization: Bearer secret' >&2; return 1 ;;
    diff) return 1 ;;
    *) return 0 ;;
  esac
}
''' + functions + '\nfail "push failed"\n'
            result = subprocess.run(['bash', '-c', harness], env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stderr, '')
            self.assertEqual(result.stdout.count('save push failed; sanitized stderr:'), 2)
            self.assertEqual(result.stdout.count('GitHub App lacks workflows permission'), 2)
            self.assertIn('could not push the joined history', result.stdout)
            self.assertIn('could not save the unfinished work', result.stdout)
            self.assertNotIn('secret', result.stdout)
            self.assertNotIn('Authorization', result.stdout)
            self.assertEqual(list(Path(td).iterdir()), [])

    def test_retries_and_sanitizes_all_outputs(self):
        result = self.run_push('remote: HTTP 403 https://user:secret@example.com\nAuthorization: Bearer secret\nfailed to push some refs secret')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.count('sanitized stderr:'), 3)
        self.assertIn('sleep:20', result.stdout)
        self.assertIn('sleep:60', result.stdout)
        self.assertIn('FAIL:push test-branch (three attempts)', result.stdout)
        self.assertIn('HTTP 403 (forbidden).', result.stdout)
        self.assertNotIn('secret', result.stdout)
        self.assertNotIn('Authorization', result.stdout)

    def test_workflow_refusals_fail_fast(self):
        for text in ('refusing to allow a GitHub App to create or update workflow',
                     'without `workflows` permission'):
            with self.subTest(text=text):
                result = self.run_push('remote: ' + text + ' secret')
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout.count('sanitized stderr:'), 1)
                self.assertNotIn('sleep:20', result.stdout)
                self.assertIn('.github/workflows/ changes require human push', result.stdout)
                self.assertNotIn('secret', result.stdout)

    def test_comment_contains_only_tail_and_logs_all_lines(self):
        stderr = 'Authentication failed secret\n' + 'unknown secret\n' * 11 + 'non-fast-forward secret'
        result = self.run_push(stderr)
        self.assertEqual(result.returncode, 1)
        log, comment = result.stdout.split('FAIL:', 1)
        self.assertIn('Authentication failed.', log)
        self.assertNotIn('Authentication failed.', comment)
        self.assertIn('Push rejected (non-fast-forward).', comment)
        self.assertEqual(len(comment.splitlines()), 11)
        self.assertNotIn('secret', result.stdout)

    def test_retry_success_and_empty_stderr(self):
        result = self.run_push('', succeed_on=2)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.count('sanitized stderr:'), 1)
        self.assertIn('[no push stderr]', result.stdout)
        self.assertIn('SUCCESS', result.stdout)


if __name__ == '__main__':
    unittest.main()
