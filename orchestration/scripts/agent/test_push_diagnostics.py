import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("run-agent")


class PushDiagnosticsTest(unittest.TestCase):
    def run_push(self, stderr, succeed_on=0):
        script = SCRIPT.read_text()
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
''' + loop + '\necho SUCCESS\n'
            result = subprocess.run(['bash', '-c', harness], env=env, text=True, capture_output=True)
            self.assertEqual(result.stderr, '')
            self.assertEqual(list(Path(td).iterdir()), [])
            return result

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
