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
        self.env = dict(
            os.environ,
            SHIPYARD_ORG_CONFIG_DIR=str(self.root),
            SHIPYARD_COOLDOWN_DIR=str(self.root / 'cooldowns'),
            PATH=str(self.bin) + os.pathsep + os.environ['PATH'],
            REPO_DIR=str(self.repo),
            GITHUB_EVENT_NAME='pull_request',
        )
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

    def run_triage(self, replies):
        self.save_main('''[providers.first]
driver = "command"
command = ["/bin/true"]
[providers.second]
driver = "command"
command = ["/bin/true"]
[[roles]]
name = "triage"
provider = "first"
model = "m"
order = 1
[[roles]]
name = "triage"
provider = "second"
model = "m"
order = 2
''')
        schema = SCRIPT.parents[1] / 'triage/schema.json'
        module = runpy.run_path(str(SCRIPT))
        attempts = []
        def respond(candidate, prompt, **kwargs):
            attempts.append((candidate.provider, Path(prompt).read_text()))
            return subprocess.CompletedProcess([], 0, json.dumps(replies[len(attempts) - 1]), '')
        argv = [str(SCRIPT), '--role', 'triage', str(self.prompt), str(schema), str(self.out)]
        import io
        with mock.patch.dict(os.environ, self.env, clear=True), \
             mock.patch.object(sys, 'argv', argv), mock.patch.object(sys, 'stderr', new_callable=io.StringIO) as log, \
             mock.patch.object(module['time'], 'sleep'), mock.patch.object(module['drivers'], 'run', respond):
            try:
                module['main']()
                code = 0
            except SystemExit as exc:
                code = exc.code
        return code, attempts, log.getvalue()

    def triage_answer(self):
        return dict(asks='Fix parsing', cto_close='none', failed_pr_route='none',
                    done_on_main='no', done_evidence='', premise_valid=True, premise_note='',
                    language_change=False, ask_clear=True, how_clear=True, one_job=True, size='m',
                    prerequisites=[], operator_question='', tree_check='checked', cross_check='none',
                    priority='p2', p0=False, agent_tier='t2', illegal_done_when=[])

    def test_triage_invalid_fields_retry_then_fallback_and_record(self):
        good = self.triage_answer()
        code, attempts, log = self.run_triage([
            dict(good, ask_clear='private reply'), dict(good, size='private reply'), good])
        self.assertEqual(code, 0, log)
        self.assertEqual([a[0] for a in attempts], ['first', 'first', 'second'])
        self.assertIn('$.ask_clear: expected boolean', attempts[1][1])
        self.assertNotIn('previous reply was invalid', attempts[2][1])
        self.assertIn('$.size: schema enum mismatch', log)
        self.assertNotIn('private reply', log)
        self.assertIn('attempts=3', log)
        self.assertEqual(json.loads(self.out.read_text())['model'], 'second/m')
        verdict = self.root / 'verdict'
        proc = subprocess.run([sys.executable, str(SCRIPT.parents[1] / 'triage/triage-post'),
                               'record', str(self.out)], cwd=self.repo, capture_output=True, text=True,
                              env=dict(self.env, ISSUE='42', RUN_ID='1', RUN_URL='', VERDICT_FILE=str(verdict)))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(verdict.read_text(), 'ready')

    def test_triage_exhaustion_has_no_verdict_or_reply_leak(self):
        good = self.triage_answer()
        code, attempts, log = self.run_triage([
            dict(good, prerequisites=[True]),
            dict(good, illegal_done_when=[dict(line='private reply', reason='', replacement=False)]),
            dict(good, **{'private reply': True}), dict(good, refs=['private reply'])])
        self.assertEqual(code, 2, log)
        self.assertEqual([a[0] for a in attempts], ['first', 'first', 'second', 'second'])
        self.assertIn('$.prerequisites[0]: expected integer', log)
        self.assertIn('$.illegal_done_when[0].replacement', log)
        self.assertIn('$.refs: expected string', log)
        self.assertNotIn('private reply', log)
        self.assertIn('ok=False', log)
        self.assertFalse(self.out.exists())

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

    def test_usage_limit_cooldown_skips_subsequent_probes_and_respects_all_cooled_valve(self):
        cd_dir = self.root / 'cooldowns'
        self.env['SHIPYARD_COOLDOWN_DIR'] = str(cd_dir)
        log_file = self.root / 'invocations.log'
        first_cmd = self.root / 'first_cmd'
        first_cmd.write_text(f'''#!/usr/bin/env python3
import os, sys
from pathlib import Path
Path({str(log_file)!r}).open('a').write('first:' + os.environ.get('SHIPYARD_MODEL', '') + '\\n')
if os.environ.get('FIRST_FAIL', '1') == '1':
    print('429: free-models-per-day limit exceeded', file=sys.stderr)
    sys.exit(1)
print('{{"ok": true}}')
''')
        first_cmd.chmod(0o755)
        second_cmd = self.root / 'second_cmd'
        second_cmd.write_text(f'''#!/usr/bin/env python3
import os
from pathlib import Path
Path({str(log_file)!r}).open('a').write('second:' + os.environ.get('SHIPYARD_MODEL', '') + '\\n')
print('{{"ok": true}}')
''')
        second_cmd.chmod(0o755)
        self.save_main(f'''[gateways.openrouter]
driver = "command"
command = ["{first_cmd}"]
usage_limit = ["free-models-per-day", "rate.?limit"]
hold_min = 5

[gateways.zai]
driver = "command"
command = ["{second_cmd}"]
hold_min = 5

[models."shipyard/default"]
review = ["openrouter/meta/muse-ember-1.1:free", "zai/glm-5.4"]
''')
        # Run 1: openrouter hits per-day limit -> records >=1800s model cooldown & falls back to zai.
        r1 = self.run_role()
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertIn('cooldown 1800s', r1.stderr)
        self.assertEqual(log_file.read_text().splitlines(), ['first:meta/muse-ember-1.1:free', 'second:glm-5.4'])

        # Run 2: openrouter is skipped immediately without invoking first_cmd.
        r2 = self.run_role()
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn('skipping openrouter/meta/muse-ember-1.1:free (cooldown', r2.stderr)
        self.assertEqual(log_file.read_text().splitlines(), [
            'first:meta/muse-ember-1.1:free', 'second:glm-5.4', 'second:glm-5.4',
        ])

        # Safety valve: if BOTH openrouter and zai are cooled, still probes the one expiring soonest (first_cmd here).
        import time
        for p in cd_dir.glob('*.json'):
            p.write_text(json.dumps({'until': time.time() + 10}))
        (cd_dir / 'mod-zai--glm-5.4.json').write_text(json.dumps({'until': time.time() + 600}))
        self.env['FIRST_FAIL'] = '0'
        r3 = self.run_role()
        self.assertEqual(r3.returncode, 0, r3.stderr)
        self.assertEqual(log_file.read_text().splitlines()[-1], 'first:meta/muse-ember-1.1:free')

        # Corrupt Infinity stamp does not crash pi-json, and hold_min=0 ignores existing stamps.
        (cd_dir / 'mod-openrouter--meta_muse-ember-1.1_free.json').write_text('{"until": Infinity}')
        r4 = self.run_role()
        self.assertEqual(r4.returncode, 0, r4.stderr)

    def test_shared_quota_skips_same_gateway_candidates_within_same_run(self):
        cd_dir = self.root / 'cooldowns'
        self.env['SHIPYARD_COOLDOWN_DIR'] = str(cd_dir)
        log_file = self.root / 'shared.log'
        fail_cmd = self.root / 'shared_fail'
        fail_cmd.write_text(f'''#!/usr/bin/env python3
import os, sys
from pathlib import Path
Path({str(log_file)!r}).open('a').write(os.environ.get('SHIPYARD_MODEL', '') + '\\n')
print('usage_limit_reached', file=sys.stderr)
sys.exit(1)
''')
        fail_cmd.chmod(0o755)
        ok_cmd = self.root / 'shared_ok'
        ok_cmd.write_text(f'''#!/usr/bin/env python3
import os
from pathlib import Path
Path({str(log_file)!r}).open('a').write('ok:' + os.environ.get('SHIPYARD_MODEL', '') + '\\n')
print('{{"ok": true}}')
''')
        ok_cmd.chmod(0o755)
        self.save_main(f'''[gateways.codex]
driver = "command"
command = ["{fail_cmd}"]
shared_quota = true
hold_min = 10

[gateways.zai]
driver = "command"
command = ["{ok_cmd}"]

[models."shipyard/default"]
review = ["codex/m1", "codex/m2", "zai/glm-5.4"]
''')
        res = self.run_role()
        self.assertEqual(res.returncode, 0, res.stderr)
        # codex/m2 was skipped within the same run because codex has shared_quota = true.
        self.assertEqual(log_file.read_text().splitlines(), ['m1', 'ok:glm-5.4'])
        self.assertIn("gateway 'codex' cooled earlier in this run", res.stderr)


if __name__ == '__main__': unittest.main()
