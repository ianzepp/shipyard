import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
import drivers
import models


class DriversTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.prompt = self.root / 'prompt'
        self.prompt.write_text('hello driver')
        self.capture = self.root / 'capture'
        self.stub = self.root / 'stub'
        self.stub.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
p = os.environ.get('PI_CODING_AGENT_DIR')
data = {'argv': sys.argv[1:], 'stdin': sys.stdin.read(), 'token': os.environ.get('GH_TOKEN'), 'mapped': os.environ.get('MAPPED'), 'api_key': os.environ.get('API_KEY'), 'claude_oauth': os.environ.get('CLAUDE_CODE_OAUTH_TOKEN'), 'anthropic_key': os.environ.get('ANTHROPIC_API_KEY'), 'xai_key': os.environ.get('XAI_API_KEY'), 'dir': p, 'shipyard': {k:v for k,v in os.environ.items() if k.startswith('SHIPYARD_')}}
if p:
 data['models'] = json.loads((Path(p)/'models.json').read_text())
 data['mode'] = (Path(p)/'models.json').stat().st_mode & 0o777
 data['dir_mode'] = Path(p).stat().st_mode & 0o777
Path(os.environ['CAPTURE']).write_text(json.dumps(data))
print(os.environ.get('STUB_OUTPUT', 'hello'))
sys.exit(int(os.environ.get('STUB_RC', '0')))
''')
        self.stub.chmod(0o755)
        for name in ('pi', 'claude', 'codex', 'grok'):
            (self.root / name).symlink_to(self.stub)
        self.env = patch.dict(os.environ, {'PATH': str(self.root) + os.pathsep + os.environ['PATH'], 'CAPTURE': str(self.capture), 'GH_TOKEN': 'secret', 'SHIPYARD_LLM_ENV': '{"KEY":"mapped-secret","API_KEY":"api-secret"}'}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def candidate(self, driver, **kw):
        cfg = models.ProviderConfig('example', driver=driver, env_from={'MAPPED': 'KEY'}, **kw)
        return models.ModelCandidate('example', 'route', 'model', 'high', 60, driver, cfg)

    def test_trusted_ref_inherits_org_models_without_untrusted_fallback(self):
        import subprocess
        org = self.root / 'org'
        org_path = org / '.github/shipyard/models.toml'
        org_path.parent.mkdir(parents=True)
        org_path.write_text('inherit_runner=false\n[[models]]\ntier="t1"\nmodel="org"\n')
        repo = self.root / 'repo'
        repo.mkdir()
        subprocess.run(['git', 'init', '-q', str(repo)], check=True)
        subprocess.run(['git', '-C', str(repo), 'config', 'user.email', 'test@example.com'], check=True)
        subprocess.run(['git', '-C', str(repo), 'config', 'user.name', 'Test'], check=True)
        (repo / 'README').write_text('trusted')
        subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(repo), 'commit', '-qm', 'base'], check=True)
        with patch.dict(os.environ, {'REPO_DIR': str(repo), 'SHIPYARD_ORG_CONFIG_DIR': str(org)}):
            self.assertEqual(drivers.load_config('HEAD')['models'][0]['model'], 'org')

    def test_dynamic_pi_cleanup_success_and_failure(self):
        c = self.candidate('pi', base_url='https://example.test', api='openai-completions', api_key_env='API_KEY')
        for rc in (0, 1):
            with patch.dict(os.environ, {'STUB_RC': str(rc)}):
                result = drivers.run(c, str(self.prompt))
            data = json.loads(self.capture.read_text())
            self.assertEqual(result.returncode, rc)
            self.assertFalse(Path(data['dir']).exists())
            self.assertEqual(data['mode'], 0o600)
            self.assertEqual(data['dir_mode'], 0o700)
            self.assertEqual(data['api_key'], 'api-secret')
            self.assertEqual(data['models']['providers']['route']['apiKey'], 'API_KEY')
            self.assertNotIn('api-secret', json.dumps(data['models']))
            self.assertEqual(data['mapped'], 'mapped-secret')
            self.assertIsNone(data['token'])
            self.assertIn('--no-mcp', data['argv'])

    def test_dynamic_pi_cleanup_when_executable_missing(self):
        c = self.candidate('pi', base_url='https://example.test')
        with patch.dict(os.environ, {'PATH': str(self.root / 'missing'), 'TMPDIR': str(self.root)}), \
             patch.object(tempfile, 'tempdir', str(self.root)):
            with self.assertRaises(FileNotFoundError):
                drivers.run(c, str(self.prompt))
        self.assertEqual(list(self.root.glob('shipyard-pi-*')), [])

    def test_legacy_pi_keeps_existing_agent_dir(self):
        with patch.dict(os.environ, {'PI_CODING_AGENT_DIR': str(self.root / 'runner')}):
            (self.root / 'runner').mkdir()
            (self.root / 'runner/models.json').write_text('{}')
            result = drivers.run(self.candidate('pi'), str(self.prompt))
        self.assertEqual(result.returncode, 0)
        self.assertTrue((self.root / 'runner/models.json').exists())
        self.assertEqual(json.loads(self.capture.read_text())['dir'], str(self.root / 'runner'))

    def test_claude_codex_and_command_stream(self):
        events = {
            'claude': [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'Read', 'input': {'path': 'a'}}]}}, {'type': 'result', 'result': 'answer', 'usage': {'input_tokens': 3, 'output_tokens': 2}}],
            'codex': [{'type': 'item.completed', 'item': {'type': 'command_execution', 'command': 'ls'}}, {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'answer'}}, {'type': 'turn.completed', 'usage': {'input_tokens': 3, 'output_tokens': 2}}],
            'grok': [{'type': 'system', 'subtype': 'init'}, {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'Let me inspect.'}]}}, {'type': 'tool_call', 'subtype': 'started', 'tool_call': {'readToolCall': {'args': {'path': 'a'}}}}, {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'answer'}]}}, {'type': 'result', 'subtype': 'success', 'is_error': False, 'result': 'Let me inspect.answer', 'usage': {'inputTokens': 3, 'outputTokens': 2, 'cacheReadTokens': 1, 'reasoningTokens': 4}}],
            'command': [{'type': 'tool_execution_start', 'toolName': 'read', 'args': {}}, {'type': 'message_end', 'message': {'role': 'assistant', 'usage': {'input': 3, 'output': 2}}}, {'type': 'agent_end', 'messages': [{'role': 'assistant', 'content': [{'type': 'text', 'text': 'answer'}]}]}],
        }
        for driver, stream in events.items():
            with self.subTest(driver=driver):
                cfg = {'command': [str(self.stub)]} if driver == 'command' else {}
                c = self.candidate(driver, **cfg)
                seen = []
                with patch.dict(os.environ, {'STUB_OUTPUT': '\n'.join(map(json.dumps, stream))}):
                    result = drivers.run(c, str(self.prompt), event_sink=seen.append)
                data = json.loads(self.capture.read_text())
                self.assertEqual(data['stdin'], 'hello driver')
                self.assertEqual(data['mapped'], 'mapped-secret')
                self.assertEqual(data['shipyard']['SHIPYARD_MODE'], 'role')
                self.assertEqual(data['shipyard']['SHIPYARD_READ_ONLY'], '1')
                self.assertEqual(data['shipyard']['SHIPYARD_MODEL'], 'model')
                self.assertEqual(data['shipyard']['SHIPYARD_REASONING'], 'high')
                self.assertEqual(data['shipyard']['SHIPYARD_SCHEMA_FILE'], '')
                self.assertEqual(data['shipyard']['SHIPYARD_PROMPT_FILE'], str(self.prompt))
                self.assertNotIn('SHIPYARD_LLM_ENV', data['shipyard'])
                self.assertIsNone(data['token'])
                self.assertIn('tool_execution_start', ''.join(seen))
                reply, usage, provider, model, error = drivers.parse_pi_json_stream(''.join(seen))
                self.assertEqual(reply, 'answer')
                self.assertEqual(usage['input'], 3)
                self.assertEqual(usage['output'], 2)
                self.assertFalse(error)
                if driver != 'command':
                    self.assertEqual((provider, model), ('example', 'model'))
                if driver == 'claude': self.assertIn('--allowedTools', data['argv'])
                if driver == 'codex': self.assertIn('read-only', data['argv'])
                if driver == 'grok':
                    self.assertIn('--tools', data['argv'])
                    self.assertIn('MCPTool(*)', data['argv'])
                    self.assertIn('--no-subagents', data['argv'])
                    self.assertIn('--disable-web-search', data['argv'])
                    self.assertEqual(data['argv'][data['argv'].index('--reasoning-effort') + 1], 'high')
                    self.assertEqual(usage['cache_read'], 1)
                    self.assertEqual(usage['reasoning'], 4)
        with self.assertRaisesRegex(ValueError, 'trusted'):
            drivers.run(self.candidate('command', command=[str(self.stub)]), str(self.prompt), trusted=False)

    def test_dynamic_pi_api_key_file_and_compat_and_trust_guard(self):
        key_file = self.root / 'proxy-token'
        key_file.write_text('super-secret-proxy-token\n')
        c = self.candidate(
            'pi',
            base_url='http://hub.local:18180/openrouter/v1',
            api='openai-completions',
            api_key_file=str(key_file),
            compat={'thinkingFormat': 'deepseek'},
            context_window=128000,
            max_tokens=16384,
            reasoning=True,
        )
        # Untrusted context rejects api_key_file.
        with self.assertRaisesRegex(ValueError, 'api_key_file requires trusted'):
            drivers.run(c, str(self.prompt), trusted=False)
        # Trusted context reads key into env var without writing secret into models.json.
        res = drivers.run(c, str(self.prompt), trusted=True)
        self.assertEqual(res.returncode, 0)
        data = json.loads(self.capture.read_text())
        prov = data['models']['providers']['route']
        self.assertEqual(prov['apiKey'], '${SHIPYARD_PROVIDER_API_KEY}')
        self.assertEqual(prov['compat'], {'thinkingFormat': 'deepseek'})
        self.assertEqual(prov['models'][0]['contextWindow'], 128000)
        self.assertEqual(prov['models'][0]['maxTokens'], 16384)
        self.assertTrue(prov['models'][0]['reasoning'])
        self.assertNotIn('super-secret-proxy-token', json.dumps(data['models']))
        # Gateway with only compat/context_window/max_tokens/reasoning/thinking_level_map still generates dynamic pi models.json.
        meta_only = self.candidate(
            'pi',
            compat={'thinkingFormat': 'deepseek'},
            context_window=64000,
            max_tokens=8192,
            reasoning=True,
            thinking_level_map={'low': 'low', 'high': 'high'},
        )
        res2 = drivers.run(meta_only, str(self.prompt), trusted=True)
        self.assertEqual(res2.returncode, 0)
        data2 = json.loads(self.capture.read_text())
        prov2 = data2['models']['providers']['route']
        self.assertEqual(prov2['compat'], {'thinkingFormat': 'deepseek'})
        self.assertEqual(prov2['models'][0]['contextWindow'], 64000)
        self.assertEqual(prov2['models'][0]['maxTokens'], 8192)
        self.assertEqual(prov2['models'][0]['thinkingLevelMap'], {'low': 'low', 'high': 'high'})

    def test_claude_driver_api_key_file_and_env_target(self):
        key_file = self.root / 'headless-token.key'
        key_file.write_text('oauth-token-from-file\n')
        ok_out = json.dumps({'type': 'result', 'result': 'ok', 'usage': {}})
        # api_key_file without api_key_env is authoritative for CLAUDE_CODE_OAUTH_TOKEN (even over empty/ambient env) and forwards --effort.
        c_default = self.candidate('claude', api_key_file=str(key_file))
        for ambient in ({}, {'CLAUDE_CODE_OAUTH_TOKEN': ''}, {'CLAUDE_CODE_OAUTH_TOKEN': 'ambient-token'}):
            with patch.dict(os.environ, {**ambient, 'STUB_OUTPUT': ok_out}):
                res = drivers.run(c_default, str(self.prompt), trusted=True)
            self.assertEqual(res.returncode, 0)
            captured = json.loads(self.capture.read_text())
            self.assertEqual(captured['claude_oauth'], 'oauth-token-from-file')
            self.assertEqual(captured['argv'][captured['argv'].index('--effort') + 1], 'high')
        # Explicit api_key_env + api_key_file populates that env var when unset/empty, and prefers non-empty env when set.
        c_custom = self.candidate('claude', api_key_env='ANTHROPIC_API_KEY', api_key_file=str(key_file))
        with patch.dict(os.environ, {'ANTHROPIC_API_KEY': '', 'STUB_OUTPUT': ok_out}):
            res2 = drivers.run(c_custom, str(self.prompt), trusted=True)
        self.assertEqual(res2.returncode, 0)
        self.assertEqual(json.loads(self.capture.read_text())['anthropic_key'], 'oauth-token-from-file')
        with patch.dict(os.environ, {'ANTHROPIC_API_KEY': 'from-env', 'STUB_OUTPUT': ok_out}):
            res3 = drivers.run(c_custom, str(self.prompt), trusted=True)
        self.assertEqual(res3.returncode, 0)
        self.assertEqual(json.loads(self.capture.read_text())['anthropic_key'], 'from-env')
        # pi with both api_key_env and api_key_file populates api_key_env without leaking secret into models.json.
        c_pi = self.candidate('pi', base_url='http://hub.local:18180/x/v1', api='openai-completions',
                              api_key_env='ANTHROPIC_API_KEY', api_key_file=str(key_file))
        with patch.dict(os.environ, {'STUB_OUTPUT': ok_out}):
            res_pi = drivers.run(c_pi, str(self.prompt), trusted=True)
        self.assertEqual(res_pi.returncode, 0)
        cap_pi = json.loads(self.capture.read_text())
        self.assertEqual(cap_pi['anthropic_key'], 'oauth-token-from-file')
        self.assertEqual(cap_pi['models']['providers']['route']['apiKey'], 'ANTHROPIC_API_KEY')
        self.assertNotIn('oauth-token-from-file', json.dumps(cap_pi['models']))
        # Scrubbed env names fail fast even if api_key_file does not exist.
        for bad_env in ('GH_TOKEN', 'GIT_CONFIG_KEY_0'):
            c_scrub = self.candidate('claude', api_key_env=bad_env, api_key_file=str(self.root / 'missing.key'))
            with self.assertRaisesRegex(ValueError, 'forbidden api_key_env'):
                drivers.run(c_scrub, str(self.prompt), trusted=True)
        # Untrusted context still rejects api_key_file.
        with self.assertRaisesRegex(ValueError, 'api_key_file requires trusted'):
            drivers.run(c_default, str(self.prompt), trusted=False)

    def test_plain_json_with_type_is_a_reply(self):
        c = self.candidate('command', command=[str(self.stub)])
        with patch.dict(os.environ, {'STUB_OUTPUT': '{"type":"report","ok":true}'}):
            result = drivers.run(c, str(self.prompt))
        reply, *_ = drivers.parse_pi_json_stream(result.stdout)
        self.assertEqual(json.loads(reply), {'type': 'report', 'ok': True})

    def test_normalized_provider_errors(self):
        streams = {
            'claude': {'type': 'result', 'is_error': True, 'result': 'quota error'},
            'codex': {'type': 'turn.failed', 'error': {'message': 'quota error'}},
            'grok': {'type': 'result', 'is_error': True, 'result': 'quota error'},
        }
        for name, event in streams.items():
            with self.subTest(driver=name), patch.dict(os.environ, {'STUB_OUTPUT': json.dumps(event)}):
                result = drivers.run(self.candidate(name), str(self.prompt))
                reply, usage, provider, model, error = drivers.parse_pi_json_stream(result.stdout)
                self.assertIn('quota error', error)
                self.assertEqual(provider, 'example')
                self.assertEqual(model, 'model')

    def test_implementer_flags_and_plain_command(self):
        for name, flag in [('claude', '--dangerously-skip-permissions'), ('codex', '--full-auto'), ('grok', '--always-approve')]:
            drivers.run(self.candidate(name), str(self.prompt), mode='implement')
            self.assertIn(flag, json.loads(self.capture.read_text())['argv'])
        # grok api_key_file populates XAI_API_KEY when api_key_env is omitted.
        key_file = self.root / 'xai.key'
        key_file.write_text('xai-secret-key\n')
        ok_out = json.dumps({'type': 'result', 'is_error': False, 'result': 'ok', 'usage': {}})
        with patch.dict(os.environ, {'STUB_OUTPUT': ok_out}):
            res = drivers.run(self.candidate('grok', api_key_file=str(key_file)), str(self.prompt), mode='implement', trusted=True)
        self.assertEqual(res.returncode, 0)
        self.assertEqual(json.loads(self.capture.read_text())['xai_key'], 'xai-secret-key')

    def test_grok_function_tool_errors_init_only_and_thinking_map(self):
        stream = '\n'.join([
            json.dumps({'type': 'system', 'subtype': 'init'}),
            json.dumps({'type': 'tool_call', 'subtype': 'started', 'tool_call': {'function': {'name': 'search_replace', 'arguments': '{"path":"src/a.rs"}'}}}),
            json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'part1 '}, {'type': 'text', 'text': 'part2'}]}}),
            json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': '   \n'}]}}),
            json.dumps({'type': 'result', 'is_error': False, 'result': 'concat', 'usage': {'input_tokens': None, 'inputTokens': 9, 'outputTokens': 4}}),
        ])
        seen = []
        c = self.candidate('grok', thinking_level_map={'high': 'deep'})
        with patch.dict(os.environ, {'STUB_OUTPUT': stream}):
            drivers.run(c, str(self.prompt), mode='role', event_sink=seen.append)
        argv = json.loads(self.capture.read_text())['argv']
        self.assertEqual(argv[argv.index('--reasoning-effort') + 1], 'deep')
        tool_events = [json.loads(x) for x in seen if '"tool_execution_start"' in x]
        self.assertEqual(tool_events[0]['toolName'], 'edit')
        self.assertEqual(tool_events[0]['args'], {'path': 'src/a.rs'})
        reply, usage, _, _, err = drivers.parse_pi_json_stream(''.join(seen))
        self.assertEqual(reply, 'part1 part2')
        self.assertEqual((usage['input'], usage['output']), (9, 4))
        self.assertFalse(err)

        # thinking_level_map mapping to None suppresses --reasoning-effort.
        c_sup = self.candidate('grok', thinking_level_map={'high': None})
        with patch.dict(os.environ, {'STUB_OUTPUT': json.dumps({'type': 'result', 'is_error': False, 'result': 'ok', 'usage': {}})}):
            drivers.run(c_sup, str(self.prompt), mode='role')
        self.assertNotIn('--reasoning-effort', json.loads(self.capture.read_text())['argv'])

        # is_error with errors list surfaces errors without falling back to stale assistant text.
        err_stream = '\n'.join([
            json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'prior text'}]}}),
            json.dumps({'type': 'result', 'is_error': True, 'errors': ['schema retry limit'], 'usage': {}}),
        ])
        with patch.dict(os.environ, {'STUB_OUTPUT': err_stream}):
            res_err = drivers.run(self.candidate('grok'), str(self.prompt), mode='role')
        _, _, _, _, err_msg = drivers.parse_pi_json_stream(res_err.stdout)
        self.assertIn('schema retry limit', err_msg)

        # system:init followed by plain stdout noise on non-zero exit does not emit bogus agent_end.
        crash_stream = json.dumps({'type': 'system', 'subtype': 'init'}) + '\nstray stdout noise'
        with patch.dict(os.environ, {'STUB_OUTPUT': crash_stream, 'STUB_RC': '1'}):
            res_crash = drivers.run(self.candidate('grok'), str(self.prompt), mode='role')
        self.assertEqual(res_crash.returncode, 1)
        self.assertEqual(res_crash.stdout, '')
        result = drivers.run(self.candidate('command', command=[str(self.stub)]), str(self.prompt), mode='implement')
        self.assertIn('hello', result.stdout)

class RunDriverTest(unittest.TestCase):
    def test_four_tier_configuration_resolves_t3(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cfg = root / 'models.toml'
            cfg.write_text('[providers.p]\ndriver="command"\ncommand=["true"]\n'
                           '[[models]]\ntier="t0"\nprovider="p"\nmodel="m0"\n'
                           '[[models]]\ntier="t1"\nprovider="p"\nmodel="m1"\n'
                           '[[models]]\ntier="t2"\nprovider="p"\nmodel="m2"\n'
                           '[[models]]\ntier="t3"\nprovider="p"\nmodel="m3"\n')
            env = dict(os.environ, SHIPYARD_ORG_CONFIG_DIR=str(root), MODELS_TOML=str(cfg), REPO_DIR=str(root))
            env.pop('GITHUB_EVENT_NAME', None)
            env.pop('SHIPYARD_TRUSTED_REF', None)
            script = Path(__file__).resolve().parents[1] / 'agent/run-driver'
            snapshot = root / 'snapshot'
            result = subprocess.run([sys.executable, str(script), '--resolve', 't3', str(snapshot)],
                                    env=env, check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(snapshot.read_text())['candidates'][0]['model'], 'm3')
            self.assertIn("PI_MODEL=p/m3", result.stdout)

    def test_moved_concrete_agent_dispatches_configured_settings(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stub = root / 'wrapper'
            stub.write_text("#!/usr/bin/env python3\nimport json, os\nfrom pathlib import Path\nPath(os.environ['CAPTURE']).write_text(json.dumps(dict(os.environ)))\nprint(json.dumps({'type':'agent_end','messages':[{'role':'assistant','content':[{'type':'text','text':'done'}]}]}))\n")
            stub.chmod(0o755)
            cfg = root / 'models.toml'
            cfg.write_text('[providers.p]\ndriver="command"\ncommand=[' + json.dumps(str(stub)) + ']\n'
                           '[[models]]\ntier="t3"\nprovider="p"\nmodel="custom-model-v2"\n'
                           'alias="custom-alias"\nroute="custom"\nreasoning="high"\nbudget_min=7\n')
            env = dict(os.environ, SHIPYARD_ORG_CONFIG_DIR=str(root), MODELS_TOML=str(cfg), REPO_DIR=str(root), CAPTURE=str(root / 'capture'))
            env.pop('GITHUB_EVENT_NAME', None)
            env.pop('SHIPYARD_TRUSTED_REF', None)
            script = Path(__file__).resolve().parents[1] / 'agent/run-driver'
            snapshot, prompt, actions, final, usage = [root / x for x in ('snapshot', 'prompt', 'actions', 'final', 'usage')]
            prompt.write_text('brief')
            resolved = subprocess.run([sys.executable, str(script), '--resolve', 'custom-alias', str(snapshot)], env=env, check=True, capture_output=True, text=True)
            self.assertIn('PI_MODEL=custom/custom-model-v2', resolved.stdout)
            self.assertIn('PI_THINKING=high', resolved.stdout)
            self.assertIn('TOML_BUDGET_S=420', resolved.stdout)
            subprocess.run([sys.executable, str(script), *map(str, (snapshot, prompt, actions, final, usage))], env=env, check=True, capture_output=True)
            dispatched = json.loads((root / 'capture').read_text())
            self.assertEqual(dispatched['SHIPYARD_MODEL'], 'custom-model-v2')
            self.assertEqual(dispatched['SHIPYARD_REASONING'], 'high')
            self.assertEqual(json.loads(usage.read_text())['candidate'], 'custom/custom-model-v2')

    def test_implementer_writes_events_and_uses_frozen_configuration(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cfg = root / 'models.toml'
            stub = root / 'wrapper'
            stub.write_text('''#!/usr/bin/env python3
