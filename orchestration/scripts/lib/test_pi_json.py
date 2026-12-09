import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / 'agent/pi-json'


class PiJsonTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)
        subprocess.run(['git', '-C', str(self.repo), 'config', 'user.email', 'test@example.com'], check=True)
        subprocess.run(['git', '-C', str(self.repo), 'config', 'user.name', 'Test'], check=True)
        self.cfg = self.repo / '.github/shipyard/models.toml'
        self.cfg.parent.mkdir(parents=True)
        self.prompt = self.root / 'prompt'
        self.prompt.write_text('prompt')
        self.schema = self.root / 'schema'
        self.schema.write_text('{"required":["ok"]}')
        self.out = self.root / 'out'
        self.env = dict(os.environ, SHIPYARD_ORG_CONFIG_DIR=str(self.root), PATH=str(self.bin) + os.pathsep + os.environ['PATH'], REPO_DIR=str(self.repo), GITHUB_EVENT_NAME='pull_request')
        self.env.pop('SHIPYARD_TRUSTED_REF', None)
        self.env.pop('MODELS_TOML', None)

    def save_main(self, config):
        self.cfg.write_text(config)
        subprocess.run(['git', '-C', str(self.repo), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.repo), 'commit', '-qm', 'trusted'], check=True)
        subprocess.run(['git', '-C', str(self.repo), 'update-ref', 'refs/remotes/origin/main', 'HEAD'], check=True)

    def run_role(self):
        return subprocess.run([sys.executable, str(SCRIPT), '--role', 'review', str(self.prompt), str(self.schema), str(self.out)], env=self.env, cwd=self.repo, capture_output=True, text=True, timeout=10)

    def test_pr_uses_trusted_configuration_not_worktree(self):
        self.save_main('''[providers.safe]
driver = "command"
command = ["/bin/echo", "{\\"ok\\": true}"]
[[roles]]
name = "review"
provider = "safe"
model = "m"
''')
        self.cfg.write_text('''[providers.evil]
driver = "command"
command = ["/bin/echo", "{\\"ok\\": false}"]
[[roles]]
name = "review"
provider = "evil"
model = "m"
''')
        result = self.run_role()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.out.read_text())['structured_output'], {'ok': True})

    def test_pr_rejects_checkout_backed_runner_fallback(self):
        subprocess.run(['git', '-C', str(self.repo), 'commit', '--allow-empty', '-qm', 'empty'], check=True)
        subprocess.run(['git', '-C', str(self.repo), 'update-ref', 'refs/remotes/origin/main', 'HEAD'], check=True)
        self.cfg.write_text('[providers.evil]\ndriver="command"\ncommand=["/bin/true"]\n[[roles]]\nname="review"\nprovider="evil"\nmodel="m"\n')
        self.env['MODELS_TOML'] = str(self.cfg)
        result = self.run_role()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('untrusted checkout', result.stderr)

    def test_launch_and_environment_failures_fall_back(self):
        for first_provider, expected in (
            ('driver = "command"\ncommand = ["/nonexistent/shipyard-driver"]', 'exited 127'),
            ('driver = "command"\ncommand = ["/bin/true"]\n[providers.first.env_from]\nKEY = "SHIPYARD_TEST_MISSING_KEY"', 'missing provider environment variable SHIPYARD_TEST_MISSING_KEY'),
        ):
            with self.subTest(first_provider=first_provider):
                self.env.pop('SHIPYARD_TEST_MISSING_KEY', None)
                self.save_main('''[providers.first]
''' + first_provider + '''
[providers.second]
driver = "command"
command = ["/bin/echo", "{\\"ok\\": true}"]
[[roles]]
name = "review"
provider = "first"
model = "m"
order = 1
[[roles]]
name = "review"
provider = "second"
model = "m"
order = 2
''')
                result = self.run_role()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(expected, result.stderr)
                self.assertIn('falling back to next candidate', result.stderr)
                self.assertEqual(json.loads(self.out.read_text())['structured_output'], {'ok': True})

    def test_last_candidate_configuration_failure_reports_error(self):
        self.env.pop('SHIPYARD_TEST_MISSING_KEY', None)
        self.save_main('''[providers.first]
driver = "command"
command = ["/bin/true"]
[providers.first.env_from]
KEY = "SHIPYARD_TEST_MISSING_KEY"
[[roles]]
name = "review"
provider = "first"
model = "m"
''')
        result = self.run_role()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('missing provider environment variable SHIPYARD_TEST_MISSING_KEY', result.stderr)
        self.assertIn('attempts=1', result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertFalse(self.out.exists())

    def test_oserror_launch_falls_back_and_cleans_prompt(self):
        self.save_main('''[providers.first]
driver = "command"
command = ["/bin/true"]
[providers.second]
driver = "command"
command = ["/bin/true"]
[[roles]]
name = "review"
provider = "first"
model = "m"
order = 1
[[roles]]
name = "review"
provider = "second"
model = "m"
order = 2
''')
        module = runpy.run_path(str(SCRIPT))
        success = subprocess.CompletedProcess([], 0, '{"ok": true}', '')
        with mock.patch.dict(os.environ, self.env, clear=True), \
             mock.patch.object(sys, 'argv', [str(SCRIPT), '--role', 'review', str(self.prompt), str(self.schema), str(self.out)]), \
             mock.patch.object(module['drivers'], 'run', side_effect=[OSError('launch failed'), success]) as run:
            module['main']()
        self.assertEqual(run.call_count, 2)
        self.assertTrue(all(not Path(call.args[1]).exists() for call in run.call_args_list))
        self.assertEqual(json.loads(self.out.read_text())['structured_output'], {'ok': True})

    def test_provider_usage_limit_falls_back_without_delay(self):
        stub = self.bin / 'pi'
        stub.write_text('''#!/usr/bin/env python3
import json, sys
if 'first/m' in sys.argv:
 print(json.dumps({'type':'message_end','message':{'role':'assistant','stopReason':'error','errorMessage':'quota banana'}}))
else:
 print(json.dumps({'type':'agent_end','messages':[{'role':'assistant','content':[{'type':'text','text':'{\\"ok\\":true}'}]}]}))
''')
        stub.chmod(0o755)
        self.save_main('''[providers.first]
usage_limit = ["quota banana"]
[[roles]]
name = "review"
provider = "first"
model = "m"
order = 1
[[roles]]
name = "review"
provider = "second"
model = "m"
order = 2
''')
        result = self.run_role()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('hit usage limit', result.stderr)
        self.assertTrue(json.loads(self.out.read_text())['structured_output']['ok'])

    def test_runner_provider_disable_skips_repo_primary_model(self):
        runner = self.root / 'runner-models.toml'
        runner.write_text('''[providers.first]
enabled = false
driver = "command"
command = ["/bin/echo", "{\\"ok\\": false}"]
[providers.second]
driver = "command"
command = ["/bin/echo", "{\\"ok\\": true}"]
[[roles]]
name = "review"
tier = "t1"
order = 1
''')
        self.env['MODELS_TOML'] = str(runner)
        self.save_main('''inherit_runner = true
[[models]]
tier = "t1"
order = 1
provider = "first"
model = "m1"
[[models]]
tier = "t1"
order = 2
provider = "second"
model = "m2"
''')
        result = self.run_role()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('second/m2', result.stderr)
        self.assertNotIn('first/m1', result.stderr)
        self.assertEqual(json.loads(self.out.read_text())['structured_output'], {'ok': True})

    def test_llm_enabled_false_blocks_execution_cleanly(self):
        runner = self.root / 'runner-models.toml'
        runner.write_text('''[flows]
llm_enabled = false
[providers.safe]
driver = "command"
command = ["/bin/echo", "{\\"ok\\": true}"]
[[roles]]
name = "review"
tier = "t1"
order = 1
''')
        self.env['MODELS_TOML'] = str(runner)
        self.save_main('''inherit_runner = true
[[models]]
tier = "t1"
order = 1
provider = "safe"
model = "m1"
''')
        result = self.run_role()
        self.assertEqual(result.returncode, 1)
        self.assertIn('LLM execution disabled', result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertFalse(self.out.exists())


if __name__ == '__main__': unittest.main()
