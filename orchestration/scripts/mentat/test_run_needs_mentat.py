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

    def test_full_issue_body_and_long_comments_not_truncated_below_200k(self):
        from unittest import mock

        long_body = "EPIC_START\n" + ("b" * 12_000) + "\nEPIC_END"
        long_pass1 = "PASS1_START\n" + ("p" * 28_000) + "\nPASS1_END"
        long_followup = "FOLLOWUP_START\n" + ("f" * 6_000) + "\nFOLLOWUP_END"
        issue = {
            "number": 42,
            "state": "open",
            "title": "Long epic",
            "body": long_body,
            "author_association": "OWNER",
            "user": {"login": "ianzepp"},
            "labels": [{"name": "epic"}, {"name": "needs:mentat"}],
        }
        comments = [
            {"user": {"login": "shipyard-agents[bot]"}, "author_association": "NONE", "created_at": "2026-12-14T13:51:17Z", "body": long_pass1},
            {"user": {"login": "ianzepp"}, "author_association": "OWNER", "created_at": "2026-12-14T14:24:02Z", "body": long_followup},
        ]
        captured_prompt = {}

        def fake_run(cmd, **_kwargs):
            prompt_path = Path(cmd[cmd.index("--raw") + 1])
            out_path = Path(cmd[cmd.index("--raw") + 2])
            captured_prompt["text"] = prompt_path.read_text(encoding="utf-8")
            out_path.write_text("## Root Cause\n" + ("x" * 120) + "\n<!-- mentat-outcome: memo -->\n", encoding="utf-8")
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(mod, "MODELS_TOML", Path("/nonexistent")), \
             mock.patch.object(mod, "TRUSTED_BOTS", {"shipyard-agents[bot]"}), \
             mock.patch.object(mod, "repo_is_public", return_value=False), \
             mock.patch.object(mod, "gh_json", side_effect=[issue, [comments], issue]), \
             mock.patch.object(mod, "gh", return_value=""), \
             mock.patch.object(mod, "delete_label"), \
             mock.patch.object(mod.subprocess, "check_output", return_value="abcdef1234\n"), \
             mock.patch.object(mod.subprocess, "run", side_effect=fake_run):
            rc = mod.main()

        self.assertEqual(rc, 0)
        prompt_text = captured_prompt["text"]
        for marker in ("EPIC_START", "EPIC_END", "PASS1_START", "PASS1_END", "FOLLOWUP_START", "FOLLOWUP_END"):
            self.assertIn(marker, prompt_text)


if __name__ == "__main__":
    unittest.main()