import json, os, sys
assert os.environ['SHIPYARD_MODE'] == 'implement'
assert os.environ['SHIPYARD_READ_ONLY'] == '0'
assert not os.environ.get('GH_TOKEN')
assert sys.stdin.read() == 'brief'
for e in [ {'type':'tool_execution_start','toolName':'read','args':{'path':'x'}}, {'type':'message_end','message':{'role':'assistant','provider':'p','model':'m','usage':{'input':5,'output':2,'totalTokens':7}}}, {'type':'agent_end','messages':[{'role':'assistant','content':[{'type':'text','text':'done'}]}]} ]:
 print(json.dumps(e), flush=True)
''')
            stub.chmod(0o755)
            cfg.write_text('[providers.p]\ndriver="command"\ncommand=[' + json.dumps(str(stub)) + ']\n[[models]]\ntier="t1"\nprovider="p"\nmodel="m"\n')
            env = dict(os.environ, SHIPYARD_ORG_CONFIG_DIR=str(root), MODELS_TOML=str(cfg), REPO_DIR=str(root), GH_TOKEN='secret', PI_TIER='t1')
            env.pop('GITHUB_EVENT_NAME', None)
            env.pop('SHIPYARD_TRUSTED_REF', None)
            script = Path(__file__).resolve().parents[1] / 'agent/run-driver'
            snapshot, prompt, actions, final, usage = [root / x for x in ('snapshot', 'prompt', 'actions', 'final', 'usage')]
            prompt.write_text('brief')
            subprocess.run([sys.executable, str(script), '--resolve', 't1', str(snapshot)], env=env, check=True, capture_output=True)
            cfg.write_text('invalid = [')
            result = subprocess.run([sys.executable, str(script), *map(str, (snapshot, prompt, actions, final, usage))], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('read `x`', actions.read_text())
            self.assertEqual(final.read_text(), 'done')
            self.assertEqual(json.loads(usage.read_text())['input'], 5)
            usage_rec = json.loads(usage.read_text())
            self.assertEqual(usage_rec['candidate'], 'p/m')
            self.assertFalse(usage_rec['fallback_used'])
            stub.write_text('''#!/usr/bin/env python3
