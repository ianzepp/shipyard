import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config

SCRIPTS = Path(__file__).resolve().parents[1]
RUNNERS = ["ready/run-status-ready", "claimed/run-status-claimed", "triage/run-status-triage",
           "plan/run-status-plan", "cto/run-needs-cto", "judge/run-needs-judge", "reject/run-status-reject"]


def load(path):
    loader = importlib.machinery.SourceFileLoader("gate_test_" + path.replace("/", "_"), str(SCRIPTS / path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class GateScriptsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / ".shipyard"
        root.mkdir()
        (root / "config.toml").write_text('[repo]\ngate_label = "rfc"\ngate_ruled_label = "approved"\n')
        self.env = mock.patch.dict(os.environ, {"REPO_DIR": self.tmp.name, "SHIPYARD_ORG_CONFIG_DIR": self.tmp.name, "REPO": "org/repo", "ISSUE": "1"}, clear=True)
        self.env.start()
        config.clear_cache()

    def tearDown(self):
        config.clear_cache()
        self.env.stop()
        self.tmp.cleanup()

    def test_never_worked_custom_gate_and_other_holds(self):
        for path in RUNNERS:
            with self.subTest(path=path):
                mod = load(path)
                self.assertTrue(mod.never_worked({"rfc"}))
                self.assertFalse(mod.never_worked({"rfc", "approved"}))
                self.assertTrue(mod.never_worked({"rfc", "approved", "epic"}))
                self.assertFalse(mod.never_worked({"language"}))

    def test_empty_gate_legacy_compatibility(self):
        (Path(self.tmp.name) / ".shipyard" / "config.toml").write_text('[repo]\n')
        config.clear_cache()
        for path in RUNNERS:
            with self.subTest(path=path):
                mod = load(path)
                self.assertTrue(mod.never_worked({"language"}))
                self.assertFalse(mod.never_worked({"language", "language:ruled"}))
                self.assertFalse(mod.never_worked(set()))

    def test_bundle_custom_gate(self):
        mod = load("agent/bundled-issues")
        item = {"number": 2, "state": "open", "repository_url": "https://api.github.com/repos/org/repo",
                "labels": [{"name": "status:bundled"}, {"name": "rfc"}]}
        self.assertFalse(mod.is_eligible(item, 1, "org/repo"))
        item["labels"].append({"name": "approved"})
        self.assertTrue(mod.is_eligible(item, 1, "org/repo"))

    def test_ruling_uses_custom_ruled_label(self):
        mod = load("agent/ruling")
        with mock.patch.object(sys, "argv", ["ruling", "org/repo", "1"]), mock.patch.object(mod, "gh", side_effect=['["approved"]', '']) as gh:
            mod.main()
            self.assertEqual(gh.call_count, 2)
        with mock.patch.object(sys, "argv", ["ruling", "org/repo", "1"]), mock.patch.object(mod, "gh", return_value='["language:ruled"]'):
            with self.assertRaises(SystemExit) as exc:
                mod.main()
            self.assertEqual(exc.exception.code, 1)

    def test_custom_gate_outcome_guards(self):
        labels = {"labels": [{"name": "rfc"}]}
        for path, method in [("plan/run-status-plan", "plan"), ("cto/run-needs-cto", "cto"),
                             ("judge/run-needs-judge", "judge")]:
            with self.subTest(path=path):
                mod = load(path)
                with mock.patch.object(mod, "gh_json", return_value=labels), mock.patch.object(mod, "add_labels"), mock.patch.object(mod, "remove_labels"), mock.patch.object(mod, "trigger_label"):
                    result = mod.apply_labels() if method == "plan" else mod.apply_labels("ready")
                self.assertIn("parked" if method == "plan" else "needs-human", result)
        mod = load("reject/run-status-reject")
        self.assertEqual(mod.resolve_disposition(labels, "ready"), "needs-human")
        self.assertEqual(mod.resolve_disposition(labels, "pick"), "needs-human")
        labels["labels"].append({"name": "approved"})
        self.assertEqual(mod.resolve_disposition(labels, "ready"), "ready")

    def test_ruled_gate_allows_ready_outcomes(self):
        labels = {"labels": [{"name": "rfc"}, {"name": "approved"}]}
        for path in ("plan/run-status-plan", "cto/run-needs-cto", "judge/run-needs-judge"):
            with self.subTest(path=path):
                mod = load(path)
                with mock.patch.object(mod, "gh_json", return_value=labels), mock.patch.object(mod, "add_labels"), mock.patch.object(mod, "remove_labels"), mock.patch.object(mod, "trigger_label"):
                    result = mod.apply_labels() if "plan/" in path else mod.apply_labels("ready")
                self.assertNotIn("parked", result)
                self.assertNotIn("needs-human", result)

    def test_entry_guards_do_not_treat_configured_gate_as_tracking_label(self):
        for path in ("triage/run-status-triage", "plan/run-status-plan"):
            with self.subTest(path=path):
                mod = load(path)
                issue = {"state": "open", "labels": [{"name": mod.LABEL}, {"name": "rfc"}]}
                with mock.patch.object(mod, "MODELS_TOML", Path(self.tmp.name) / "missing"), mock.patch.object(mod, "gh_json", side_effect=[{"private": True}, issue]), mock.patch.object(mod, "gh") as gh, mock.patch.object(mod, "clear_label") as clear, mock.patch.object(mod, "remove_labels") as remove:
                    self.assertEqual(mod.main(), 0)
                    clear.assert_not_called()
                    self.assertIn("rfc", str(gh.call_args))
                    remove.assert_called_once()
        for path in ("cto/run-needs-cto", "judge/run-needs-judge"):
            with self.subTest(path=path):
                mod = load(path)
                issue = {"state": "open", "labels": [{"name": mod.LABEL}, {"name": "rfc"}]}
                with mock.patch.object(mod, "MODELS_TOML", Path(self.tmp.name) / "missing"), mock.patch.object(mod, "gh_json", side_effect=[{"private": True}, issue, RuntimeError("passed gate")]), mock.patch.object(mod, "clear_label") as clear:
                    with self.assertRaisesRegex(RuntimeError, "passed gate"):
                        mod.main()
                    clear.assert_not_called()

    def test_triage_custom_verdict_and_guard(self):
        mod = load("triage/run-status-triage")
        self.assertIn("approved", mod.triage_guard({}, {"approved"}, "language", None))
        for verdict, expected in [("ready", "park"), ("language", "language")]:
            with self.subTest(verdict=verdict), mock.patch.object(mod, "gh_json", side_effect=[{"labels": [{"name": "rfc"}]}, []]), mock.patch.object(mod, "gh"), mock.patch.object(mod, "add_labels") as add, mock.patch.object(mod, "remove_labels"):
                self.assertEqual(mod.apply_verdict(verdict, [], False), expected)
                self.assertIn("rfc" if verdict == "language" else "status:parked", add.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
