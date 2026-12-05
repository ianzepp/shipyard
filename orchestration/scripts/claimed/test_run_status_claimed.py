import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


class ClaimedDispatchTests(unittest.TestCase):
    def test_workflow_token_selection_and_child_dispatch(self):
        workflow = (ROOT / '.github/workflows/shipyard-status-claimed.yml').read_text()
        step = workflow.split('- name: Run Status Claimed', 1)[1].split('run: python3', 1)[0]
        self.assertIn("GH_TOKEN: ${{ steps.app-token.outputs.token || secrets.AGENT_TOKEN || github.token }}", step)
        self.assertIn("CHAINING_TOKEN_AVAILABLE: ${{ (steps.app-token.outputs.token != '' || secrets.AGENT_TOKEN != '') && '1' || '0' }}", step)
        with mock.patch.dict(os.environ, {'REPO': 'example/app', 'ISSUE': '123', 'GH_TOKEN': 'token'}):
            loader = importlib.machinery.SourceFileLoader('claimed_dispatch_test', str(HERE / 'run-status-claimed'))
            spec = importlib.util.spec_from_loader(loader.name, loader)
            claimed = importlib.util.module_from_spec(spec)
            loader.exec_module(claimed)
            issue = {'state': 'open', 'labels': [{'name': 'status:claimed'}, {'name': 'agent:t2'}]}
            for app, pat, flag, expected in [('app', 'pat', '1', '0'), ('app', '', '1', '0'), ('', 'pat', '1', '0'), ('', '', '0', '1'), ('', '', None, '1'), ('', '', 'unexpected', '1')]:
                with self.subTest(app=app, pat=pat, flag=flag), tempfile.TemporaryDirectory() as td:
                    agent = Path(td) / 'agent'
                    agent.write_text('#!/bin/sh\n')
                    env = {'GH_TOKEN': app or pat or 'github-token', 'RUNNER_TEMP': td}
                    if flag is not None:
                        env['CHAINING_TOKEN_AVAILABLE'] = flag
                    with mock.patch.dict(os.environ, env, clear=True), \
                         mock.patch.object(claimed, 'AGENT_SCRIPT', agent), \
                         mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue]), \
                         mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                         mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                         mock.patch.object(claimed, 'maybe_route_rejection'), \
                         mock.patch.object(claimed.subprocess, 'run', return_value=mock.Mock(returncode=0)) as run:
                        self.assertEqual(claimed.main(), 0)
                        child = run.call_args.kwargs['env']
                        self.assertEqual(child['DISPATCH_CI'], expected)
                        self.assertEqual(child['GH_TOKEN'], app or pat or 'github-token')


if __name__ == '__main__':
    unittest.main()
