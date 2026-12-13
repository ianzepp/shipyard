import importlib.machinery
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_module(name: str, filename: str):
    loader = importlib.machinery.SourceFileLoader(name, str(HERE / filename))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class TriageScrubIllegalDoneWhenTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("SHIPYARD_ORG_CONFIG_DIR", tempfile.gettempdir())
        os.environ.setdefault("REPO", "example/app")
        os.environ.setdefault("ISSUE", "10115")
        os.environ.setdefault("RUN_ID", "99999")
        os.environ.setdefault("RUN_URL", "https://github.com/example/app/actions/runs/99999")
        self.mod = load_module("run_status_triage_mod", "run-status-triage")

    def test_schema_is_valid_json_and_requires_illegal_done_when(self):
        schema = json.loads((HERE / "schema.json").read_text())
        self.assertIn("illegal_done_when", schema["required"])
        self.assertIn("illegal_done_when", schema["properties"])

    def test_removes_unexecutable_bullet_only_inside_done_when(self):
        body = (
            "### Context\n\n"
            "- Run `cargo test -p faber --test emit_kir_integration_test` and report passing output.\n\n"
            "### Done when\n\n"
            "- Crate unit tests in `radix-kir` pass.\n"
            "- Run `cargo test -p faber --test emit_kir_integration_test` and report passing output.\n"
            "- `scripta/check-open-core-boundary` passes.\n\n"
            "### Rules\n\n"
            "- Never run the MIR interpreter.\n"
        )
        items = [{
            "line": "- Run `cargo test -p faber --test emit_kir_integration_test` and report passing output.",
            "reason": "prohibited: building/testing faber in agent lane",
            "replacement": "",
        }]
        updated, applied, emptied = self.mod.scrub_illegal_done_when(body, items)
        self.assertFalse(emptied)
        self.assertEqual(len(applied), 1)
        self.assertEqual(applied[0]["action"], "removed")
        self.assertIn("### Context\n\n- Run `cargo test -p faber --test emit_kir_integration_test`", updated)
        done_part = updated.split("### Done when", 1)[1].split("### Rules", 1)[0]
        self.assertNotIn("cargo test -p faber", done_part)
        self.assertIn("Crate unit tests in `radix-kir` pass.", done_part)
        self.assertIn("`scripta/check-open-core-boundary` passes.", done_part)

    def test_rewrites_compound_bullet_and_handles_heading_variants_and_duplicates(self):
        body = (
            "Part 3 of 3.\n\n"
            "### Done-when\n\n"
            "- [ ] A selected target profile survives a CLI document round-trip, and decoded standalone KIR fixtures drive the expected oracle or printer output.\n"
            "- `cargo test --workspace` passes.\n\n"
            "---\n\n"
            "- `cargo test --workspace` passes.\n\n"
            "<!-- plan -->\n"
            "- **Done when:**\n"
            "- `cargo test --workspace` passes.\n"
            "<!-- /plan -->\n"
        )
        items = [
            {
                "line": "A selected target profile survives a CLI document round-trip, and decoded standalone KIR fixtures drive the expected oracle or printer output.",
                "reason": "CLI round-trip requires running faber in-lane",
                "replacement": "- Decoded standalone KIR fixtures drive the expected oracle or printer output.",
            },
            {
                "line": "- `cargo test --workspace` passes.",
                "reason": "prohibited: whole-workspace cargo test in agent lane",
                "replacement": "",
            },
        ]
        updated, applied, emptied = self.mod.scrub_illegal_done_when(body, items)
        self.assertFalse(emptied)
        # Rewrites compound bullet + removes duplicate in BOTH Done-when and plan's Done when,
        # while keeping the copy after `---` untouched!
        self.assertEqual(len(applied), 3)
        self.assertIn("- [ ] Decoded standalone KIR fixtures drive the expected oracle or printer output.", updated)
        after_hr = updated.split("---", 1)[1].split("<!-- plan -->", 1)[0]
        self.assertIn("cargo test --workspace", after_hr)
        plan_part = updated.split("<!-- plan -->", 1)[1]
        self.assertNotIn("cargo test --workspace", plan_part)

    def test_heading_plain_and_colon_outside_bold_and_sub_bullets_dropped(self):
        body = (
            "Done when:\n"
            "- Run `cargo test -p faber` on host:\n"
            "  - verify stdout output\n"
            "  - verify `-o` file output\n"
            "- Keep `radix-kir` unit tests green.\n\n"
            "**Notes**:\n"
            "- Run `cargo test -p faber` on host:\n"
        )
        items = [{
            "line": "- Run `cargo test -p faber` on host:",
            "reason": "prohibited in agent lane",
            "replacement": "",
        }]
        updated, applied, emptied = self.mod.scrub_illegal_done_when(body, items)
        self.assertFalse(emptied)
        self.assertEqual(len(applied), 1)
        done_part = updated.split("Done when:", 1)[1].split("**Notes**:", 1)[0]
        self.assertNotIn("cargo test -p faber", done_part)
        self.assertNotIn("verify stdout output", done_part)
        self.assertNotIn("verify `-o` file output", done_part)
        self.assertIn("Keep `radix-kir` unit tests green.", done_part)
        # Copy under **Notes**: stays untouched
        self.assertIn("**Notes**:\n- Run `cargo test -p faber` on host:", updated)

    def test_detects_emptied_done_when_and_preserves_crlf_and_code_blocks(self):
        body = (
            "```fab\r\n"
            "a\r\n\r\n\r\nb\r\n"
            "```\r\n\r\n"
            "**Done when**:\r\n"
            "- Run `cargo test -p faber` and verify CLI output.\r\n"
        )
        items = [{
            "line": "- Run `cargo test -p faber` and verify CLI output.",
            "reason": "prohibited",
            "replacement": "",
        }]
        updated, applied, emptied = self.mod.scrub_illegal_done_when(body, items)
        self.assertTrue(emptied)
        self.assertEqual(len(applied), 1)
        # Preserves CRLF and multi-blank-line fenced code block outside Done when
        self.assertIn("a\r\n\r\n\r\nb\r\n", updated)
        self.assertNotIn("cargo test -p faber", updated)

    def test_skips_noop_rewrite_and_short_targets_and_fenced_blocks(self):
        body = (
            "~~~md\r\n"
            "### Done when\r\n"
            "- Run `cargo test -p faber` inside tilde fence.\r\n"
            "~~~\r\n\r\n"
            "### Done when\r\n\r\n"
            "```\r\n"
            "- Run `cargo test -p faber` inside fenced example.\r\n"
            "```\r\n"
            "- short\r\n"
            "- Keep `radix-kir` unit tests green.\r\n"
        )
        items = [
            {"line": "- short", "reason": "too short", "replacement": ""},
            {"line": "- Run `cargo test -p faber` inside fenced example.", "reason": "fenced", "replacement": ""},
            {"line": "- Run `cargo test -p faber` inside tilde fence.", "reason": "tilde fenced", "replacement": ""},
            {"line": "- Keep `radix-kir` unit tests green.", "reason": "noop", "replacement": "Keep `radix-kir` unit tests green."},
        ]
        updated, applied, emptied = self.mod.scrub_illegal_done_when(body, items)
        self.assertEqual(applied, [])
        self.assertFalse(emptied)
        self.assertEqual(updated, body)

    def test_format_scrub_audit_lines_escapes_backticks_and_multiline_reason(self):
        lines = self.mod.format_scrub_audit_lines([
            {
                "action": "removed",
                "old": "- Run `cargo test -p faber`",
                "new": "",
                "reason": "line1\nline2",
            }
        ], routed_to_plan=True)
        joined = "\n".join(lines)
        self.assertIn("`` - Run `cargo test -p faber` `` — line1 line2", joined)
        self.assertIn("routed to `status:plan`", joined)

    def _run_record(self, payload: dict):
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            claude_json = tdir / "claude.json"
            verdict_file = tdir / "verdict"
            meta_file = tdir / "meta.json"
            rec_meta_file = tdir / "record-meta.json"
            cases_file = tdir / "cases.md"
            cases_file.write_text("")
            meta_file.write_text(json.dumps({"has_failed_pr": False, "failed_after_judge_or_cto": False}))
            claude_json.write_text(json.dumps(payload))
            env = dict(
                os.environ,
                ISSUE="10115",
                RUN_ID="99999",
                RUN_URL="https://example/run",
                VERDICT_FILE=str(verdict_file),
                RECORD_META_FILE=str(rec_meta_file),
                CASES_FILE=str(cases_file),
                META_FILE=str(meta_file),
                RULED="0",
            )
            proc = subprocess.run(
                ["python3", str(HERE / "triage-post"), "record", str(claude_json)],
                cwd=str(HERE.parents[1]),
                capture_output=True, text=True, env=env,
            )
            rec_meta = json.loads(rec_meta_file.read_text()) if rec_meta_file.exists() else None
            verdict = verdict_file.read_text().strip() if verdict_file.exists() else ""
            return proc, verdict, rec_meta

    def test_triage_post_record_handles_illegal_done_when_nulls_and_invalid_input(self):
        base = {
            "asks": "Emit canonical KIR documents.",
            "cto_close": "none",
            "failed_pr_route": "none",
            "done_on_main": "partly",
            "done_evidence": "",
            "premise_valid": True,
            "premise_note": "",
            "language_change": False,
            "ask_clear": True,
            "how_clear": True,
            "one_job": True,
            "size": "m",
            "prerequisites": [],
            "operator_question": "",
            "tree_check": "- Checked device_kernels.rs",
            "cross_check": "none found",
            "scope_note": "- Update device_kernels.rs",
            "refs": "",
            "priority": "p2",
            "p0": False,
            "p0_reason": "",
        }
        # replacement=None tolerated
        proc, verdict, rec_meta = self._run_record({
            "structured_output": dict(base, illegal_done_when=[{
                "line": "- Run `cargo test -p faber` and verify CLI output.",
                "reason": "prohibited in agent lane",
                "replacement": None,
            }])
        })
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(verdict, "ready")
        self.assertEqual(rec_meta["illegal_done_when"][0]["replacement"], "")

        # structured_output=None fails cleanly (not AttributeError)
        proc_null, _, _ = self._run_record({"structured_output": None})
        self.assertNotEqual(proc_null.returncode, 0)
        self.assertIn("no valid answer", proc_null.stderr)
        self.assertNotIn("AttributeError", proc_null.stderr)

        # malformed illegal_done_when fails validation cleanly
        proc_bad, _, _ = self._run_record({"structured_output": dict(base, illegal_done_when="bad")})
        self.assertNotEqual(proc_bad.returncode, 0)
        self.assertIn("no valid answer", proc_bad.stderr)

    def test_unclear_ask_routes_to_cto_and_post_authority_failure_parks(self):
        loader = importlib.machinery.SourceFileLoader("triage_post_routing", str(HERE / "triage-post"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        tp = importlib.util.module_from_spec(spec)
        loader.exec_module(tp)
        answers = {"cto_close": "none", "done_on_main": "no", "premise_valid": True,
                   "language_change": False, "failed_pr_route": "none", "operator_question": "",
                   "ask_clear": False, "how_clear": False}
        self.assertEqual(tp.derive(answers, [], False)[0], "cto")
        self.assertEqual(tp.derive(answers, [], False, failed_after_judge_or_cto=True)[0], "park")
        from unittest import mock
        with mock.patch.object(self.mod, "gh_json", side_effect=[{"labels": [{"name": "status:triage"}]}, []]), \
             mock.patch.object(self.mod, "gh") as gh, mock.patch.object(self.mod, "add_labels") as add, \
             mock.patch.object(self.mod, "remove_labels"):
            self.assertEqual(self.mod.apply_verdict("park", [], False), "park")
        add.assert_called_once_with(["status:parked"], {"status:triage"})
        self.assertIn("post-authority-park", str(gh.call_args))

    def test_extract_cited_cases_resolves_short_corpus_suite_paths(self):
        loader = importlib.machinery.SourceFileLoader("triage_post_mod", str(HERE / "triage-post"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        tp = importlib.util.module_from_spec(spec)
        loader.exec_module(tp)

        existing = {
            "corpus/reference/operator-group/modulus-u64/u64-host-jit-miscompile.fab",
            "corpus/reference/operator-group/modulus-u64/wrapping-xor-then-multiply.fab",
            "corpus/behavior/borrow-alias/case/main.fab",
            "corpus/behavior/ad-activation/air-sigmoid/main.fab",
            "corpus/behavior/glyph-binary/extrema-mixed-literals/case.toml",
            "corpus/product/demo/main.fab",
            "corpus/product/demo/faber.toml",
        }
        text = (
            "### Cases\n"
            "- `reference/operator-group/modulus-u64/u64-host-jit-miscompile.fab`\n"
            "- `reference/operator-group/modulus-u64/wrapping-xor-then-multiply.fab`\n"
            "- `corpus/reference/operator-group/modulus-u64/u64-host-jit-miscompile.fab` (dup)\n"
            "- `behavior/borrow-alias/case/main.fab`\n"
            "- `behavior/ad-activation/air-sigmoid` (`fail`)\n"
            "- `behavior/glyph-binary/extrema-mixed-literals` (`fail`)\n"
            "- `product/demo/main.fab`\n"
            "- `crates/foo/reference/not-a-corpus-case.fab`\n"
            "- `reference/does-not-exist/x.fab`\n"
        )
        cited = tp.extract_cited_cases(text, isfile=lambda p: p in existing)
        self.assertEqual(
            cited,
            [
                "corpus/reference/operator-group/modulus-u64/u64-host-jit-miscompile.fab",
                "corpus/reference/operator-group/modulus-u64/wrapping-xor-then-multiply.fab",
                "corpus/behavior/borrow-alias/case/main.fab",
                "corpus/behavior/ad-activation/air-sigmoid/main.fab",
                "corpus/behavior/glyph-binary/extrema-mixed-literals",
                "corpus/product/demo/main.fab",
            ],
        )

    def test_triage_corpus_target_detection_binary_resolution_and_suite_cmd(self):
        loader = importlib.machinery.SourceFileLoader("triage_post_target_mod", str(HERE / "triage-post"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        tp = importlib.util.module_from_spec(spec)
        loader.exec_module(tp)

        # Target detection from regression-cases marker, title, and default
        self.assertEqual(
            tp.detect_corpus_target('<!-- regression-cases {"target":"c","device":"cpu","cases":[]} -->', "Title"),
            ("c", "cpu"),
        )
        self.assertEqual(
            tp.detect_corpus_target("Some body", "Corpus target c: observed E1765 refusals"),
            ("c", "cpu"),
        )
        self.assertEqual(tp.detect_corpus_target("Ordinary bug", "Fix parser"), ("clif-jit", "cpu"))

        # Binary resolution prefers sibling full binary for non-clif-jit targets (including symlinks), or skips cleanly
        lean = "/Volumes/Lanes/vivi/cache/faber-builds/lean/current/faber"
        full = "/Volumes/Lanes/vivi/cache/faber-builds/full/current/faber"
        sym = "/Users/dev/.faber/bin/faber"
        from unittest import mock
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FABER_FULL_BIN", None)
            self.assertEqual(tp.resolve_faber_bin("clif-jit", lean, isfile=lambda p: p == lean), (lean, ""))
            self.assertEqual(tp.resolve_faber_bin("c", lean, isfile=lambda p: p in (lean, full)), (full, ""))
            self.assertEqual(
                tp.resolve_faber_bin("c", sym, isfile=lambda p: p in (sym, full), realpath=lambda p: lean if p == sym else p),
                (full, ""),
            )
            bin_path, reason = tp.resolve_faber_bin("c", sym, isfile=lambda p: p == sym, realpath=lambda p: lean if p == sym else p)
            self.assertEqual(bin_path, "")
            self.assertIn("requires full faber binary", reason)

        # Suite-aware --case command building (including nested src/main.fab package roots)
        files = {
            "corpus/reference/corpus.toml",
            "corpus/behavior/corpus.toml",
            "corpus/behavior/import-declaration/mixed-library-aliases/faber.toml",
            "corpus/product/corpus.toml",
            "corpus/product/demo/faber.toml",
        }
        self.assertEqual(
            tp.build_corpus_cmd(full, "corpus/reference/keyword/a.fab", target="c", isfile=lambda p: p in files),
            [full, "corpus", "corpus/reference", "--target", "c", "--device", "cpu", "--case", "keyword/a.fab"],
        )
        self.assertEqual(
            tp.build_corpus_cmd(lean, "corpus/behavior/ad-activation/air-sigmoid/main.fab", target="clif-jit", isfile=lambda p: p in files),
            [lean, "corpus", "corpus/behavior", "--target", "clif-jit", "--device", "cpu", "--case", "ad-activation/air-sigmoid/main.fab"],
        )
        self.assertEqual(
            tp.build_corpus_cmd(lean, "corpus/behavior/import-declaration/mixed-library-aliases/src/main.fab", target="clif-jit", isfile=lambda p: p in files),
            [lean, "corpus", "corpus/behavior", "--target", "clif-jit", "--device", "cpu", "--case", "import-declaration/mixed-library-aliases"],
        )
        self.assertEqual(
            tp.build_corpus_cmd(lean, "corpus/product/demo/main.fab", target="clif-jit", isfile=lambda p: p in files),
            [lean, "corpus", "corpus/product", "--target", "clif-jit", "--device", "cpu", "--case", "demo"],
        )

    def test_triage_post_rejects_empty_tree_check_or_cross_check(self):
        base = {
            "asks": "Fix bug.",
            "cto_close": "none",
            "failed_pr_route": "none",
            "done_on_main": "no",
            "done_evidence": "",
            "premise_valid": True,
            "premise_note": "",
            "language_change": False,
            "ask_clear": True,
            "how_clear": True,
            "one_job": True,
            "size": "s",
            "prerequisites": [],
            "operator_question": "",
            "tree_check": "",
            "cross_check": "none found",
            "scope_note": "",
            "refs": "",
            "priority": "p2",
            "p0": False,
            "p0_reason": "",
        }
        proc_empty, _, _ = self._run_record({"structured_output": base})
        self.assertNotEqual(proc_empty.returncode, 0)
        proc_ws, _, _ = self._run_record({"structured_output": dict(base, tree_check="   ")})
        self.assertNotEqual(proc_ws.returncode, 0)

    def test_open_followup_pr_guard_defers_triage_and_preserves_label(self):
        from unittest import mock

        self.mod.REPO = "example/app"
        self.mod.ISSUE = 10391
        self.mod.ACTOR = "shipyard-bot[bot]"
        self.mod.EVENT_NAME = "issues"
        calls = []
        issue_obj = {
            "number": 10391, "state": "open",
            "body": "Follow-up surfaced by `pr-review` on #10389.\n\n<!-- pr-followup pr:10389 key:abcdef1234 -->\n",
            "labels": [{"name": "status:triage"}],
            "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "shipyard-bot[bot]"}, "author_association": "NONE",
        }

        def fake_gh(*args, check=True, inp=None):
            calls.append(args)
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10391"):
                return json.dumps(issue_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "repos/example/app/pulls/10389"):
                return json.dumps({"number": 10389, "state": "open"})
            return "{}"

        deleted = []
        with mock.patch.object(self.mod, "MODELS_TOML", Path("/nonexistent-models-toml")), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod, "delete_label", side_effect=lambda lb: deleted.append(lb)), \
             mock.patch.object(self.mod.subprocess, "run") as run_mock:
            rc = self.mod.main()
        self.assertEqual(rc, 0)
        run_mock.assert_not_called()
        self.assertEqual(deleted, [])
        self.assertIn(("api", "repos/example/app/pulls/10389"), calls)

        # Closed/merged PR returns None so triage proceeds normally
        with mock.patch.object(self.mod, "gh_json", return_value={"number": 10389, "state": "closed"}):
            self.assertIsNone(self.mod.open_followup_pr(issue_obj["body"]))

    def test_followup_lookup_failure_cannot_trigger_premature_triage(self):
        from unittest import mock
        body = "<!-- pr-followup pr:42 key:abcdef1234 -->"
        with mock.patch.object(self.mod, "gh_json", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "source PR #42"):
                self.mod.open_followup_pr(body)

    def test_agent_tier_schema_and_apply_verdict_preserves_existing_tier(self):
        from unittest import mock

        schema = json.loads((HERE / "schema.json").read_text())
        self.assertIn("agent_tier", schema["required"])
        self.assertEqual(schema["properties"]["agent_tier"]["enum"], ["t1", "t2", "t3"])

        # Applies agent:t2 when no explicit agent:t* label exists.
        added = []
        issue_no_tier = {"state": "open", "labels": [{"name": "status:triage"}], "sub_issues_summary": {"total": 0, "completed": 0}}
        with mock.patch.object(self.mod, "gh_json", side_effect=[issue_no_tier, [], [], issue_no_tier]), \
             mock.patch.object(self.mod, "add_labels", side_effect=lambda lbs, ex: (added.extend(lbs), ex.update(lbs))), \
             mock.patch.object(self.mod, "remove_labels"), \
             mock.patch.object(self.mod, "wire_blocked_by"):
            self.mod.apply_verdict("ready", [], False, priority="p3", agent_tier="t2")
        self.assertIn("agent:t2", added)
        self.assertIn("priority:p3", added)

        # Does NOT overwrite an existing explicit agent:t0 label.
        added.clear()
        issue_with_t0 = {"state": "open", "labels": [{"name": "status:triage"}, {"name": "agent:t0"}], "sub_issues_summary": {"total": 0, "completed": 0}}
        with mock.patch.object(self.mod, "gh_json", side_effect=[issue_with_t0, [], [], issue_with_t0]), \
             mock.patch.object(self.mod, "add_labels", side_effect=lambda lbs, ex: (added.extend(lbs), ex.update(lbs))), \
             mock.patch.object(self.mod, "remove_labels"), \
             mock.patch.object(self.mod, "wire_blocked_by"):
            self.mod.apply_verdict("ready", [], False, priority="p2", agent_tier="t2")
        self.assertNotIn("agent:t2", added)

    def test_priority_downgrades_bot_label_but_preserves_human_priority(self):
        from unittest import mock

        # 1) Bot-applied priority:p1 + status:auto downgraded to p2 removes priority:p1 and status:auto
        bot_issue = {
            "state": "open",
            "labels": [{"name": "status:triage"}, {"name": "priority:p1"}, {"name": "status:auto"}],
            "sub_issues_summary": {"total": 0, "completed": 0},
        }
        bot_events = [
            {"event": "labeled", "label": {"name": "priority:p1"}, "actor": {"login": "shipyard-agents[bot]", "type": "Bot"}},
            {"event": "labeled", "label": {"name": "status:auto"}, "actor": {"login": "shipyard-agents[bot]", "type": "Bot"}},
        ]
        bot_issue_after = {
            "state": "open",
            "labels": [{"name": "status:triage"}, {"name": "priority:p2"}, {"name": "agent:t2"}],
            "sub_issues_summary": {"total": 0, "completed": 0},
        }
        added, removed = [], []
        with mock.patch.object(self.mod, "gh_json", side_effect=[bot_issue, [], [bot_events], bot_issue_after]), \
             mock.patch.object(self.mod, "add_labels", side_effect=lambda lbs, ex: (added.extend(lbs), ex.update(lbs))), \
             mock.patch.object(self.mod, "remove_labels", side_effect=lambda lbs, ex: removed.extend(lbs)), \
             mock.patch.object(self.mod, "wire_blocked_by"):
            self.mod.apply_verdict("ready", [], False, priority="p2", agent_tier="t2")
        self.assertIn("priority:p2", added)
        self.assertNotIn("status:auto", added)
        self.assertIn("priority:p1", removed)
        self.assertIn("status:auto", removed)

        # 2) Human-applied priority:p1 is preserved even when triage suggests p3
        human_issue = {
            "state": "open",
            "labels": [{"name": "status:triage"}, {"name": "priority:p1"}],
            "sub_issues_summary": {"total": 0, "completed": 0},
        }
        human_events = [
            {"event": "labeled", "label": {"name": "priority:p1"}, "actor": {"login": "ianzepp", "type": "User"}},
        ]
        added.clear()
        removed.clear()
        with mock.patch.object(self.mod, "gh_json", side_effect=[human_issue, [], [human_events], human_issue]), \
             mock.patch.object(self.mod, "add_labels", side_effect=lambda lbs, ex: (added.extend(lbs), ex.update(lbs))), \
             mock.patch.object(self.mod, "remove_labels", side_effect=lambda lbs, ex: removed.extend(lbs)), \
             mock.patch.object(self.mod, "trigger_label"), \
             mock.patch.object(self.mod, "wire_blocked_by"):
            self.mod.apply_verdict("ready", [], False, priority="p3", agent_tier="t2")
        self.assertNotIn("priority:p3", added)
        self.assertNotIn("priority:p1", removed)
        self.assertIn("status:auto", added)

        # 3) Human-applied priority:p3 is NOT overwritten by default p2
        human_p3 = {
            "state": "open",
            "labels": [{"name": "status:triage"}, {"name": "priority:p3"}],
            "sub_issues_summary": {"total": 0, "completed": 0},
        }
        human_p3_events = [
            {"event": "labeled", "label": {"name": "priority:p3"}, "actor": {"login": "ianzepp", "type": "User"}},
        ]
        added.clear()
        removed.clear()
        with mock.patch.object(self.mod, "gh_json", side_effect=[human_p3, [], [human_p3_events], human_p3]), \
             mock.patch.object(self.mod, "add_labels", side_effect=lambda lbs, ex: (added.extend(lbs), ex.update(lbs))), \
             mock.patch.object(self.mod, "remove_labels", side_effect=lambda lbs, ex: removed.extend(lbs)), \
             mock.patch.object(self.mod, "wire_blocked_by"):
            self.mod.apply_verdict("ready", [], False, priority="p2", agent_tier="t2")
        self.assertNotIn("priority:p2", added)
        self.assertNotIn("priority:p3", removed)

        # 4) Existing priority:p3 + bot-applied status:auto strips status:auto when triage confirms p3
        bounced_p3 = {
            "state": "open",
            "labels": [{"name": "status:triage"}, {"name": "priority:p3"}, {"name": "status:auto"}],
            "sub_issues_summary": {"total": 0, "completed": 0},
        }
        bounced_p3_after = {
            "state": "open",
            "labels": [{"name": "status:triage"}, {"name": "priority:p3"}, {"name": "agent:t2"}],
            "sub_issues_summary": {"total": 0, "completed": 0},
        }
        bounced_events = [
            {"event": "labeled", "label": {"name": "priority:p3"}, "actor": {"login": "shipyard-agents[bot]", "type": "Bot"}},
            {"event": "labeled", "label": {"name": "status:auto"}, "actor": {"login": "shipyard-agents[bot]", "type": "Bot"}},
        ]
        added.clear()
        removed.clear()
        with mock.patch.object(self.mod, "gh_json", side_effect=[bounced_p3, [], [bounced_events], bounced_p3_after]), \
             mock.patch.object(self.mod, "add_labels", side_effect=lambda lbs, ex: (added.extend(lbs), ex.update(lbs))), \
             mock.patch.object(self.mod, "remove_labels", side_effect=lambda lbs, ex: removed.extend(lbs)), \
             mock.patch.object(self.mod, "wire_blocked_by"):
            self.mod.apply_verdict("ready", [], False, priority="p3", agent_tier="t2")
        self.assertIn("status:auto", removed)
        self.assertNotIn("status:auto", added)


class TriageDiscoveryTests(unittest.TestCase):
    def test_discovery_prompts_and_lookup_failure(self):
        from unittest import mock
        from types import SimpleNamespace

        os.environ.setdefault("REPO", "example/app")
        os.environ.setdefault("ISSUE", "1")
        self.enterContext(mock.patch.dict(os.environ, {"SHIPYARD_ORG_CONFIG_DIR": tempfile.gettempdir()}))
        mod = load_module("triage_discovery_test", "run-status-triage")
        for mode in ("direct", "inherited", "ordinary", "error"):
            with self.subTest(mode=mode):
                issue = {"number": 1, "state": "open", "body": "",
                         "labels": [{"name": "status:triage"}] + ([{"name": "discovery"}] if mode == "direct" else [])}
                prompts_seen = []
                def gh_json(*args, **kwargs):
                    path = args[-1]
                    if path == "repos/example/app":
                        return {"private": True}
                    if path.endswith("/parent"):
                        if mode == "inherited":
                            return {"number": 2, "labels": [{"name": "discovery"}]}
                        raise RuntimeError("HTTP 503" if mode == "error" else "HTTP 404")
                    return issue
                def run(args, **kwargs):
                    if "--role" in args:
                        prompts_seen.append(Path(args[args.index("--role") + 2]).read_text())
                        return SimpleNamespace(returncode=1, stdout="", stderr="")
                    return SimpleNamespace(returncode=0, stdout="issue thread", stderr="")
                with mock.patch.object(mod, "REPO", "example/app"), mock.patch.object(mod, "ISSUE", 1), \
                     mock.patch.object(mod, "EVENT_NAME", "issues"), mock.patch.object(mod, "MODELS_TOML", Path("/nonexistent-models-toml")), \
                     mock.patch.object(mod, "gh_json", side_effect=gh_json), mock.patch.object(mod, "has_open_pr", return_value=False), \
                     mock.patch.object(mod, "post_infra_failure", return_value=2) as failure, \
                     mock.patch.object(mod.subprocess, "check_output", side_effect=[str(HERE), "abc"]), \
                     mock.patch.object(mod.subprocess, "run", side_effect=run), mock.patch.object(mod.os, "chdir"), \
                     mock.patch.object(mod.prompts, "compose_role_overlay", return_value=""):
                    self.assertEqual(mod.main(), 2)
                if mode == "error":
                    self.assertFalse(prompts_seen)
                    self.assertIn("discovery lookup failed", failure.call_args.args[0])
                else:
                    self.assertEqual(len(prompts_seen), 1)
                    prompt = prompts_seen[0]
                    self.assertEqual("**Discovery mode:**" in prompt, mode != "ordinary")
                    if mode != "ordinary":
                        self.assertIn('done_on_main: "yes"', prompt)
                        self.assertIn("evidence-backed comment", prompt)
                        self.assertIn("ready", prompt)

    def test_circuit_breaker_fast_fails_before_llm(self):
        from unittest import mock

        os.environ.setdefault("REPO", "example/app")
        os.environ.setdefault("ISSUE", "99")
        self.enterContext(mock.patch.dict(os.environ, {"SHIPYARD_ORG_CONFIG_DIR": tempfile.gettempdir()}))
        mod = load_module("triage_breaker_test", "run-status-triage")
        issue = {"number": 99, "state": "open", "body": "", "labels": [{"name": "status:triage"}, {"name": "status:auto"}]}
        stage_comments = [
            {"author_association": "OWNER", "body": f"<!-- triage-outcome: plan run:{i} -->"}
            for i in range(8)
        ]
        added = []
        removed = []
        comments_posted = []
        def gh_json(*args, **kwargs):
            path = args[-1]
            if path == "repos/example/app":
                return {"private": True}
            if "/comments?" in path:
                return [stage_comments]
            if "/events?" in path:
                return [[]]
            return issue
        with mock.patch.object(mod, "REPO", "example/app"), mock.patch.object(mod, "ISSUE", 99), \
             mock.patch.object(mod, "EVENT_NAME", "issues"), mock.patch.object(mod, "MODELS_TOML", Path("/nonexistent-models-toml")), \
             mock.patch.object(mod, "gh_json", side_effect=gh_json), mock.patch.object(mod, "has_open_pr", return_value=False), \
             mock.patch.object(mod, "add_labels", side_effect=lambda lbs, ex: (added.extend(lbs), ex.update(lbs))), \
             mock.patch.object(mod, "remove_labels", side_effect=lambda lbs, ex: removed.extend(lbs)), \
             mock.patch.object(mod, "gh", side_effect=lambda *a, **k: (comments_posted.append(a), "")[1]), \
             mock.patch.object(mod.subprocess, "run") as run:
            self.assertEqual(mod.main(), 0)
            run.assert_not_called()
        self.assertEqual(added, ["status:parked", "needs:human"])
        self.assertIn("status:triage", removed)
        self.assertTrue(any(any("<!-- circuit-breaker" in x for x in c) for c in comments_posted))


if __name__ == "__main__":
    unittest.main()
