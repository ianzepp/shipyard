import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent


class ClaimedDispatchTests(unittest.TestCase):
    def test_workflow_token_selection_and_child_dispatch(self):
        workflow = (HERE.parents[2] / '.github/workflows/shipyard-status-claimed.yml').read_text()
        self.assertIn("GH_TOKEN: ${{ steps.app-token.outputs.token || secrets.AGENT_TOKEN || github.token }}", workflow)
        self.assertIn("CHAINING_TOKEN_AVAILABLE: ${{ (steps.app-token.outputs.token != '' || secrets.AGENT_TOKEN != '') && '1' || '0' }}", workflow)
        with mock.patch.dict(os.environ, {'REPO': 'example/app', 'ISSUE': '1', 'GH_TOKEN': 'token'}):
            loader = importlib.machinery.SourceFileLoader('claimed_test_mod', str(HERE / 'run-status-claimed'))
            mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
            loader.exec_module(mod)
            with tempfile.TemporaryDirectory() as td:
                script = Path(td) / 'agent'
                script.write_text('#!/bin/bash\n')
                for source, flag, expected in [('app', '1', '0'), ('agent', '1', '0'), ('github', '0', '1'), ('unset', None, '1')]:
                    with self.subTest(source=source), mock.patch.dict(os.environ, {'RUNNER_TEMP': td}, clear=False), \
                         mock.patch.object(mod, 'AGENT_SCRIPT', script), \
                         mock.patch.object(mod, 'gh_json', side_effect=[{'private': True}, {'state': 'open', 'labels': [{'name': 'status:claimed'}]}]), \
                         mock.patch.object(mod, 'has_open_pr', return_value=False), \
                         mock.patch.object(mod, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                         mock.patch.object(mod, 'maybe_route_rejection'), \
                         mock.patch.object(mod.subprocess, 'run', return_value=mock.Mock(returncode=0)) as run:
                        os.environ.pop('CHAINING_TOKEN_AVAILABLE', None)
                        if flag is not None:
                            os.environ['CHAINING_TOKEN_AVAILABLE'] = flag
                        self.assertEqual(mod.main(), 0)
                        self.assertEqual(run.call_args.kwargs['env']['DISPATCH_CI'], expected)
