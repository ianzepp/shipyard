import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config


class ConfigTest(unittest.TestCase):
    def setUp(self):
        config.clear_cache()

    def tearDown(self):
        config.clear_cache()

    def test_defaults_without_repo_config(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(config.trusted_bots(td), {"github-actions[bot]"})
                self.assertEqual(config.gate_labels(td), ("", ""))
                self.assertIn("epic", config.skip_labels(td))
                self.assertEqual(config.prompt_addendum("triage", td), "")

    def test_repo_config_and_prompt_file(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".shipyard" / "prompts").mkdir(parents=True)
            (root / ".shipyard" / "prompts" / "review.md").write_text("Custom review rules.\n")
            (root / ".shipyard" / "config.toml").write_text(
                '[repo]\n'
                'trusted_bots = ["acme-bot[bot]"]\n'
                'skip_labels = ["custom:hold"]\n'
                'gate_label = "rfc"\n'
                'strip_label_prefixes = ["legacy-"]\n'
                '\n'
                '[prompts]\n'
                'triage = "Inline triage rule."\n'
            )
            with mock.patch.dict(os.environ, {"SHIPYARD_TRUSTED_BOTS": "extra-bot[bot]"}, clear=True):
                self.assertEqual(
                    config.trusted_bots(root),
                    {"github-actions[bot]", "acme-bot[bot]", "extra-bot[bot]"},
                )
                self.assertEqual(config.gate_labels(root), ("rfc", "rfc:ruled"))
                skips = config.skip_labels(root)
                self.assertIn("rfc", skips)
                self.assertIn("custom:hold", skips)
                self.assertIn("legacy-", config.strip_label_prefixes(root))
                self.assertEqual(config.prompt_addendum("triage", root), "Inline triage rule.")
                self.assertEqual(config.prompt_addendum("review", root), "Custom review rules.")

    def test_explicit_gate_ruled_label(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {}, clear=True):
            root = Path(td) / ".shipyard"
            root.mkdir()
            (root / "config.toml").write_text('[repo]\ngate_label = "rfc"\ngate_ruled_label = "approved"\n')
            self.assertEqual(config.gate_labels(td), ("rfc", "approved"))
            self.assertIn("rfc", config.skip_labels(td))

    def test_branch_prefix_defaults_env_config_and_legacy_deduplication(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(config.branch_prefix(td), "shipyard")
            self.assertEqual(config.managed_branch_prefixes(td), ("shipyard", "agent"))
            os.environ["SHIPYARD_BRANCH_PREFIX"] = "custom/team"
            self.assertEqual(config.managed_branch_prefixes(td), ("custom/team", "agent"))
            root = Path(td) / ".shipyard"
            root.mkdir()
            (root / "config.toml").write_text('[repo]\nbranch_prefix = "agent"\n')
            config.clear_cache()
            self.assertEqual(config.branch_prefix(td), "agent")
            self.assertEqual(config.managed_branch_prefixes(td), ("agent",))

    def test_resolve_models_toml_from_lane_dir(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "cache").mkdir()
            models = root / "cache" / "models.toml"
            models.write_text("[flows]\n")
            lane = root / "trees" / "org-repo-01"
            lane.mkdir(parents=True)
            with mock.patch.dict(os.environ, {"LANE_DIR": str(lane)}, clear=True):
                self.assertEqual(config.resolve_models_toml(), models)
                self.assertEqual(config.resolve_usage_log(), root / "cache" / "token-usage.jsonl")


if __name__ == "__main__":
    unittest.main()
