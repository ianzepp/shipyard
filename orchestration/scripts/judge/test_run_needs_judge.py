"""Regression tests for Judge trigger and orchestration label handling."""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock


class JudgeSkipTests(unittest.TestCase):
    def test_configured_trigger_runs_but_orchestration_labels_still_skip(self):
        with tempfile.TemporaryDirectory() as td:
            config = Path(td) / 'config.toml'
            config.write_text('[repo]\nskip_labels = ["needs:cto", "needs:judge"]\n')
            with mock.patch.dict(os.environ, {'REPO': 'owner/repo', 'ISSUE': '42',
                                             'SHIPYARD_CONFIG': str(config), 'SHIPYARD_ORG_CONFIG_DIR': td}):
                loader = importlib.machinery.SourceFileLoader('run_needs_judge', str(Path(__file__).parent / 'run-needs-judge'))
                spec = importlib.util.spec_from_loader(loader.name, loader)
                judge = importlib.util.module_from_spec(spec)
                loader.exec_module(judge)
                for other in (None, 'needs:ceo', 'cto-report'):
                    labels = ['needs:judge'] + ([other] if other else [])
                    issue = {'state': 'open', 'labels': [{'name': label} for label in labels]}
                    # Reaching the comments fetch proves the skip guard was passed.
                    with self.subTest(other=other), \
                         mock.patch.object(judge, 'MODELS_TOML', Path('/nonexistent')), \
                         mock.patch.object(judge, 'gh_json', side_effect=[{'private': True}, issue, RuntimeError('comments reached')]), \
                         mock.patch.object(judge, 'clear_label') as clear:
                        if other:
                            self.assertEqual(judge.main(), 0)
                            clear.assert_called_once_with()
                        else:
                            with self.assertRaisesRegex(RuntimeError, 'comments reached'):
                                judge.main()
                            clear.assert_not_called()


if __name__ == '__main__':
    unittest.main()
