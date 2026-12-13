"""Unit tests for orchestration/scripts/close_check/run-needs-close-check."""
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent / "run-needs-close-check"


def load_mod(env_overrides=None):
    env = {
        "REPO": "faberlang/radix",
        "ISSUE": "900",
        "ACTOR": "shipyard-agents[bot]",
        "EVENT_NAME": "issues",
        "RUN_ID": "42",
        "RUN_URL": "https://github.com/faberlang/radix/actions/runs/42",
        "SHIPYARD_ORG_CONFIG_DIR": tempfile.gettempdir(),
    }
    if env_overrides:
        env.update(env_overrides)
    with mock.patch.dict(os.environ, env, clear=False):
        loader = importlib.machinery.SourceFileLoader("run_needs_close_check_mod", str(SCRIPT))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
    return mod


class CloseCheckUnitTests(unittest.TestCase):
    def test_parse_explicit_candidates(self):
        mod = load_mod()
        self.assertIsNone(mod.parse_explicit_candidates("no marker here"))
        self.assertEqual(
            mod.parse_explicit_candidates("<!-- close-check-issues: 101, 102, 900, 101, 103 -->"),
            [101, 102, 103],
        )

    def test_is_candidate_issue_filters_correctly(self):
        mod = load_mod()
        skips = {"epic", "ceo-report", "status:ignore"}
        base = {
            "number": 10,
            "state": "closed",
            "state_reason": "completed",
            "labels": [{"name": "status:ready"}],
        }
        self.assertTrue(mod.is_candidate_issue(base, skips))
        self.assertFalse(mod.is_candidate_issue({**base, "pull_request": {}}, skips))
        self.assertFalse(mod.is_candidate_issue({**base, "state": "open"}, skips))
        self.assertFalse(mod.is_candidate_issue({**base, "state_reason": "not_planned"}, skips))
        self.assertFalse(mod.is_candidate_issue({**base, "labels": [{"name": "epic"}]}, skips))
        self.assertFalse(mod.is_candidate_issue({**base, "labels": [{"name": "close-check-report"}]}, skips))
        self.assertFalse(mod.is_candidate_issue({**base, "labels": [{"name": "status:split"}]}, skips))
        self.assertFalse(mod.is_candidate_issue({**base, "number": 900}, skips))
        # Ruled gated issues (e.g. language + language:ruled) must be checked; unruled are skipped.
        skips_with_gate = skips | {"language"}
        self.assertFalse(
            mod.is_candidate_issue(
                {**base, "labels": [{"name": "language"}]},
                skips_with_gate,
                gate_label="language",
                gate_ruled_label="language:ruled",
            )
        )
        self.assertTrue(
            mod.is_candidate_issue(
                {**base, "labels": [{"name": "language"}, {"name": "language:ruled"}]},
                skips_with_gate,
                gate_label="language",
                gate_ruled_label="language:ruled",
            )
        )

    def test_validate_output_accepts_and_rejects_bad_data(self):
        mod = load_mod()
        good = mod.validate_output(
            {
                "structured_output": {
                    "summary": "Checked 2 issues; 1 looks unimplemented.",
                    "checked_count": 2,
                    "suspects": [
                        {
                            "issue": 101,
                            "reason": "Fixes #101 missing @alice",
                            "evidence": "src/foo.rs has no bar()",
                        }
                    ],
                }
            },
            {101, 102},
        )
        self.assertEqual(len(good["suspects"]), 1)
        self.assertIn("relates to #101", good["suspects"][0]["reason"])
        self.assertIn("`@alice`", good["suspects"][0]["reason"])

        with self.assertRaises(ValueError):
            mod.validate_output(
                {
                    "summary": "ok",
                    "checked_count": 1,
                    "suspects": [{"issue": 999, "reason": "r", "evidence": "e"}],
                },
                {101},
            )
        with self.assertRaises(ValueError):
            mod.validate_output(
                {
                    "summary": "ok",
                    "checked_count": 1,
                    "suspects": [
                        {"issue": 101, "reason": "r1", "evidence": "e1"},
                        {"issue": 101, "reason": "r2", "evidence": "e2"},
                    ],
                },
                {101},
            )

    def test_clean_run_comments_closes_and_removes_label(self):
        mod = load_mod()
        tracking = {
            "number": 900,
            "state": "open",
            "body": "<!-- close-check-issues: 101 -->",
            "labels": [{"name": "close-check-report"}, {"name": "needs:close-check"}],
        }
        closed_101 = {
            "number": 101,
            "title": "Add foo flag",
            "state": "closed",
            "state_reason": "completed",
            "closed_at": "2026-12-13T19:00:00Z",
            "body": "Implement --foo flag",
            "labels": [],
        }

        def fake_api(path, check=True):
            if path == "repos/faberlang/radix":
                return {"private": True}
            if path == "repos/faberlang/radix/issues/900":
                return tracking
            if path == "repos/faberlang/radix/issues/101":
                return closed_101
            if path.startswith("repos/faberlang/radix/issues/101/timeline"):
                return []
            if path.startswith("repos/faberlang/radix/issues/101/comments"):
                return []
            raise AssertionError(f"unexpected api path {path}")

        def fake_run(cmd, **kwargs):
            out_path = Path(cmd[-1])
            out_path.write_text(
                json.dumps({
                    "structured_output": {
                        "summary": "Checked 1 closed issue; implementation present on main.",
                        "checked_count": 1,
                        "suspects": [],
                    }
                })
            )
            return mock.Mock(returncode=0, stdout="", stderr="")

        gh_calls = []

        def fake_gh(*args, **kwargs):
            gh_calls.append(args)
            return "{}"

        with mock.patch.object(mod, "api", side_effect=fake_api), \
             mock.patch.object(mod, "gh", side_effect=fake_gh), \
             mock.patch.object(mod.models, "flow_enabled", return_value=True), \
             mock.patch.object(mod, "resolve_role", return_value="needs:close-check"), \
             mock.patch.object(mod.subprocess, "check_output", return_value="abcdef1234567890\n"), \
             mock.patch.object(mod.subprocess, "run", side_effect=fake_run):
            rc = mod.main()

        self.assertEqual(rc, 0)
        comment_calls = [c for c in gh_calls if "issues/900/comments" in " ".join(c)]
        close_calls = [c for c in gh_calls if "state=closed" in " ".join(c)]
        delete_calls = [c for c in gh_calls if "DELETE" in c and "needs%3Aclose-check" in " ".join(c)]
        self.assertEqual(len(comment_calls), 1)
        self.assertEqual(len(close_calls), 1)
        self.assertEqual(len(delete_calls), 1)

    def test_suspect_run_comments_removes_label_and_leaves_open(self):
        mod = load_mod()
        tracking = {
            "number": 900,
            "state": "open",
            "body": "<!-- close-check-issues: 101 -->",
            "labels": [{"name": "close-check-report"}, {"name": "needs:close-check"}],
        }
        closed_101 = {
            "number": 101,
            "title": "Add bar command",
            "state": "closed",
            "state_reason": "completed",
            "closed_at": "2026-12-13T19:00:00Z",
            "body": "Implement `bar` subcommand",
            "labels": [],
        }

        def fake_api(path, check=True):
            if path == "repos/faberlang/radix":
                return {"private": True}
            if path == "repos/faberlang/radix/issues/900":
                return tracking
            if path == "repos/faberlang/radix/issues/101":
                return closed_101
            if path.startswith("repos/faberlang/radix/issues/101/timeline"):
                return []
            if path.startswith("repos/faberlang/radix/issues/101/comments"):
                return []
            raise AssertionError(f"unexpected api path {path}")

        def fake_run(cmd, **kwargs):
            out_path = Path(cmd[-1])
            out_path.write_text(
                json.dumps({
                    "structured_output": {
                        "summary": "Checked 1 closed issue; #101 appears unimplemented.",
                        "checked_count": 1,
                        "suspects": [
                            {
                                "issue": 101,
                                "reason": "No `bar` subcommand exists on main.",
                                "evidence": "grep for `bar` in src/cli.rs returned 0 matches.",
                            }
                        ],
                    }
                })
            )
            return mock.Mock(returncode=0, stdout="", stderr="")

        gh_calls = []

        def fake_gh(*args, **kwargs):
            gh_calls.append(args)
            return "{}"

        with mock.patch.object(mod, "api", side_effect=fake_api), \
             mock.patch.object(mod, "gh", side_effect=fake_gh), \
             mock.patch.object(mod.models, "flow_enabled", return_value=True), \
             mock.patch.object(mod, "resolve_role", return_value="needs:close-check"), \
             mock.patch.object(mod.subprocess, "check_output", return_value="abcdef1234567890\n"), \
             mock.patch.object(mod.subprocess, "run", side_effect=fake_run):
            rc = mod.main()

        self.assertEqual(rc, 0)
        comment_calls = [c for c in gh_calls if "issues/900/comments" in " ".join(c)]
        close_calls = [c for c in gh_calls if "state=closed" in " ".join(c)]
        delete_calls = [c for c in gh_calls if "DELETE" in c and "needs%3Aclose-check" in " ".join(c)]
        self.assertEqual(len(comment_calls), 1)
        self.assertIn("#101", " ".join(comment_calls[0]))
        self.assertIn("No issues were automatically reopened", " ".join(comment_calls[0]))
        self.assertEqual(len(close_calls), 0)  # Must remain OPEN when suspects are found!
        self.assertEqual(len(delete_calls), 1)

    def test_zero_candidates_closes_without_invoking_llm(self):
        mod = load_mod()
        tracking = {
            "number": 900,
            "state": "open",
            "body": "<!-- close-check-issues: 101 -->",
            "labels": [{"name": "close-check-report"}, {"name": "needs:close-check"}],
        }
        reopened_101 = {
            "number": 101,
            "title": "Already reopened",
            "state": "open",
            "state_reason": None,
            "labels": [],
        }

        def fake_api(path, check=True):
            if path == "repos/faberlang/radix":
                return {"private": True}
            if path == "repos/faberlang/radix/issues/900":
                return tracking
            if path == "repos/faberlang/radix/issues/101":
                return reopened_101
            raise AssertionError(f"unexpected api path {path}")

        gh_calls = []

        with mock.patch.object(mod, "api", side_effect=fake_api), \
             mock.patch.object(mod, "gh", side_effect=lambda *a, **k: (gh_calls.append(a), "{}")[1]), \
             mock.patch.object(mod.models, "flow_enabled", return_value=True), \
             mock.patch.object(mod.subprocess, "check_output", return_value="abcdef1234567890\n"), \
             mock.patch.object(mod.subprocess, "run") as run_mock:
            rc = mod.main()

        self.assertEqual(rc, 0)
        run_mock.assert_not_called()
        self.assertTrue(any("state=closed" in " ".join(c) for c in gh_calls))

    def test_paused_flow_skips_without_writes(self):
        mod = load_mod()
        tracking = {
            "number": 900,
            "state": "open",
            "body": "<!-- close-check-issues: 101 -->",
            "labels": [{"name": "needs:close-check"}],
        }
        with mock.patch.object(mod, "api", side_effect=[{"private": True}, tracking]), \
             mock.patch.object(mod.models, "flow_enabled", return_value=False), \
             mock.patch.object(mod, "gh") as gh_mock:
            self.assertEqual(mod.main(), 0)
            gh_mock.assert_not_called()

    def test_multi_chunk_aggregates_suspects_across_batches(self):
        mod = load_mod()
        mod.CHUNK_SIZE = 2
        tracking = {
            "number": 900,
            "state": "open",
            "body": "<!-- close-check-issues: 101,102,103 -->",
            "labels": [{"name": "close-check-report"}, {"name": "needs:close-check"}],
        }

        def make_closed(num):
            return {
                "number": num,
                "title": f"Task {num}",
                "state": "closed",
                "state_reason": "completed",
                "closed_at": "2026-12-13T19:00:00Z",
                "body": f"Do task {num}",
                "labels": [],
            }

        def fake_api(path, check=True):
            if path == "repos/faberlang/radix":
                return {"private": True}
            if path == "repos/faberlang/radix/issues/900":
                return tracking
            for n in (101, 102, 103):
                if path == f"repos/faberlang/radix/issues/{n}":
                    return make_closed(n)
                if path.startswith(f"repos/faberlang/radix/issues/{n}/"):
                    return []
            raise AssertionError(f"unexpected api path {path}")

        chunk_calls = []

        def fake_run(cmd, **kwargs):
            out_path = Path(cmd[-1])
            chunk_calls.append(out_path.name)
            if out_path.name == "result-1.json":
                payload = {"summary": "Batch 1 ok", "checked_count": 2, "suspects": []}
            else:
                payload = {
                    "summary": "Batch 2 flagged #103",
                    "checked_count": 1,
                    "suspects": [{"issue": 103, "reason": "Missing", "evidence": "Not in src/"}],
                }
            out_path.write_text(json.dumps({"structured_output": payload}))
            return mock.Mock(returncode=0, stdout="", stderr="")

        gh_calls = []
        with mock.patch.object(mod, "api", side_effect=fake_api), \
             mock.patch.object(mod, "gh", side_effect=lambda *a, **k: (gh_calls.append(a), "{}")[1]), \
             mock.patch.object(mod.models, "flow_enabled", return_value=True), \
             mock.patch.object(mod, "resolve_role", return_value="needs:close-check"), \
             mock.patch.object(mod.prompts, "compose_role_overlay", return_value=""), \
             mock.patch.object(mod.subprocess, "check_output", return_value="abcdef1234567890\n"), \
             mock.patch.object(mod.subprocess, "run", side_effect=fake_run):
            rc = mod.main()

        self.assertEqual(rc, 0)
        self.assertEqual(chunk_calls, ["result-1.json", "result-2.json"])
        comment_calls = [c for c in gh_calls if "issues/900/comments" in " ".join(c)]
        close_calls = [c for c in gh_calls if "state=closed" in " ".join(c)]
        self.assertEqual(len(comment_calls), 1)
        self.assertIn("#103", " ".join(comment_calls[0]))
        self.assertIn("across 2 batches", " ".join(comment_calls[0]))
        self.assertEqual(len(close_calls), 0)

    def test_extract_linked_pr_newest_first_handles_bounced_prs_and_ignores_non_main_pr(self):
        mod = load_mod()
        # 4 bounced/closed PRs followed by the actual closing PR #500, plus a release-branch PR #501.
        timeline = [
            {"event": "cross-referenced", "source": {"issue": {"number": n, "pull_request": {}, "repository": {"full_name": "faberlang/radix"}}}}
            for n in (10, 11, 12, 13, 500, 501)
        ]
        pr_nums, _ = mod.extract_linked_pr_and_commits(timeline)
        self.assertEqual(pr_nums[:2], [501, 500])

        item = {
            "number": 101,
            "title": "Fix thing",
            "state": "closed",
            "state_reason": "completed",
            "closed_at": "2026-12-13T19:00:00Z",
            "body": "Body",
            "labels": [],
        }

        def fake_api(path, check=True):
            if path.startswith("repos/faberlang/radix/issues/101/timeline"):
                return timeline
            if path == "repos/faberlang/radix/pulls/501":
                return {
                    "number": 501,
                    "title": "Release backport",
                    "merged_at": "2026-12-13T19:10:00Z",
                    "merge_commit_sha": "deadbeef" * 5,
                    "base": {"ref": "release/0.9"},
                    "body": "",
                }
            if path == "repos/faberlang/radix/pulls/500":
                return {
                    "number": 500,
                    "title": "Real fix",
                    "merged_at": "2026-12-13T19:00:00Z",
                    "merge_commit_sha": "abcdef12" * 5,
                    "base": {"ref": "main"},
                    "body": "Fixes #101",
                }
            if path.startswith("repos/faberlang/radix/pulls/500/files"):
                return [{"filename": "crates/foo/src/lib.rs", "status": "modified", "additions": 5, "deletions": 1}]
            if path.startswith("repos/faberlang/radix/pulls/"):
                return {"number": 10, "merged_at": None, "base": {"ref": "main"}}
            if path.startswith("repos/faberlang/radix/issues/101/comments"):
                return []
            raise AssertionError(f"unexpected api path {path}")

        with mock.patch.object(mod, "api", side_effect=fake_api), \
             mock.patch.object(mod, "commit_in_head", side_effect=lambda sha: sha == "abcdef12" * 5):
            rec, skip_reason = mod.gather_candidate_context(item, private_repo=True, default_branch="main")

        self.assertIsNone(skip_reason)
        self.assertEqual(rec["merged_prs"], [500])

    def test_failure_handler_skips_when_label_removed_mid_run(self):
        mod = load_mod()
        tracking_open = {
            "number": 900,
            "state": "open",
            "body": "<!-- close-check-issues: 101 -->",
            "labels": [{"name": "needs:close-check"}],
        }
        tracking_dequeued = {
            "number": 900,
            "state": "open",
            "body": "<!-- close-check-issues: 101 -->",
            "labels": [{"name": "close-check-report"}],
        }
        with mock.patch.object(mod, "api", side_effect=[{"private": True}, tracking_open, RuntimeError("boom"), tracking_dequeued]), \
             mock.patch.object(mod.models, "flow_enabled", return_value=True), \
             mock.patch.object(mod, "gh") as gh_mock:
            rc = mod.main()
        self.assertEqual(rc, 0)
        gh_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
