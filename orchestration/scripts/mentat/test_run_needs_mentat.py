#!/usr/bin/env python3
"""Unit tests for orchestration/scripts/mentat/run-needs-mentat."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "run-needs-mentat"

os.environ.setdefault("SHIPYARD_ORG_CONFIG_DIR", tempfile.gettempdir())
os.environ.setdefault("REPO", "faberlang/radix")
os.environ.setdefault("ISSUE", "42")

loader = importlib.machinery.SourceFileLoader("run_needs_mentat_mod", str(SCRIPT))
spec = importlib.util.spec_from_loader(loader.name, loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)


class RunNeedsMentatTest(unittest.TestCase):
    def test_ignored_issue_is_not_processed(self):
        from unittest import mock
        issue = {'state': 'open', 'labels': [{'name': 'needs:mentat'}, {'name': 'status:ignore'}]}
        with mock.patch.object(mod, 'ISSUE', 42), mock.patch.object(mod, 'ACTOR', ''), \
             mock.patch.object(mod, 'flow_enabled', return_value=True), \
             mock.patch.object(mod, 'gh_json', return_value=issue), mock.patch.object(mod, 'gh') as write, \
             mock.patch.object(mod, 'repo_is_public') as visibility:
            self.assertEqual(mod.main(), 0)
        visibility.assert_not_called(); write.assert_not_called()

    def test_parse_mentat_outcome_picks_last_valid_or_defaults_memo(self):
        self.assertEqual(mod.parse_mentat_outcome("Analysis\n<!-- mentat-outcome: ready -->"), "ready")
        self.assertEqual(
            mod.parse_mentat_outcome("<!-- mentat-outcome: plan -->\nlater\n<!-- mentat-outcome: needs-human -->"),
            "needs-human",
        )
        self.assertEqual(mod.parse_mentat_outcome("<!-- mentat-outcome: bogus -->"), "memo")
        self.assertEqual(mod.parse_mentat_outcome("No tag at all"), "memo")

    def test_gated_and_epic_issues_coerce_work_outcomes_to_memo(self):
        self.assertEqual(mod.effective_outcome("ready", {"epic", "needs:mentat"}), "memo")
        self.assertEqual(mod.effective_outcome("plan", {"language", "needs:mentat"}), "memo")
        self.assertEqual(mod.effective_outcome("ready", {"mentat-report", "needs:mentat"}), "memo")
        self.assertEqual(mod.effective_outcome("ready", {"language", "language:ruled", "needs:mentat"}), "ready")
        self.assertEqual(mod.effective_outcome("needs-human", {"epic", "needs:mentat"}), "needs-human")
        self.assertEqual(mod.effective_outcome("plan", {"needs:mentat"}), "plan")

    def test_apply_labels_ready_clears_stale_hold_and_claim_labels(self):
        from unittest import mock

        removed = []
        triggered = []
        with mock.patch.object(mod, "delete_label", side_effect=removed.append), \
             mock.patch.object(mod, "trigger_label", side_effect=lambda lb, _ex: triggered.append(lb)):
            res = mod.apply_labels("ready", {"needs:mentat", "status:pick", "status:claimed", "status:reject", "blocked-on"})
        self.assertEqual(res, "status:ready")
        self.assertEqual(triggered, ["status:ready"])
        for lb in ("needs:mentat", "status:pick", "status:claimed", "status:reject", "blocked-on"):
            self.assertIn(lb, removed)


if __name__ == "__main__":
    unittest.main()
