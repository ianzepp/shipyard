"""Regression coverage for the operator-only ignore label."""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / 'scripts'


def load(path):
    loader = importlib.machinery.SourceFileLoader('ignore_' + path.replace('/', '_').replace('-', '_'), str(SCRIPTS / path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class IgnoreTests(unittest.TestCase):
    def test_definition_and_config(self):
        from config import DEFAULT_SKIP_LABELS, skip_labels, passes_config, gate_labels
        self.assertIn('status:ignore', DEFAULT_SKIP_LABELS)
        self.assertIn('status:ignore', skip_labels(cfg={}))
        labels = tomllib.loads((ROOT / 'labels.toml').read_text())['labels']
        self.assertTrue(any(x['name'] == 'status:ignore' for x in labels))
        for key in ('gate_label', 'gate_ruled_label'):
            with self.assertRaises(ValueError):
                gate_labels(cfg={'repo': {key: 'status:ignore'}})
        for cfg in ({'passes': {'status:ignore': {}}},
                    {'passes': {'x': {'child_labels': ['status:ignore']}}},
                    {'passes': {'x': {'on_complete_labels': ['status:ignore']}}}):
            with self.assertRaises(ValueError):
                passes_config(cfg=cfg)

    def test_event_runners_never_mutate_ignored_issue(self):
        with mock.patch.dict(os.environ, {'REPO': 'org/repo', 'ISSUE': '123', 'SHIPYARD_ORG_CONFIG_DIR': tempfile.gettempdir()}):
            for path in ('triage/run-status-triage', 'plan/run-status-plan', 'cto/run-needs-cto',
                         'judge/run-needs-judge', 'compact/run-needs-compact', 'claimed/run-status-claimed',
                         'ready/run-status-ready', 'reject/run-status-reject'):
                with self.subTest(path=path):
                    mod = load(path)
                    issue = {'state': 'open', 'labels': [{'name': 'status:ignore'}, {'name': getattr(mod, 'LABEL', 'status:ready')}], 'author_association': 'NONE'}
                    def read(*args, **kwargs):
                        endpoint = args[-1]
                        if endpoint == 'repos/org/repo':
                            return {'private': False}
                        if endpoint == 'repos/org/repo/issues/123':
                            return issue
                        self.fail(f'unexpected API call {args}')
                    with mock.patch.object(mod, 'gh_json', side_effect=read), \
                         mock.patch.object(mod, 'has_write_access', return_value=True), \
                         mock.patch.object(mod, 'gh') as write:
                        self.assertEqual(mod.main(), 0)
                        write.assert_not_called()

    def test_triage_does_not_wire_ignored_blocker(self):
        with mock.patch.dict(os.environ, {'REPO': 'org/repo', 'ISSUE': '123', 'SHIPYARD_ORG_CONFIG_DIR': tempfile.gettempdir()}):
            mod = load('triage/run-status-triage')
            ignored = {'id': 1, 'number': 9, 'state': 'open', 'labels': [{'name': 'status:ignore'}]}
            with mock.patch.object(mod, 'gh_json', side_effect=[[], ignored]), mock.patch.object(mod, 'gh') as write:
                mod.wire_blocked_by([9])
                write.assert_not_called()

    def test_failure_comments_skip_when_ignore_appears(self):
        with mock.patch.dict(os.environ, {'REPO': 'org/repo', 'ISSUE': '123', 'SHIPYARD_ORG_CONFIG_DIR': tempfile.gettempdir()}):
            for path in ('triage/run-status-triage', 'plan/run-status-plan', 'reject/run-status-reject'):
                with self.subTest(path=path):
                    mod = load(path)
                    with mock.patch.object(mod, 'gh_json', return_value={'labels': [{'name': 'status:ignore'}]}), \
                         mock.patch.object(mod, 'gh') as write:
                        self.assertEqual(mod.post_infra_failure('failure'), 0)
                        write.assert_not_called()

    def test_auditor_cso_and_mentat_skip_without_writes(self):
        with mock.patch.dict(os.environ, {'REPO': 'org/repo', 'ISSUE': '123', 'SHIPYARD_ORG_CONFIG_DIR': tempfile.gettempdir()}):
            issue = {'state': 'open', 'labels': [{'name': 'status:ignore'}, {'name': 'needs:auditor'},
                                                 {'name': 'needs:cso'}, {'name': 'needs:mentat'}]}
            auditor = load('auditor/run-needs-auditor')
            with mock.patch.object(auditor, 'api', side_effect=[{'private': True}, issue]), \
                 mock.patch.object(auditor, 'gh') as write:
                self.assertEqual(auditor.main(), 0)
                write.assert_not_called()
            cso = load('cso/run-needs-cso')
            with mock.patch.object(cso, 'api', side_effect=[{'private': True}, issue]), \
                 mock.patch.object(cso, 'main_config', return_value={}), mock.patch.object(cso, 'gh') as write:
                self.assertEqual(cso.main(), 0)
                write.assert_not_called()
            mentat = load('mentat/run-needs-mentat')
            with mock.patch.object(mentat, 'gh_json', return_value=issue), \
                 mock.patch.object(mentat, 'flow_enabled', return_value=True), \
                 mock.patch.object(mentat, 'has_write_access', return_value=True), \
                 mock.patch.object(mentat, 'repo_is_public', return_value=False), \
                 mock.patch.object(mentat, 'gh') as write:
                self.assertEqual(mentat.main(), 0)
                write.assert_not_called()
            close_check = load('close_check/run-needs-close-check')
            cc_issue = {'state': 'open', 'labels': [{'name': 'status:ignore'}, {'name': 'needs:close-check'}]}
            with mock.patch.object(close_check, 'api', side_effect=[{'private': True}, cc_issue]), \
                 mock.patch.object(close_check, 'gh') as write:
                self.assertEqual(close_check.main(), 0)
                write.assert_not_called()

    def test_pick_ignore_even_if_gate_configured_as_ignore(self):
        with mock.patch.dict(os.environ, {'REPO': 'org/repo'}):
            mod = load('pick/run-status-pick')
        names = {'status:pick', 'status:ignore', 'status:ignore:ruled'}
        issue = {'state': 'open', 'number': 1, 'labels': [{'name': n} for n in names]}
        self.assertFalse(mod.eligible(issue, names, public=False, issues_with_pr=set(), skips=names,
                                      gate='status:ignore', ruled='status:ignore:ruled'))


if __name__ == '__main__':
    unittest.main()