import json
print(json.dumps({'type':'message_end','message':{'role':'assistant','stopReason':'error','errorMessage':'provider unavailable'}}))
''')
            result = subprocess.run([sys.executable, str(script), *map(str, (snapshot, prompt, actions, final, usage))], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('provider unavailable', (root / 'final.error').read_text())

    def test_candidate_chain_falls_back_and_reports_exhaustion(self):
        import subprocess
        stub_text = '''#!/usr/bin/env python3
import json, os, sys
model = os.environ['SHIPYARD_MODEL']
if model in os.environ.get('FAIL_MODELS', '').split(','):
 err_msg = os.environ.get('FAIL_MSG', 'provider unavailable for test')
 if os.environ.get('STDERR_ONLY'):
  print(err_msg, file=sys.stderr, flush=True)
  sys.exit(int(os.environ.get('FAIL_RC', '1')))
 print(json.dumps({'type':'message_end','message':{'role':'assistant','stopReason':'error','errorMessage':err_msg}}), flush=True)
 sys.exit(int(os.environ.get('FAIL_RC', '0')))
if not os.environ.get('END_ONLY'):
 print(json.dumps({'type':'message_end','message':{'role':'assistant','provider':'p','model':model,'usage':{'input':5,'output':2,'totalTokens':7}}}), flush=True)
