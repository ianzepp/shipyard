import base64
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

loader = importlib.machinery.SourceFileLoader('resolve_pass_command', str(Path(__file__).with_name('resolve-pass')))
spec = importlib.util.spec_from_loader(loader.name, loader)
command = importlib.util.module_from_spec(spec)
loader.exec_module(command)


def contents(text):
    return {'content': base64.b64encode(text.encode()).decode()}


class ResolvePassTest(unittest.TestCase):
    def test_remote_repo_org_merge_and_trusted_refs(self):
        calls = []
        def api(path):
            calls.append(path)
            if '/acme/project/' in path:
                return contents('[passes.review]\nmax_rounds=3\n')
            return contents('[passes.review]\nrole="cto"\nmax_rounds=8\n')
        with mock.patch.dict(os.environ, {'REPO': 'acme/project'}, clear=True), \
             mock.patch.object(command, 'api', side_effect=api), \
             mock.patch.object(sys, 'argv', ['resolve-pass', 'review']), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            command.main()
        self.assertEqual(json.loads(output.getvalue())['role'], 'cto')
        self.assertEqual(json.loads(output.getvalue())['max_rounds'], 3)
        self.assertEqual(calls, ['repos/acme/project/contents/.github/shipyard/config.toml?ref=main',
                                 'repos/acme/.github/contents/.github/shipyard/config.toml?ref=main'])

    def test_explicit_override_optout_and_missing(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'config.toml'
            path.write_text('[repo]\ninherit_org=false\n[passes.review]\nrole="cto"\n')
            with mock.patch.dict(os.environ, {'REPO': 'acme/project', 'SHIPYARD_CONFIG': str(path)}, clear=True), \
                 mock.patch.object(command, 'api', side_effect=AssertionError('unexpected fetch')), \
                 mock.patch.object(sys, 'argv', ['resolve-pass', 'review']), \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                command.main()
                self.assertEqual(json.loads(output.getvalue())['role'], 'cto')
        def missing(path):
            raise RuntimeError('HTTP 404')
        with mock.patch.dict(os.environ, {'REPO': 'acme/project'}, clear=True), \
             mock.patch.object(command, 'api', side_effect=missing), \
             mock.patch.object(sys, 'argv', ['resolve-pass', 'review']), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            command.main()
            self.assertIsNone(json.loads(output.getvalue()))

    def test_remote_org_prompt_and_bundle_end_to_end(self):
        calls = []
        sha_prompt, sha_skill = 'a' * 40, 'b' * 40
        def api(path):
            calls.append(path)
            if '/contents/' in path:
                if '/acme/project/' in path:
                    return contents('[passes.review]\nmax_rounds=3\n')
                return contents('[passes.review]\nprompt="org:prompt.md"\nskills=["org:pack"]\n')
            if '/git/trees/' in path:
                return {'tree': [{'path': 'prompt.md', 'type': 'blob', 'mode': '100644', 'size': 6, 'sha': sha_prompt},
                                 {'path': 'pack', 'type': 'tree', 'mode': '040000'},
                                 {'path': 'pack/SKILL.md', 'type': 'blob', 'mode': '100644', 'size': 5, 'sha': sha_skill}]}
            return {'encoding': 'base64', 'content': base64.b64encode(b'prompt' if path.endswith(sha_prompt) else b'skill').decode()}
        def run(args, **kwargs):
            return json.dumps(api(args[1]))
        with mock.patch.dict(os.environ, {'REPO': 'acme/project'}, clear=True), \
             mock.patch.object(command.gh_tokens, 'run_gh', side_effect=run), \
             mock.patch.object(sys, 'argv', ['resolve-pass', 'review']), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            command.main()
        result = json.loads(output.getvalue())
        self.assertEqual(result['prompt'], 'prompt')
        self.assertEqual(base64.b64decode(result['skills'][0]['files']['SKILL.md']), b'skill')
        self.assertEqual(result['max_rounds'], 3)
        self.assertEqual(sum('/git/trees/main?' in path for path in calls), 2)
        self.assertTrue(all('/main?' in path or 'ref=main' in path or '/git/blobs/' in path for path in calls))

    def test_non_404_is_not_silenced_or_leaked(self):
        with mock.patch.dict(os.environ, {'REPO': 'acme/project'}, clear=True), \
             mock.patch.object(command, 'api', side_effect=RuntimeError('HTTP 403 secret')), \
             mock.patch.object(sys, 'argv', ['resolve-pass', 'review']):
            with self.assertRaisesRegex(RuntimeError, '^Unable to fetch repository configuration$'):
                command.main()


if __name__ == '__main__':
    unittest.main()
