import importlib.machinery
import importlib.util
import json
import shlex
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
        with mock.patch.dict(os.environ, {'REPO': 'example/app', 'ISSUE': '123', 'GH_TOKEN': 'token', 'SHIPYARD_ORG_CONFIG_DIR': tempfile.gettempdir()}):
            loader = importlib.machinery.SourceFileLoader('claimed_dispatch_test', str(HERE / 'run-status-claimed'))
            spec = importlib.util.spec_from_loader(loader.name, loader)
            claimed = importlib.util.module_from_spec(spec)
            loader.exec_module(claimed)
            issue = {'state': 'open', 'labels': [{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'agent:t2'}]}
            for app, pat, flag, expected in [('app', 'pat', '1', '0'), ('app', '', '1', '0'), ('', 'pat', '1', '0'), ('', '', '0', '1'), ('', '', None, '1'), ('', '', 'unexpected', '1')]:
                with self.subTest(app=app, pat=pat, flag=flag), tempfile.TemporaryDirectory() as td:
                    agent = Path(td) / 'agent'
                    agent.write_text('#!/bin/sh\n')
                    env = {'GH_TOKEN': app or pat or 'github-token', 'RUNNER_TEMP': td}
                    if flag is not None:
                        env['CHAINING_TOKEN_AVAILABLE'] = flag
                    with mock.patch.dict(os.environ, env, clear=True), \
                         mock.patch.object(claimed, 'AGENT_SCRIPT', agent), \
                         mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue, [[]], [[]], issue, issue]), \
                         mock.patch.object(claimed.discovery, 'is_discovery', return_value=False), \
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
        with mock.patch.dict(os.environ, {'REPO': 'example/app', 'ISSUE': '123', 'GH_TOKEN': 'token', 'SHIPYARD_ORG_CONFIG_DIR': tempfile.gettempdir()}):
            loader = importlib.machinery.SourceFileLoader('claimed_tier_test', str(HERE / 'run-status-claimed'))
            spec = importlib.util.spec_from_loader(loader.name, loader)
            claimed = importlib.util.module_from_spec(spec)
            loader.exec_module(claimed)
            return claimed

    def test_drain_and_withdrawn_pick_stop_launch(self):
        claimed = self.load()
        for selected, enabled in [(False, True), (True, False)]:
            names = ['status:claimed'] + (['status:pick'] if selected else [])
            issue = dict(state='open', labels=[dict(name=n) for n in names])
            with mock.patch.object(claimed, '_load_models_view', return_value=({}, {})), \
                 mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue]), \
                 mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                 mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                 mock.patch.object(claimed.shipyard_config, 'implement_enabled', return_value=enabled), \
                 mock.patch.object(claimed, 'delete_label') as delete, \
                 mock.patch.object(claimed.subprocess, 'run') as run:
                self.assertEqual(claimed.main(), 0)
                run.assert_not_called()
                delete.assert_called_once_with('status:claimed')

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
        self.assertEqual(claimed.issue_tier({'priority:p3'}, tiers), 't2')
        self.assertEqual(claimed.select_agent_arg(cfg, 't3', {}, {}), 't3')
        cfg['models'][-1].update(provider='custom-prov', model='brand-new-model', alias='bnm')
        self.assertEqual(claimed.concrete_tier(cfg, 'brand-new-model'), 't3')
        self.assertEqual(claimed.concrete_tier(cfg, 'bnm'), 't3')
        self.assertEqual(claimed.explicit_concrete_agent(cfg, {'agent:brand-new-model'}, tiers), 'brand-new-model')
        self.assertEqual(claimed.explicit_concrete_agent(cfg, {'agent:bnm'}, tiers), 'bnm')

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
            issue = {'state': 'open', 'labels': [{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'agent:t3'}]}
            with mock.patch.dict(os.environ, {'GH_TOKEN': 'token', 'RUNNER_TEMP': td}, clear=True), \
                 mock.patch.object(claimed, 'MODELS_TOML', cfg), \
                 mock.patch.object(claimed, 'AGENT_SCRIPT', agent), \
                 mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue, [[]], [[]], issue, issue]), \
                 mock.patch.object(claimed.discovery, 'is_discovery', return_value=False), \
                 mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                 mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                 mock.patch.object(claimed, 'maybe_route_rejection'), \
                 mock.patch.object(claimed.subprocess, 'run', return_value=mock.Mock(returncode=0)) as run:
                self.assertEqual(claimed.main(), 0)
                self.assertEqual(run.call_args.kwargs['env']['AGENT'], 't3')

    def test_t3_issue_executes_and_records_tier_and_model(self):
        claimed = self.load()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stub = root / 'provider'
            stub.write_text("#!/usr/bin/env python3\nimport json, os\nassert os.environ['SHIPYARD_MODE'] == 'implement'\nassert os.environ['SHIPYARD_MODEL'] == 'm3'\nprint(json.dumps({'type':'message_end','message':{'role':'assistant','provider':'p','model':'m3','usage':{'input':1,'output':1}}}))\nprint(json.dumps({'type':'agent_end','messages':[{'role':'assistant','content':[{'type':'text','text':'done'}]}]}))\n")
            stub.chmod(0o755)
            cfg = root / 'models.toml'
            cfg.write_text('[providers.p]\ndriver="command"\ncommand=[' + json.dumps(str(stub)) + ']\n' +
                           ''.join(f'[[models]]\ntier="t{i}"\nprovider="p"\nmodel="m{i}"\norder=1\n' for i in range(4)) +
                           '[[models]]\ntier="t3"\nprovider="p"\nmodel="backup"\norder=2\n')
            driver = HERE.parent / 'agent/run-driver'
            events = HERE.parent / 'agent/pi-events'
            agent = root / 'agent'
            agent.write_text('#!/bin/bash\nset -e\n' +
                f'python3 {shlex.quote(str(driver))} --resolve "$AGENT" "$RUNNER_TEMP/snapshot"\n' +
                'echo brief > "$RUNNER_TEMP/prompt"\n' +
                f'PI_TIER="$AGENT" python3 {shlex.quote(str(driver))} "$RUNNER_TEMP/snapshot" "$RUNNER_TEMP/prompt" "$RUNNER_TEMP/actions" "$RUNNER_TEMP/final" "$RUNNER_TEMP/usage"\n' +
                f'python3 {shlex.quote(str(events))} --commit-usage "$RUNNER_TEMP/usage" 0\n')
            issue = {'state': 'open', 'labels': [{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'agent:t3'}]}
            env = {'GH_TOKEN': 'token', 'RUNNER_TEMP': td, 'MODELS_TOML': str(cfg),
                   'REPO_DIR': td, 'SHIPYARD_ORG_CONFIG_DIR': td, 'TOKEN_USAGE_LOG': str(root / 'usage.jsonl'), 'PATH': os.environ['PATH']}
            with mock.patch.dict(os.environ, env, clear=True), \
                 mock.patch.object(claimed, 'MODELS_TOML', cfg), \
                 mock.patch.object(claimed, 'AGENT_SCRIPT', agent), \
                 mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue, [[]], [[]], issue, issue]), \
                 mock.patch.object(claimed.discovery, 'is_discovery', return_value=False), \
                 mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                 mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                 mock.patch.object(claimed, 'maybe_route_rejection'):
                self.assertEqual(claimed.main(), 0)
            rec = json.loads((root / 'usage.jsonl').read_text())
            self.assertEqual((rec['issue'], rec['tier'], rec['provider'], rec['model']), ('123', 't3', 'p', 'm3'))
            self.assertEqual(rec['candidate'], 'p/m3')
            self.assertFalse(rec['fallback_used'])
            self.assertFalse(rec['error'])
            self.assertEqual((root / 'final').read_text(), 'done')

    def test_failed_run_keeps_claimed_when_outcome_posted_and_releases_when_missing(self):
        claimed = self.load()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            agent = root / 'agent'
            agent.write_text('#!/bin/sh\n')
            issue = {'state': 'open', 'labels': [{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'agent:t1'}]}
            for posted, expect_delete in [(True, False), (False, True)]:
                with self.subTest(posted=posted), \
                     mock.patch.dict(os.environ, {'GH_TOKEN': 'token', 'RUNNER_TEMP': td}, clear=True), \
                     mock.patch.object(claimed, 'AGENT_SCRIPT', agent), \
                     mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue, [[]], [[]], issue, issue]), \
                     mock.patch.object(claimed.discovery, 'is_discovery', return_value=False), \
                     mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                     mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                     mock.patch.object(claimed, 'run_posted_outcome', return_value=posted), \
                     mock.patch.object(claimed, 'delete_label') as del_lbl, \
                     mock.patch.object(claimed.subprocess, 'run', return_value=mock.Mock(returncode=1)):
                    self.assertEqual(claimed.main(), 1)
                    if expect_delete:
                        del_lbl.assert_called_once_with('status:claimed')
                    else:
                        del_lbl.assert_not_called()


