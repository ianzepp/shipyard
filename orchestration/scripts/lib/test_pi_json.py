import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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
        self.env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ['PATH'], REPO_DIR=str(self.repo), GITHUB_EVENT_NAME='pull_request')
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


if __name__ == '__main__': unittest.main()