print(json.dumps({'type':'agent_end','messages':[{'role':'assistant','content':[{'type':'text','text':'done ' + model}]}]}), flush=True)
'''

        def run(models, extra_env):
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                stub = root / 'wrapper'
                stub.write_text(stub_text)
                stub.chmod(0o755)
                cfg = root / 'models.toml'
                rows = ''.join(f'[[models]]\ntier="t1"\nprovider="p"\nmodel="{model}"\norder={order}\n'
                               for order, model in enumerate(models, 1))
                cfg.write_text('[providers.p]\ndriver="command"\ncommand=[' + json.dumps(str(stub)) + ']\n' + rows)
                env = dict(os.environ, SHIPYARD_ORG_CONFIG_DIR=str(root), MODELS_TOML=str(cfg), REPO_DIR=str(root), PI_TIER='t1', **extra_env)
                env.pop('GITHUB_EVENT_NAME', None)
                env.pop('SHIPYARD_TRUSTED_REF', None)
                script = Path(__file__).resolve().parents[1] / 'agent/run-driver'
                snapshot, prompt, actions, final, usage = [root / x for x in ('snapshot', 'prompt', 'actions', 'final', 'usage')]
                prompt.write_text('brief')
                subprocess.run([sys.executable, str(script), '--resolve', 't1', str(snapshot)], env=env, check=True, capture_output=True)
                cfg.write_text('invalid = [')
                result = subprocess.run([sys.executable, str(script), *map(str, (snapshot, prompt, actions, final, usage))],
                                        env=env, capture_output=True, text=True)
                error = Path(str(final) + '.error')
                return (result, json.loads(usage.read_text()) if usage.exists() else {},
                        final.read_text() if final.exists() else '',
                        error.read_text() if error.exists() else '')

        result, usage, final_text, error_text = run(['m1'], {'FAIL_MODELS': ''})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(final_text, 'done m1')
        self.assertEqual(usage['candidate'], 'p/m1')
        self.assertFalse(usage['fallback_used'])
        self.assertIn('run-driver: ran p/m1', result.stderr)
        self.assertEqual(error_text, '')

        # Non-quota provider/driver failure still falls back to next candidate.
        result, usage, final_text, error_text = run(['m1', 'm2'], {'FAIL_MODELS': 'm1'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(final_text, 'done m2')
        self.assertEqual(usage['candidate'], 'p/m2')
        self.assertTrue(usage['fallback_used'])
        self.assertIn('run-driver: ran p/m2', result.stderr)
        self.assertIn('falling back', result.stderr)
        self.assertEqual(error_text, '')

        result, usage, final_text, error_text = run(['m1', 'm2'], {'FAIL_MODELS': 'm1', 'END_ONLY': '1'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(final_text, 'done m2')
        self.assertEqual(error_text, '')
        self.assertFalse(usage['error'])
        self.assertTrue(usage['fallback_used'])

        result, usage, final_text, error_text = run(['m1', 'm2'], {'FAIL_MODELS': 'm1,m2'})
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertTrue(usage['error'])
        self.assertEqual(usage['candidate'], 'p/m2')
        self.assertIn('provider unavailable for test', error_text)

        result, usage, final_text, error_text = run(['m1', 'm2'], {'FAIL_MODELS': 'm1,m2', 'FAIL_RC': '1'})
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(usage['candidate'], 'p/m2')
        self.assertTrue(usage['fallback_used'])
        self.assertIn('provider unavailable for test', error_text)
        self.assertIn('falling back', result.stderr)

        # Usage-limit hit hands back immediately (no in-process fallback) so run-agent
        # saves WIP and the scheduler re-dispatches under the fallback provider's slot cap.
        result, usage, final_text, error_text = run(
            ['m1', 'm2'],
            {'FAIL_MODELS': 'm1', 'FAIL_MSG': 'usage limit reached for test'},
        )
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertTrue(usage['error'])
        self.assertFalse(usage['fallback_used'])
        self.assertEqual(usage['candidate'], 'p/m1')
        self.assertEqual(final_text, '')
        self.assertIn('usage limit reached for test', error_text)
        self.assertIn('handing back to save WIP', result.stderr)

        # Usage-limit error emitted only on stderr still populates final.error for run-agent,
        # picking the quota line even when trailing traceback lines follow it.
        result, usage, final_text, error_text = run(
            ['m1', 'm2'],
            {'FAIL_MODELS': 'm1', 'FAIL_MSG': 'HTTP 429: usage_limit_reached\ntraceback tail', 'STDERR_ONLY': '1'},
        )
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertTrue(usage['error'])
        self.assertFalse(usage['fallback_used'])
        self.assertEqual(usage['candidate'], 'p/m1')
        self.assertIn('usage_limit_reached', error_text)

        for quota in ('HTTP 429: throttled', 'status code: 429', '(429)', '429 too many requests'):
            with self.subTest(quota=quota):
                result, usage, final_text, error_text = run(
                    ['m1', 'm2'],
                    {'FAIL_MODELS': 'm1', 'FAIL_MSG': quota, 'STDERR_ONLY': '1'},
                )
                self.assertNotEqual(result.returncode, 0, result.stderr)
                self.assertEqual(usage['candidate'], 'p/m1')
                self.assertFalse(usage['fallback_used'])
                self.assertIn(quota, error_text)

        # Bare 429 in unrelated stderr (line number / issue number) is NOT treated as HTTP 429 quota.
        result, usage, final_text, error_text = run(
            ['m1', 'm2'],
            {'FAIL_MODELS': 'm1', 'FAIL_MSG': 'crash at parser.rs:429 (#429)', 'STDERR_ONLY': '1'},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(final_text, 'done m2')
        self.assertTrue(usage['fallback_used'])

        for diagnostic in ('at foo (x.js:429:10)', 'file.c:429:10: error'):
            with self.subTest(diagnostic=diagnostic):
                result, usage, final_text, error_text = run(
                    ['m1', 'm2'],
                    {'FAIL_MODELS': 'm1', 'FAIL_MSG': diagnostic, 'STDERR_ONLY': '1'},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(final_text, 'done m2')
                self.assertTrue(usage['fallback_used'])

    def test_termination_keeps_streamed_reply_and_cleans_temp_dir(self):
        import subprocess
        import time
        import signal
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cfg = root / 'models.toml'
            stub = root / 'pi'
            stub.write_text('''#!/usr/bin/env python3
