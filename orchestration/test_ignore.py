"""Operator-ignore contract across issue entry points."""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent


def load(path):
    loader = importlib.machinery.SourceFileLoader('ignore_' + path.replace('/', '_').replace('-', '_'), str(ROOT / path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class IgnoreTests(unittest.TestCase):
    def test_catalog_and_default_and_operator_only_configuration(self):
        import config
        self.assertIn('status:ignore', config.DEFAULT_SKIP_LABELS)
        self.assertIn('status:ignore', config.skip_labels(cfg={}))
        catalog = tomllib.loads((ROOT / 'labels.toml').read_text())['labels']
        label = next(x for x in catalog if x['name'] == 'status:ignore')
        self.assertIn('Operator-only', label['description'])
        for cfg in ({'passes': {'status:ignore': {}}},
                    {'passes': {'foo': {'child_labels': ['status:ignore']}}},
                    {'passes': {'foo': {'on_complete_labels': ['status:ignore']}}}):
            with self.assertRaises(ValueError):
                config.passes_config(cfg=cfg)
        with self.assertRaises(ValueError):
            config.gate_labels(cfg={'repo': {'gate_label': 'status:ignore'}})

    def test_event_runners_do_not_mutate_ignored_issues(self):
        paths = ['triage/run-status-triage', 'plan/run-status-plan', 'ready/run-status-ready',
                 'claimed/run-status-claimed', 'reject/run-status-reject', 'cto/run-needs-cto',
                 'judge/run-needs-judge', 'compact/run-needs-compact']
        with mock.patch.dict(os.environ, {'REPO': 'o/r', 'ISSUE': '1', 'ACTOR': 'writer',
                                         'SHIPYARD_ORG_CONFIG_DIR': tempfile.gettempdir()}):
            for path in paths:
                with self.subTest(path=path):
                    mod = load('scripts/' + path)
                    issue = {'state': 'open', 'labels': [{'name': mod.LABEL if hasattr(mod, 'LABEL') else 'status:ready'},
                                                         {'name': 'status:ignore'}]}
                    def get(*args, **kwargs):
                        return issue if args[-1].endswith('/issues/1') else {'private': True}
                    with mock.patch.object(mod, 'gh_json', side_effect=get), \
                         mock.patch.object(mod, 'gh') as write, \
                         mock.patch.object(mod, 'MODELS_TOML', Path('/nonexistent-models'), create=True):
                        self.assertEqual(mod.main(), 0)
                        write.assert_not_called()

    def test_failure_and_late_apply_rechecks(self):
        with mock.patch.dict(os.environ, {'REPO': 'o/r', 'ISSUE': '1', 'SHIPYARD_ORG_CONFIG_DIR': tempfile.gettempdir()}):
            fresh = {'state': 'open', 'labels': [{'name': 'status:ignore'}]}
            for role in ('triage', 'plan', 'reject'):
                mod = load(f'scripts/{role}/run-status-{role}')
                with self.subTest(role=role), mock.patch.object(mod, 'gh_json', return_value=fresh), \
                     mock.patch.object(mod, 'gh') as write:
                    self.assertEqual(mod.post_infra_failure('failure'), 0)
                    write.assert_not_called()
            for role, method, args in (('triage', 'apply_verdict', ('ready', [], False)),
                                       ('plan', 'apply_labels', ()),
                                       ('cto', 'apply_labels', ('ready',)),
                                       ('judge', 'apply_labels', ('ready',))):
                path = f'scripts/{role}/run-status-{role}' if role in ('triage', 'plan') else f'scripts/{role}/run-needs-{role}'
                mod = load(path)
                with self.subTest(role=role), mock.patch.object(mod, 'gh_json', return_value=fresh), \
                     mock.patch.object(mod, 'gh') as write:
                    self.assertEqual(getattr(mod, method)(*args), 'ignored')
                    write.assert_not_called()

    def test_ready_rechecks_operator_halt_before_promotion(self):
        with mock.patch.dict(os.environ, {'REPO': 'o/r', 'ISSUE': '1', 'SHIPYARD_ORG_CONFIG_DIR': tempfile.gettempdir()}):
            mod = load('scripts/ready/run-status-ready')
            issue = {'state': 'open', 'labels': [{'name': 'status:ready'}, {'name': 'status:auto'}]}
            fresh = {'state': 'open', 'labels': issue['labels'] + [{'name': 'status:ignore'}]}
            with mock.patch.object(mod, 'gh_json', side_effect=[{'private': True}, issue, fresh]), \
                 mock.patch.object(mod, 'has_open_pr', return_value=False), mock.patch.object(mod, 'gh') as write, \
                 mock.patch.object(mod, 'delete_label') as delete:
                self.assertEqual(mod.main(), 0)
                write.assert_not_called()
                delete.assert_not_called()

    def test_pick_eligibility(self):
        mod = load('scripts/pick/run-status-pick')
        issue = {'number': 1, 'state': 'open', 'labels': [{'name': 'status:pick'}, {'name': 'status:ignore'}],
                 'issue_dependencies_summary': {'blocked_by': 0}}
        self.assertFalse(mod.eligible(issue, mod.labels(issue), public=False, issues_with_pr=set(),
                                      skips=mod.config.skip_labels(cfg={}), gate='', ruled=''))


if __name__ == '__main__':
    unittest.main()
