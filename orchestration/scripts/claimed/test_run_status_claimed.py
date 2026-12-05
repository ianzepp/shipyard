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


class ClaimedTierTests(unittest.TestCase):
    def load(self):
        with mock.patch.dict(os.environ, {'REPO': 'example/app', 'ISSUE': '123', 'GH_TOKEN': 'token'}):
            loader = importlib.machinery.SourceFileLoader('claimed_tier_test', str(HERE / 'run-status-claimed'))
            spec = importlib.util.spec_from_loader(loader.name, loader)
            claimed = importlib.util.module_from_spec(spec)
            loader.exec_module(claimed)
            return claimed

    def test_four_tier_config_selects_t3_primary_and_reads_concrete_tier_from_config(self):
        claimed = self.load()
        cfg = {'models': [
            {'tier': 't0', 'provider': 'p', 'model': 'm0', 'order': 1},
            {'tier': 't1', 'provider': 'p', 'model': 'm1', 'order': 1},
            {'tier': 't2', 'provider': 'p', 'model': 'm2', 'order': 1},
            {'tier': 't3', 'provider': 'p', 'model': 'm3', 'order': 1},
        ]}
        tiers = claimed.models.configured_tiers(cfg)
        self.assertEqual(tiers, ['t0', 't1', 't2', 't3'])
        self.assertEqual(claimed.issue_tier({'agent:t3'}, tiers), 't3')
        self.assertEqual(claimed.select_agent_arg(cfg, 't3', {}, {}), 't3')
        cfg['models'][-1].update(provider='codex', model='gpt-6.1-terra')
        self.assertEqual(claimed.concrete_tier(cfg, 'terra'), 't3')

    def test_t3_issue_dispatches_with_the_t3_lane(self):
        claimed = self.load()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cfg = root / 'models.toml'
            cfg.write_text('[providers.p]\ndriver="command"\ncommand=["true"]\n'
                           '[[models]]\ntier="t0"\nprovider="p"\nmodel="m0"\n'
                           '[[models]]\ntier="t1"\nprovider="p"\nmodel="m1"\n'
                           '[[models]]\ntier="t2"\nprovider="p"\nmodel="m2"\n'
                           '[[models]]\ntier="t3"\nprovider="p"\nmodel="m3"\n')
            agent = root / 'agent'
            agent.write_text('#!/bin/sh\n')
            issue = {'state': 'open', 'labels': [{'name': 'status:claimed'}, {'name': 'agent:t3'}]}
            with mock.patch.dict(os.environ, {'GH_TOKEN': 'token', 'RUNNER_TEMP': td}, clear=True), \
                 mock.patch.object(claimed, 'MODELS_TOML', cfg), \
                 mock.patch.object(claimed, 'AGENT_SCRIPT', agent), \
                 mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue]), \
                 mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                 mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                 mock.patch.object(claimed, 'maybe_route_rejection'), \
                 mock.patch.object(claimed.subprocess, 'run', return_value=mock.Mock(returncode=0)) as run:
                self.assertEqual(claimed.main(), 0)
                self.assertEqual(run.call_args.kwargs['env']['AGENT'], 't3')


if __name__ == '__main__':
    unittest.main()