import json, time
print(json.dumps({'type':'agent_end','messages':[{'role':'assistant','content':[{'type':'text','text':'finished'}]}]}), flush=True)
time.sleep(30)
''')
            stub.chmod(0o755)
            cfg.write_text('[providers.p]\nbase_url="https://example.test"\napi="openai-completions"\n[[models]]\ntier="t1"\nprovider="p"\nmodel="m"\n')
            env = dict(os.environ, SHIPYARD_ORG_CONFIG_DIR=str(root), MODELS_TOML=str(cfg), REPO_DIR=str(root), TMPDIR=str(root), PATH=str(root) + os.pathsep + os.environ['PATH'])
            env.pop('GITHUB_EVENT_NAME', None)
            env.pop('SHIPYARD_TRUSTED_REF', None)
            script = Path(__file__).resolve().parents[1] / 'agent/run-driver'
            snapshot, prompt, actions, final, usage = [root / x for x in ('snapshot', 'prompt', 'actions', 'final', 'usage')]
            prompt.write_text('brief')
            subprocess.run([sys.executable, str(script), '--resolve', 't1', str(snapshot)], env=env, check=True, capture_output=True)
            proc = subprocess.Popen([sys.executable, str(script), *map(str, (snapshot, prompt, actions, final, usage))], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, start_new_session=True)
            try:
                deadline = time.monotonic() + 5
                while (not final.exists() or not final.read_text()) and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertTrue(final.exists() and final.read_text() == 'finished')
                self.assertTrue(list(root.glob('shipyard-pi-*')))
                os.killpg(proc.pid, signal.SIGTERM)
                proc.communicate(timeout=5)
                self.assertEqual(proc.returncode, 143)
                self.assertEqual(list(root.glob('shipyard-pi-*')), [])
                self.assertTrue(usage.exists())
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.communicate()

    def test_run_rejects_disabled_provider_and_run_driver_honors_controls(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            prompt = root / 'prompt'
            prompt.write_text('hello')
            disabled = models.ModelCandidate('example', 'route', 'model', 'high', 60, 'pi', models.ProviderConfig('example', enabled=False))
            with self.assertRaisesRegex(ValueError, 'provider example is disabled'):
                drivers.run(disabled, str(prompt))
            cfg = root / 'models.toml'
            cfg.write_text('''[providers.p1]