class DiscoveryLifecycleTests(unittest.TestCase):
    load = ClaimedTierTests.load

    def test_ignore_added_during_agent_prevents_discovery_transition(self):
        claimed = self.load()
        initial = {'state': 'open', 'labels': [{'name': 'status:pick'}, {'name': 'status:claimed'}]}
        ignored = {'state': 'open', 'labels': [{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'status:ignore'}]}
        with tempfile.TemporaryDirectory() as td:
            agent = Path(td) / 'agent'
            agent.write_text('#!/bin/sh\n')
            with mock.patch.dict(os.environ, {'GH_TOKEN': 'token', 'RUNNER_TEMP': td}, clear=True), \
                 mock.patch.object(claimed, 'AGENT_SCRIPT', agent), \
                 mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, initial, [[]], [[]], initial, ignored]), \
                 mock.patch.object(claimed, 'gh') as gh, mock.patch.object(claimed, 'delete_label') as delete, \
                 mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                 mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                 mock.patch.object(claimed.discovery, 'is_discovery', return_value=True), \
                 mock.patch.object(claimed.subprocess, 'run', return_value=mock.Mock(returncode=0)):
                self.assertEqual(claimed.main(), 0)
                gh.assert_not_called()
                delete.assert_not_called()

    def test_discovery_transitions_and_fail_closed(self):
        claimed = self.load()
        claimed.RUN_ID = '77'
        issue = {'number': 123, 'state': 'open', 'labels': [{'name': 'status:pick'}, {'name': 'status:claimed'}]}
        trusted = {'author_association': 'MEMBER', 'body': '<!-- agent-outcome: discovery run:77 -->'}
        untrusted = {'author_association': 'NONE', 'body': trusted['body']}
        cases = [
            (True, 0, [[trusted]], True),
            (True, 1, [[trusted]], False),
            (True, 0, [[untrusted]], False),
            (True, 0, [[{'author_association': 'MEMBER', 'body': '<!-- discovery-report -->\n' + trusted['body']}]], False),
            (True, 0, [[]], False),
            (True, 0, RuntimeError('offline'), False),
            (True, 0, claimed.subprocess.TimeoutExpired('gh', 90), False),
        ]
        with tempfile.TemporaryDirectory() as td:
            agent = Path(td) / 'agent'
            agent.write_text('#!/bin/sh\n')
            for lookup, rc, comments, complete in cases:
                with self.subTest(rc=rc, comments=comments), \
                     mock.patch.dict(os.environ, {'GH_TOKEN': 'token', 'RUNNER_TEMP': td}, clear=True), \
                     mock.patch.object(claimed, 'AGENT_SCRIPT', agent), \
                     mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue, [[]], [[]], issue, issue, comments]), \
                     mock.patch.object(claimed, 'gh') as gh, \
                     mock.patch.object(claimed, 'delete_label') as delete, \
                     mock.patch.object(claimed, 'has_write_access', return_value=False), \
                     mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                     mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                     mock.patch.object(claimed.discovery, 'is_discovery', return_value=lookup), \
                     mock.patch.object(claimed, 'maybe_route_rejection') as reject, \
                     mock.patch.object(claimed.subprocess, 'run', return_value=mock.Mock(returncode=rc)) as run:
                    self.assertEqual(claimed.main(), rc)
                    self.assertEqual(run.call_args.kwargs['env']['MODE'], 'discovery')
                    reject.assert_not_called()
                    self.assertEqual([x.args[0] for x in delete.call_args_list], ['status:pick', 'status:ready', 'status:auto', 'status:claimed'])
                    args = gh.call_args.args
                    self.assertEqual('state=closed' in args, complete)
                    self.assertEqual('labels[]=status:parked' in args, not complete)
                    if not complete:
                        self.assertIn('labels[]=needs:human', args)

            with mock.patch.dict(os.environ, {'GH_TOKEN': 'token', 'RUNNER_TEMP': td}, clear=True), \
                 mock.patch.object(claimed, 'AGENT_SCRIPT', agent), \
                 mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue, [[]], [[]], issue, issue, [[]]]), \
                 mock.patch.object(claimed, 'gh') as gh, \
                 mock.patch.object(claimed, 'delete_label') as delete, \
                 mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                 mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                 mock.patch.object(claimed.discovery, 'is_discovery', return_value=True), \
                 mock.patch.object(claimed.subprocess, 'run', side_effect=OSError('launch failed')):
                self.assertEqual(claimed.main(), 1)
                self.assertIn('labels[]=status:parked', gh.call_args.args)
                self.assertIn('labels[]=needs:human', gh.call_args.args)
                self.assertEqual(delete.call_count, 4)

            with mock.patch.dict(os.environ, {'GH_TOKEN': 'token', 'RUNNER_TEMP': td}, clear=True), \
                 mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue, [[]], [[]], issue, issue]), \
                 mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                 mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                 mock.patch.object(claimed.discovery, 'is_discovery', side_effect=claimed.discovery.DiscoveryLookupError('offline')), \
                 mock.patch.object(claimed, 'delete_label') as delete, \
                 mock.patch.object(claimed.subprocess, 'run') as run:
                self.assertEqual(claimed.main(), 1)
                delete.assert_called_once_with('status:claimed')
                run.assert_not_called()

    def test_unified_models_toml_routes_round1_to_implement_r1_roles(self):
        unified_toml = """
[flows]
llm_enabled = true
status_pick = true
t1 = true
t2 = true

[gateways.zai]
enabled = true
slots = 4
base_url = "http://hub.local:18180/zai/v1"
api_key_file = "~/.vivi/proxy-token"

[gateways.gemini]
enabled = true
slots = 15
base_url = "http://hub.local:18180/gemini/v1"
api_key_file = "~/.vivi/proxy-token"

[models."shipyard/default"]
t1 = ["gemini/gemini-4-hydrogen:medium"]
t2 = ["gemini/gemini-4-hydrogen:low"]
implement-r1 = ["zai/glm-5.4:low"]
implement-r1-heavy = ["zai/glm-5.4:medium"]
implement-r2 = ["gemini/gemini-4-hydrogen:low"]
implement-r3 = ["gemini/gemini-4-hydrogen:medium"]
"""
        with tempfile.TemporaryDirectory() as td, \
             mock.patch.dict(os.environ, {'REPO': 'example/app', 'ISSUE': '42', 'GH_TOKEN': 'token', 'SHIPYARD_ORG_CONFIG_DIR': td}):
            loader = importlib.machinery.SourceFileLoader('claimed_round1_test', str(HERE / 'run-status-claimed'))
            spec = importlib.util.spec_from_loader(loader.name, loader)
            claimed = importlib.util.module_from_spec(spec)
            loader.exec_module(claimed)

            models_path = Path(td) / 'models.toml'
            models_path.write_text(unified_toml)
            agent = Path(td) / 'run-agent'
            agent.write_text('#!/bin/sh\nexit 0\n')

            for labels, want_agent in (
                ([{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'agent:t2'}], 'implement-r1'),
                ([{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'priority:p0'}], 'implement-r1'),
                ([{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'agent:t1'}], 'implement-r1-heavy'),
            ):
                issue = {'number': 42, 'state': 'open', 'labels': labels, 'assignees': []}
                with mock.patch.dict(os.environ, {'GH_TOKEN': 'token', 'RUNNER_TEMP': td}, clear=True), \
                     mock.patch.object(claimed, 'MODELS_TOML', models_path), \
                     mock.patch.object(claimed, 'AGENT_SCRIPT', agent), \
                     mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue, [[]], [[]], issue, issue]), \
                     mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                     mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                     mock.patch.object(claimed.discovery, 'is_discovery', return_value=False), \
                     mock.patch.object(claimed, 'maybe_route_rejection', return_value=False), \
                     mock.patch.object(claimed.subprocess, 'run', return_value=mock.Mock(returncode=0)) as run:
                    self.assertEqual(claimed.main(), 0)
                    self.assertEqual(run.call_args.kwargs['env']['AGENT'], want_agent)

            # Legacy tier-only [[roles]] rows (no provider/model) must not raise KeyError.
            legacy_tier_role = '[[roles]]\nname = "review"\ntier = "t2"\n[[models]]\ntier = "t2"\nprovider = "p"\nmodel = "m"\n'
            models_path.write_text(legacy_tier_role)
            with mock.patch.object(claimed, 'MODELS_TOML', models_path), \
                 mock.patch.object(claimed, 'gh_json', return_value={'workflow_runs': []}):
                self.assertEqual(claimed.active_runs_in_repo(), (set(), {}, {}))

            # Tier-free models.toml (no t0..t3 anywhere): status_pick alone gates Round 1, and only explicit tier hints select heavy.
            tier_free_toml = """
[flows]
llm_enabled = true
status_pick = true

[gateways.zai]
enabled = true
slots = 4
base_url = "http://hub.local:18180/zai/v1"
api_key_file = "~/.vivi/proxy-token"

[models."shipyard/default"]
"round:1" = ["zai/glm-5.4:low"]
"round:1:heavy" = ["zai/glm-5.4:medium"]
"""
            models_path.write_text(tier_free_toml)
            for labels, want_agent in (
                ([{'name': 'status:pick'}, {'name': 'status:claimed'}], 'round:1'),
                ([{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'priority:p1'}], 'round:1'),
                ([{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'agent:t0'}], 'round:1:heavy'),
                ([{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'agent:t1'}], 'round:1:heavy'),
            ):
                issue = {'number': 43, 'state': 'open', 'labels': labels, 'assignees': []}
                with mock.patch.dict(os.environ, {'GH_TOKEN': 'token', 'RUNNER_TEMP': td}, clear=True), \
                     mock.patch.object(claimed, 'MODELS_TOML', models_path), \
                     mock.patch.object(claimed, 'AGENT_SCRIPT', agent), \
                     mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue, [[]], [[]], issue, issue]), \
                     mock.patch.object(claimed, 'has_open_pr', return_value=False), \
                     mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
                     mock.patch.object(claimed.discovery, 'is_discovery', return_value=False), \
                     mock.patch.object(claimed, 'maybe_route_rejection', return_value=False), \
                     mock.patch.object(claimed.subprocess, 'run', return_value=mock.Mock(returncode=0)) as run:
                    self.assertEqual(claimed.main(), 0)
                    self.assertEqual(run.call_args.kwargs['env']['AGENT'], want_agent)

    def test_circuit_breaker_stops_launch_and_rejection_requeue(self):
        claimed = self.load()
        claimed.RUN_ID = '99'
        issue = {'state': 'open', 'labels': [{'name': 'status:pick'}, {'name': 'status:claimed'}, {'name': 'agent:t2'}]}
        many_outcomes = [
            {'author_association': 'OWNER', 'body': f'<!-- agent-outcome: proof-failed run:{i} -->'}
            for i in range(12)
        ]
        writes = []
        deleted = []
        with mock.patch.object(claimed, '_load_models_view', return_value=({}, {})), \
             mock.patch.object(claimed, 'gh_json', side_effect=[{'private': True}, issue, [many_outcomes], [[]]]), \
             mock.patch.object(claimed, 'gh', side_effect=lambda *a, **k: (writes.append(a), '')[1]), \
             mock.patch.object(claimed, 'delete_label', side_effect=lambda lb: deleted.append(lb)), \
             mock.patch.object(claimed, 'has_open_pr', return_value=False), \
             mock.patch.object(claimed, 'active_runs_in_repo', return_value=(set(), {}, {})), \
             mock.patch.object(claimed.subprocess, 'run') as run:
            self.assertEqual(claimed.main(), 0)
            run.assert_not_called()
        self.assertTrue(any('labels[]=status:parked' in a and 'labels[]=needs:human' in a for a in writes))
        self.assertTrue(any(any('<!-- circuit-breaker' in x for x in a) for a in writes))
        self.assertIn('status:pick', deleted)
        self.assertIn('status:claimed', deleted)

        # maybe_route_rejection trips breaker on 4th bounce instead of routing to status:reject
        bounces = [
            {'author_association': 'OWNER', 'body': '<!-- bounced-to-triage -->\nfailed'}
            for _ in range(3)
        ]
        writes.clear()
        deleted.clear()
        with mock.patch.object(claimed, 'has_open_pr', return_value=False), \
             mock.patch.object(claimed, 'run_ended_no_change_open', return_value=True), \
             mock.patch.object(claimed, 'status_reject_workflow_active', return_value=True), \
             mock.patch.object(claimed, 'gh_json', side_effect=[issue, [bounces], [[]]]), \
             mock.patch.object(claimed, 'gh', side_effect=lambda *a, **k: (writes.append(a), '')[1]), \
             mock.patch.object(claimed, 'delete_label', side_effect=lambda lb: deleted.append(lb)):
            self.assertTrue(claimed.maybe_route_rejection({'status_reject': True}))
        self.assertFalse(any('labels[]=status:reject' in a for a in writes))
        self.assertTrue(any('labels[]=status:parked' in a and 'labels[]=needs:human' in a for a in writes))
        self.assertTrue(any(any('<!-- circuit-breaker' in x for x in a) for a in writes))


if __name__ == '__main__':
    unittest.main()