enabled = false
[providers.p2]
enabled = true
[[models]]
tier = "t1"
order = 1
provider = "p1"
model = "m1"
[[models]]
tier = "t1"
order = 2
provider = "p2"
model = "m2"
''')
            env = dict(os.environ, SHIPYARD_ORG_CONFIG_DIR=str(root), MODELS_TOML=str(cfg), REPO_DIR=str(root))
            env.pop('GITHUB_EVENT_NAME', None)
            env.pop('SHIPYARD_TRUSTED_REF', None)
            script = Path(__file__).resolve().parents[1] / 'agent/run-driver'
            snapshot = root / 'snapshot.json'
            res = subprocess.run([sys.executable, str(script), '--resolve', 't1', str(snapshot)],
                                 env=env, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn('PI_MODEL=p2/m2', res.stdout)
            cfg.write_text('[flows]\nllm_enabled = false\n' + cfg.read_text())
            blocked = subprocess.run([sys.executable, str(script), '--resolve', 't1', str(snapshot)],
                                     env=env, capture_output=True, text=True)
            self.assertEqual(blocked.returncode, 1)
            self.assertIn('LLM execution disabled', blocked.stderr)

    def test_models_resolve_cli_and_run_review_pause_gate(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = base / 'repo'
            repo.mkdir()
            subprocess.run(['git', 'init', '-q', str(repo)], check=True)
            subprocess.run(['git', '-C', str(repo), 'config', 'user.email', 'test@example.com'], check=True)
            subprocess.run(['git', '-C', str(repo), 'config', 'user.name', 'Test'], check=True)
            (repo / 'README.md').write_text('base\n')
            subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
            subprocess.run(['git', '-C', str(repo), 'commit', '-qm', 'base'], check=True)

            hub = base / 'hub.toml'
            hub.write_text('''[flows]
llm_enabled = true
pr_review = false

[gateways.openrouter]
enabled = true

[models]
"shipyard/free-tier" = ["openrouter/meta/muse-ember-1.1:free"]

[models."shipyard/default"]
pr-review = ["shipyard/free-tier"]
''')
            cli = Path(__file__).resolve().parents[1] / 'models-resolve'
            cli_res = subprocess.run(
                [sys.executable, str(cli), '--models-toml', str(hub), '--role', 'pr-review', '--explain', '--json'],
                capture_output=True, text=True,
            )
            self.assertEqual(cli_res.returncode, 0, cli_res.stderr)
            payload = json.loads(cli_res.stdout)
            self.assertEqual(payload['candidates'][0]['model'], 'meta/muse-ember-1.1:free')
            self.assertTrue(payload['trace'])

            # run-review exits 0 with warning & summary when flows.pr_review = false
            summary = base / 'summary.md'
            review_script = Path(__file__).resolve().parents[1] / 'review/run-review'
            env = dict(
                os.environ,
                MODELS_TOML=str(hub),
                ORG_TOOLS=str(Path(__file__).resolve().parents[1]),
                REVIEW_TOOLS=str(Path(__file__).resolve().parents[1] / 'review'),
                RUNNER_TEMP=str(base),
                PR='1',
                REPO='org/repo',
                GITHUB_STEP_SUMMARY=str(summary),
                SHIPYARD_TRUSTED_REF='HEAD',
            )
            rev = subprocess.run(['bash', str(review_script)], cwd=str(repo), env=env, capture_output=True, text=True)
            self.assertEqual(rev.returncode, 0, rev.stdout + rev.stderr)
            self.assertIn('PR review paused', rev.stdout)
            self.assertIn('flows.pr_review is false', summary.read_text())


if __name__ == '__main__': unittest.main()
