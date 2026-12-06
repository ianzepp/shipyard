import importlib.machinery
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent


def load_module():
    os.environ.setdefault("SHIPYARD_ORG_CONFIG_DIR", tempfile.gettempdir())
    os.environ.setdefault("REPO", "example/app")
    os.environ.setdefault("ISSUE", "10108")
    os.environ.setdefault("RUN_ID", "99999")
    os.environ.setdefault("RUN_URL", "https://github.com/example/app/actions/runs/99999")
    loader = importlib.machinery.SourceFileLoader("run_needs_compact_mod", str(HERE / "run-needs-compact"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class RunNeedsCompactTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.mod.REPO = "example/app"
        self.mod.ISSUE = 10108
        self.mod.ACTOR = "ianzepp"
        self.mod.EVENT_NAME = "issues"
        self.mod.TRIGGER_LABEL = ""
        self.mod.RUN_ID = "99999"
        self.mod.RUN_URL = "https://github.com/example/app/actions/runs/99999"
        self.mod.ORG_TOOLS = HERE.parent
        self.mod.TRUSTED_BOTS = {"github-actions[bot]", "shipyard-bot[bot]"}
        self.mod.STRIP_PREFIXES = ("size:", "legacy-", "peer:", "verify:")
        self.mod._PERM_CACHE.clear()

    def test_select_replacement_labels_carries_forward_and_strips_only_transient_or_retired(self):
        # Non-needs:human issue: must NOT inject needs:human; carries status/needs/agent-tier/domain labels;
        # strips concrete agent model pins and transient/retired labels.
        orig = [
            "needs:compact", "status:claimed", "status:split", "status:plan-review", "status:releasing",
            "status:pick", "status:auto", "needs:cto", "agent:t1", "agent:t3", "agent:terra", "agent:default",
            "size:l", "legacy-semantic", "peer", "peer:codex", "verify:cuda", "blocked-on", "audited",
            "priority:p1", "language", "language:ruled", "faber", "lib",
        ]
        got = self.mod.select_replacement_labels(orig)
        self.assertEqual(
            got,
            ["status:pick", "status:auto", "needs:cto", "agent:t1", "agent:t3", "priority:p1", "language", "language:ruled", "faber", "lib"],
        )
        self.assertNotIn("needs:human", got)

        # Issue with needs:human (or legacy needs-human) / status:parked: preserves hold labels without
        # duplicates AND strips active workflow/dispatch labels so hold gates cannot be bypassed.
        got_human = self.mod.select_replacement_labels([
            "needs:compact", "status:pick", "status:triage", "needs:cto", "needs:cuda",
            "status:parked", "needs-human", "needs:human", "agent:t1", "priority:p1",
        ])
        self.assertEqual(got_human, ["status:parked", "needs:human", "agent:t1", "priority:p1"])

        # Only needs:compact -> empty list.
        self.assertEqual(self.mod.select_replacement_labels(["needs:compact"]), [])

    def test_unwrap_pi_json_output_handles_envelope_and_clamps_title(self):
        env = {
            "structured_output": {"title": "A" * 300, "body": "B" * 250},
            "model": "codex/gpt-6.2-astra",
            "thinking": "medium",
        }
        title, body = self.mod.unwrap_pi_json_output(env)
        self.assertEqual(len(title), 256)
        self.assertEqual(len(body), 250)
        with self.assertRaises(ValueError):
            self.mod.unwrap_pi_json_output({"structured_output": {"title": 123, "body": "B" * 250}})

    def test_find_existing_compaction_respects_trust(self):
        untrusted = [{"user": {"login": "stranger"}, "author_association": "NONE", "body": "<!-- compacted-into: #12345 -->"}]
        trusted = [{"user": {"login": "shipyard-bot[bot]"}, "author_association": "NONE", "body": "<!-- compacted-into: #12346 -->"}]
        with mock.patch.object(self.mod, "has_write_access", side_effect=lambda u: u == "shipyard-bot[bot]"):
            self.assertIsNone(self.mod.find_existing_compaction(untrusted))
            self.assertEqual(self.mod.find_existing_compaction(untrusted + trusted), 12346)

    def test_format_comments_prioritizes_rulings_over_later_high_signal_comments(self):
        comments = [
            {"user": {"login": "shipyard-bot[bot]"}, "author_association": "NONE", "created_at": "2026-12-04T10:00:00Z", "body": "<!-- reconciler {\"gen\":1} -->"},
            {"user": {"login": "ianzepp"}, "author_association": "OWNER", "created_at": "2026-12-04T10:05:00Z", "body": "**Ruling:** Always choose Option B."},
            {"user": {"login": "shipyard-bot[bot]"}, "author_association": "NONE", "created_at": "2026-12-04T10:10:00Z", "body": "<!-- judge-verdict issue:10108 -->\n" + ("X" * 3000)},
            {"user": {"login": "shipyard-bot[bot]"}, "author_association": "NONE", "created_at": "2026-12-04T10:20:00Z", "body": "<!-- cto-opinion -->\n" + ("Y" * 3000)},
        ]
        text, rulings = self.mod.format_comments_for_prompt(comments, max_chars=3500)
        self.assertNotIn("<!-- reconciler", text)
        self.assertIn("Always choose Option B.", text)
        self.assertEqual(len(rulings), 1)

    def test_compose_replacement_body_checks_full_ruling_and_never_truncates_ruling(self):
        ruling_text = "**Ruling:** Deferred errors inside promise<T -> E> (Option B).\n\n2. Fail closed on backend lowering."
        ruling = {
            "user": {"login": "ianzepp"},
            "created_at": "2026-12-04T18:59:00Z",
            "html_url": "https://github.com/example/app/issues/10014#issuecomment-1",
            "body": ruling_text,
        }
        # Only quoting the opening line must still append the full verbatim ruling.
        partial_llm = "**Ruling:** Deferred errors inside promise<T -> E> (Option B).\n\n" + ("Z" * 65000)
        body = self.mod.compose_replacement_body(10014, "abcdef1234", "https://example/run", partial_llm, [ruling])
        self.assertIn("### Language Ruling (carried verbatim from #10014)", body)
        self.assertIn("2. Fail closed on backend lowering.", body)
        self.assertLessEqual(len(body), 62200)
        # Full verbatim text already present -> no duplicate appendix.
        body2 = self.mod.compose_replacement_body(10014, "abcdef1234", "https://example/run", ruling_text, [ruling])
        self.assertNotIn("carried verbatim from #10014", body2)

    def test_main_wires_parent_and_dependencies_before_closing_original(self):
        calls = []
        issue_obj = {
            "number": 10108,
            "id": 910108,
            "state": "open",
            "title": "Land the pure-Faber Norma S-expression codec",
            "body": "Part 1 of 2 of #8822.",
            "labels": [
                {"name": "needs:compact"}, {"name": "needs:human"}, {"name": "status:parked"},
                {"name": "priority:p1"}, {"name": "faber"}, {"name": "lib"},
            ],
            "assignees": [],
            "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"},
            "author_association": "OWNER",
        }
        parent_obj = {
            "number": 8822, "id": 908822, "state": "open", "title": "Parent epic", "body": "Full spec.",
            "repository_url": "https://api.github.com/repos/example/app",
            "labels": [], "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }
        blocker_obj = {
            "number": 8786, "id": 908786, "state": "open", "title": "Open blocker",
            "repository_url": "https://api.github.com/repos/example/app",
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }
        downstream_obj = {
            "number": 10107, "id": 910107, "state": "open", "title": "Part 2",
            "repository_url": "https://api.github.com/repos/example/app",
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }

        def fake_gh(*args, check=True, inp=None):
            calls.append((args, inp))
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10108"):
                return json.dumps(issue_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/comments"):
                return json.dumps([[]])
            if args == ("api", "repos/example/app/issues/10108/parent"):
                return json.dumps(parent_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocked_by"):
                return json.dumps([[blocker_obj]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocking"):
                return json.dumps([[downstream_obj]])
            if args[0] == "api" and "pulls?state=all" in args[1]:
                return json.dumps([])
            if args[:4] == ("api", "repos/example/app/issues", "-X", "POST"):
                return json.dumps({"number": 10250, "id": 910250})
            return "{}"

        def fake_run(cmd, **kw):
            out_path = Path(cmd[-1])
            out_path.write_text(json.dumps({
                "structured_output": {
                    "title": "Land pure-Faber Norma S-expression codec (norma:sexp)",
                    "body": "### Goal & Spec\n" + ("Detailed standalone spec. " * 20),
                },
                "model": "codex/gpt-6.2-astra",
                "thinking": "medium",
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="b8a6eb0981\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        create_idx = next(i for i, (a, _) in enumerate(calls) if a[:4] == ("api", "repos/example/app/issues", "-X", "POST"))
        parent_idx = next(i for i, (a, _) in enumerate(calls) if a[:2] == ("api", "repos/example/app/issues/8822/sub_issues"))
        new_blocked_idx = next(i for i, (a, _) in enumerate(calls) if a[:2] == ("api", "repos/example/app/issues/10250/dependencies/blocked_by"))
        down_blocked_idx = next(i for i, (a, _) in enumerate(calls) if a[:2] == ("api", "repos/example/app/issues/10107/dependencies/blocked_by"))
        close_note_idx = next(i for i, (a, _) in enumerate(calls) if a[:2] == ("api", "repos/example/app/issues/10108/comments") and any("<!-- compacted-into: #10250 -->" in x for x in a))
        close_idx = next(i for i, (a, _) in enumerate(calls) if a[:4] == ("api", "repos/example/app/issues/10108", "-X", "PATCH"))
        labels_idx = next(i for i, (a, _) in enumerate(calls) if a[:4] == ("api", "repos/example/app/issues/10250/labels", "-X", "POST"))
        drop_idx = next(i for i, (a, _) in enumerate(calls) if a[:2] == ("api", "-X") and "DELETE" in a and "issues/10108/labels/" in a[-1])
        self.assertLess(create_idx, parent_idx)
        self.assertLess(parent_idx, close_note_idx)
        self.assertLess(new_blocked_idx, close_note_idx)
        self.assertLess(down_blocked_idx, close_note_idx)
        self.assertLess(close_note_idx, close_idx)
        self.assertLess(close_idx, labels_idx)
        self.assertLess(close_idx, drop_idx)
        created_payload = json.loads(calls[create_idx][1])
        self.assertNotIn("labels", created_payload)
        self.assertIn("<!-- compacted-from: #10108 run:99999 -->", created_payload["body"])
        labels_payload = json.loads(calls[labels_idx][1])
        self.assertEqual(labels_payload["labels"], ["needs:human", "status:parked", "priority:p1", "faber", "lib"])

    def test_main_refuses_to_close_original_on_cross_repo_blocking_dep(self):
        calls = []
        issue_obj = {
            "number": 10108, "id": 910108, "state": "open", "title": "Test issue title",
            "body": "Body", "labels": [{"name": "needs:compact"}, {"name": "needs:human"}],
            "assignees": [], "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }
        cross_repo_dep = {
            "number": 42, "id": 777042, "state": "open", "title": "Other repo downstream",
            "repository_url": "https://api.github.com/repos/example/lib",
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }

        def fake_gh(*args, check=True, inp=None):
            calls.append((args, inp))
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10108"):
                return json.dumps(issue_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/comments"):
                return json.dumps([[]])
            if args == ("api", "repos/example/app/issues/10108/parent"):
                return ""
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocked_by"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocking"):
                return json.dumps([[cross_repo_dep]])
            if args[0] == "api" and "pulls?state=all" in args[1]:
                return json.dumps([])
            if args[:4] == ("api", "repos/example/app/issues", "-X", "POST"):
                return json.dumps({"number": 10251, "id": 910251})
            return "{}"

        def fake_run(cmd, **kw):
            Path(cmd[-1]).write_text(json.dumps({
                "structured_output": {"title": "Replacement title here", "body": "x" * 250},
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="b8a6eb0981\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
            rc = self.mod.main()

        self.assertEqual(rc, 2)
        # Must NOT touch radix#42 and must NOT close #10108
        self.assertFalse(any("issues/42/" in " ".join(a) for a, _ in calls))
        self.assertFalse(any(a[:4] == ("api", "repos/example/app/issues/10108", "-X", "PATCH") for a, _ in calls))
        # Replacement must be parked with status:parked + needs:human so CEO cannot route it
        new_lbl_idx = next(i for i, (a, _) in enumerate(calls) if a[:4] == ("api", "repos/example/app/issues/10251/labels", "-X", "POST"))
        self.assertEqual(json.loads(calls[new_lbl_idx][1])["labels"], ["status:parked", "needs:human"])
        # Original must be parked BEFORE needs:compact is deleted
        park_orig_idx = next(i for i, (a, _) in enumerate(calls) if a[:4] == ("api", "repos/example/app/issues/10108/labels", "-X", "POST"))
        del_compact_idx = next(i for i, (a, _) in enumerate(calls) if "DELETE" in a and "needs%3Acompact" in a[-1])
        self.assertLess(park_orig_idx, del_compact_idx)
        self.assertEqual(json.loads(calls[park_orig_idx][1])["labels"], ["status:parked"])
        # Must still record <!-- compacted-into: #10251 --> so retries don't duplicate
        self.assertTrue(any("<!-- compacted-into: #10251 -->" in " ".join(a) for a, _ in calls))

    def test_main_aborts_on_unwired_blocked_by_or_parent_edge(self):
        for case in ("blocked_by_cross_repo", "parent_wire_fail"):
            calls = []
            issue_obj = {
                "number": 10108, "id": 910108, "state": "open", "title": "Active pick issue",
                "body": "Body", "labels": [{"name": "needs:compact"}, {"name": "status:pick"}],
                "assignees": [], "sub_issues_summary": {"total": 0, "completed": 0},
                "user": {"login": "ianzepp"}, "author_association": "OWNER",
            }
            parent_obj = {
                "number": 8822, "id": 908822, "state": "open", "title": "Parent epic",
                "repository_url": "https://api.github.com/repos/example/app",
                "labels": [], "user": {"login": "ianzepp"}, "author_association": "OWNER",
            }
            cross_blocker = {
                "number": 77, "id": 777077, "state": "open", "title": "Cross-repo blocker",
                "repository_url": "https://api.github.com/repos/example/lib",
                "user": {"login": "ianzepp"}, "author_association": "OWNER",
            }

            def fake_gh(*args, check=True, inp=None):
                calls.append((args, inp))
                if args == ("api", "repos/example/app"):
                    return json.dumps({"private": True})
                if args == ("api", "repos/example/app/issues/10108"):
                    return json.dumps(issue_obj)
                if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                    return json.dumps([[]])
                if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/comments"):
                    return json.dumps([[]])
                if args == ("api", "repos/example/app/issues/10108/parent"):
                    return json.dumps(parent_obj) if case == "parent_wire_fail" else ""
                if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocked_by"):
                    return json.dumps([[cross_blocker]]) if case == "blocked_by_cross_repo" else json.dumps([[]])
                if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocking"):
                    return json.dumps([[]])
                if args[0] == "api" and "pulls?state=all" in args[1]:
                    return json.dumps([])
                if args[:4] == ("api", "repos/example/app/issues", "-X", "POST"):
                    return json.dumps({"number": 10252, "id": 910252})
                if args[:2] == ("api", "repos/example/app/issues/8822/sub_issues"):
                    raise RuntimeError("500 parent wire failed")
                return "{}"

            def fake_run(cmd, **kw):
                Path(cmd[-1]).write_text(json.dumps({
                    "structured_output": {"title": "Replacement title here", "body": "x" * 250},
                }))
                return mock.Mock(returncode=0, stdout="", stderr="")

            with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
                 mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
                 mock.patch.object(self.mod.subprocess, "check_output", return_value="b8a6eb0981\n"), \
                 mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
                rc = self.mod.main()

            self.assertEqual(rc, 2, case)
            self.assertFalse(any(a[:4] == ("api", "repos/example/app/issues/10108", "-X", "PATCH") for a, _ in calls), case)
            new_lbl_idx = next(i for i, (a, _) in enumerate(calls) if a[:4] == ("api", "repos/example/app/issues/10252/labels", "-X", "POST"))
            self.assertEqual(json.loads(calls[new_lbl_idx][1])["labels"], ["status:parked", "needs:human"], case)

    def test_main_skips_when_open_pr_or_open_sub_issues_exist(self):
        for case in ("open_pr", "open_sub"):
            calls = []
            issue_obj = {
                "number": 10108, "id": 910108, "state": "open", "title": "Test issue title",
                "body": "Body", "labels": [{"name": "needs:compact"}], "assignees": [],
                "sub_issues_summary": {"total": 2, "completed": 1} if case == "open_sub" else {"total": 0, "completed": 0},
                "user": {"login": "ianzepp"}, "author_association": "OWNER",
            }
            open_prs = [[{"number": 10199, "head": {"ref": "agent/issue-10108"}}]] if case == "open_pr" else [[]]

            def fake_gh(*args, check=True, inp=None):
                calls.append(args)
                if args == ("api", "repos/example/app"):
                    return json.dumps({"private": True})
                if args == ("api", "repos/example/app/issues/10108"):
                    return json.dumps(issue_obj)
                if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                    return json.dumps(open_prs)
                return "{}"

            with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
                 mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
                 mock.patch.object(self.mod.subprocess, "run") as run_mock:
                rc = self.mod.main()

            self.assertEqual(rc, 0, case)
            run_mock.assert_not_called()
            self.assertTrue(any("-X" in a and "DELETE" in a and "needs%3Acompact" in a[-1] for a in calls), case)

    def test_main_skips_if_already_compacted_while_running(self):
        issue_obj = {
            "number": 10108, "id": 910108, "state": "open", "title": "Test issue title",
            "body": "Body", "labels": [{"name": "needs:compact"}], "assignees": [],
            "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }
        comment_calls = [0]
        created_calls = []

        def fake_gh(*args, check=True, inp=None):
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10108"):
                return json.dumps(issue_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/comments"):
                comment_calls[0] += 1
                if comment_calls[0] == 1:
                    return json.dumps([[]])
                return json.dumps([[{"user": {"login": "shipyard-bot[bot]"}, "author_association": "NONE", "body": "<!-- compacted-into: #10250 -->"}]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocking"):
                return json.dumps([[]])
            if args[:4] == ("api", "repos/example/app/issues", "-X", "POST"):
                created_calls.append(args)
            return json.dumps([])

        def fake_run(cmd, **kw):
            Path(cmd[-1]).write_text(json.dumps({
                "structured_output": {"title": "Replacement title here", "body": "x" * 250},
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="b8a6eb0981\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        self.assertEqual(created_calls, [])

    def test_needs_human_auto_compact_skips_at_or_below_five_comments(self):
        self.mod.TRIGGER_LABEL = "needs:human"
        calls = []
        issue_obj = {
            "number": 10108, "id": 910108, "state": "open", "title": "Test issue title",
            "body": "Body", "labels": [{"name": "needs:human"}, {"name": "status:parked"}],
            "assignees": [], "comments": 5, "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }

        def fake_gh(*args, check=True, inp=None):
            calls.append(args)
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10108"):
                return json.dumps(issue_obj)
            return "{}"

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "run") as run_mock:
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        run_mock.assert_not_called()
        self.assertFalse(any("-X" in a and "DELETE" in a for a in calls))
        self.assertFalse(any("comments" in " ".join(a) and "-f" in a for a in calls))

    def test_needs_human_auto_compact_runs_when_more_than_five_comments(self):
        self.mod.TRIGGER_LABEL = "needs:human"
        calls = []
        issue_obj = {
            "number": 10108, "id": 910108, "state": "open", "title": "Noisy human issue",
            "body": "Body", "labels": [{"name": "needs:human"}, {"name": "status:parked"}, {"name": "priority:p1"}],
            "assignees": [], "comments": 6, "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }
        comments = [
            {"user": {"login": "shipyard-bot[bot]"}, "author_association": "NONE",
             "created_at": f"2026-12-04T10:0{i}:00Z", "body": f"Comment {i}"}
            for i in range(6)
        ]

        def fake_gh(*args, check=True, inp=None):
            calls.append((args, inp))
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10108"):
                return json.dumps(issue_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/comments"):
                return json.dumps([comments])
            if args == ("api", "repos/example/app/issues/10108/parent"):
                return ""
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocked_by"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocking"):
                return json.dumps([[]])
            if args[0] == "api" and "pulls?state=all" in args[1]:
                return json.dumps([])
            if args[:4] == ("api", "repos/example/app/issues", "-X", "POST"):
                return json.dumps({"number": 10260, "id": 910260})
            return "{}"

        def fake_run(cmd, **kw):
            Path(cmd[-1]).write_text(json.dumps({
                "structured_output": {"title": "Clean compacted replacement", "body": "x" * 250},
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="b8a6eb0981\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        labels_idx = next(i for i, (a, _) in enumerate(calls) if a[:4] == ("api", "repos/example/app/issues/10260/labels", "-X", "POST"))
        labels_payload = json.loads(calls[labels_idx][1])
        self.assertEqual(labels_payload["labels"], ["needs:human", "status:parked", "priority:p1"])
        # Original closed, never tries to delete absent needs:compact label
        self.assertTrue(any(a[:4] == ("api", "repos/example/app/issues/10108", "-X", "PATCH") for a, _ in calls))
        self.assertFalse(any("needs%3Acompact" in " ".join(a) for a, _ in calls))

    def test_manual_compact_without_needs_human_preserves_workflow_labels_only(self):
        self.mod.TRIGGER_LABEL = "needs:compact"
        calls = []
        issue_obj = {
            "number": 10108, "id": 910108, "state": "open", "title": "Active pick issue",
            "body": "Body",
            "labels": [
                {"name": "needs:compact"}, {"name": "status:pick"}, {"name": "status:claimed"},
                {"name": "agent:t1"}, {"name": "priority:p1"}, {"name": "faber"},
            ],
            "assignees": [], "comments": 3, "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }

        def fake_gh(*args, check=True, inp=None):
            calls.append((args, inp))
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10108"):
                return json.dumps(issue_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/comments"):
                return json.dumps([[]])
            if args == ("api", "repos/example/app/issues/10108/parent"):
                return ""
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocked_by"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocking"):
                return json.dumps([[]])
            if args[0] == "api" and "pulls?state=all" in args[1]:
                return json.dumps([])
            if args[:4] == ("api", "repos/example/app/issues", "-X", "POST"):
                return json.dumps({"number": 10262, "id": 910262})
            return "{}"

        def fake_run(cmd, **kw):
            Path(cmd[-1]).write_text(json.dumps({
                "structured_output": {"title": "Clean compacted pick replacement", "body": "x" * 250},
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="b8a6eb0981\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        labels_idx = next(i for i, (a, _) in enumerate(calls) if a[:4] == ("api", "repos/example/app/issues/10262/labels", "-X", "POST"))
        labels_payload = json.loads(calls[labels_idx][1])
        self.assertEqual(labels_payload["labels"], ["status:pick", "agent:t1", "priority:p1", "faber"])
        self.assertNotIn("needs:human", labels_payload["labels"])

    def test_needs_human_auto_compact_skips_silently_on_assigned_open_pr_or_untrusted_public_comments(self):
        for case in ("assigned", "open_pr", "open_sub", "public_untrusted"):
            self.mod.TRIGGER_LABEL = "needs:human"
            calls = []
            issue_obj = {
                "number": 10108, "id": 910108, "state": "open", "title": "Test issue title",
                "body": "Body", "labels": [{"name": "needs:human"}],
                "assignees": [{"login": "ianzepp"}] if case == "assigned" else [],
                "comments": 6,
                "sub_issues_summary": {"total": 2, "completed": 1} if case == "open_sub" else {"total": 0, "completed": 0},
                "user": {"login": "ianzepp"}, "author_association": "OWNER",
            }
            open_prs = [[{"number": 10199, "head": {"ref": "agent/issue-10108"}}]] if case == "open_pr" else [[]]
            comments = [
                {"user": {"login": "ianzepp" if i < 4 else "stranger"},
                 "author_association": "OWNER" if i < 4 else "NONE",
                 "created_at": f"2026-12-04T10:0{i}:00Z", "body": f"Comment {i}"}
                for i in range(6)
            ]

            def fake_gh(*args, check=True, inp=None):
                calls.append(args)
                if args == ("api", "repos/example/app"):
                    return json.dumps({"private": case != "public_untrusted"})
                if args == ("api", "repos/example/app/issues/10108"):
                    return json.dumps(issue_obj)
                if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                    return json.dumps(open_prs)
                if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/comments"):
                    return json.dumps([comments])
                return "{}"

            with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
                 mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
                 mock.patch.object(self.mod, "has_write_access", side_effect=lambda u: u == "ianzepp"), \
                 mock.patch.object(self.mod.subprocess, "run") as run_mock:
                rc = self.mod.main()

            self.assertEqual(rc, 0, case)
            run_mock.assert_not_called()
            # Must NOT delete needs:human or post noisy skip comments on auto-trigger
            self.assertFalse(any("-X" in a and "DELETE" in a for a in calls), case)
            self.assertFalse(any("Compaction skipped" in " ".join(a) for a in calls), case)

    def test_needs_human_auto_compact_aborts_if_label_removed_or_assigned_while_running(self):
        for case in ("removed", "assigned"):
            self.mod.TRIGGER_LABEL = "needs:human"
            issue_calls = [0]
            created_calls = []
            initial_issue = {
                "number": 10108, "id": 910108, "state": "open", "title": "Test issue title",
                "body": "Body", "labels": [{"name": "needs:human"}],
                "assignees": [], "comments": 6, "sub_issues_summary": {"total": 0, "completed": 0},
                "user": {"login": "ianzepp"}, "author_association": "OWNER",
            }
            fresh_issue = dict(initial_issue)
            if case == "removed":
                fresh_issue["labels"] = [{"name": "status:ready"}]
            else:
                fresh_issue["assignees"] = [{"login": "ianzepp"}]
            comments = [
                {"user": {"login": "ianzepp"}, "author_association": "OWNER",
                 "created_at": f"2026-12-04T10:0{i}:00Z", "body": f"Comment {i}"}
                for i in range(6)
            ]

            def fake_gh(*args, check=True, inp=None):
                if args == ("api", "repos/example/app"):
                    return json.dumps({"private": True})
                if args == ("api", "repos/example/app/issues/10108"):
                    issue_calls[0] += 1
                    return json.dumps(initial_issue if issue_calls[0] == 1 else fresh_issue)
                if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                    return json.dumps([[]])
                if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/comments"):
                    return json.dumps([comments])
                if args == ("api", "repos/example/app/issues/10108/parent"):
                    return ""
                if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocked_by"):
                    return json.dumps([[]])
                if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocking"):
                    return json.dumps([[]])
                if args[0] == "api" and "pulls?state=all" in args[1]:
                    return json.dumps([])
                if args[:4] == ("api", "repos/example/app/issues", "-X", "POST"):
                    created_calls.append(args)
                return "{}"

            def fake_run(cmd, **kw):
                Path(cmd[-1]).write_text(json.dumps({
                    "structured_output": {"title": "Clean compacted replacement", "body": "x" * 250},
                }))
                return mock.Mock(returncode=0, stdout="", stderr="")

            with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
                 mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
                 mock.patch.object(self.mod.subprocess, "check_output", return_value="b8a6eb0981\n"), \
                 mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
                rc = self.mod.main()

            self.assertEqual(rc, 0, case)
            self.assertEqual(created_calls, [], case)

    def test_explicit_needs_compact_takes_precedence_over_needs_human_trigger(self):
        self.mod.TRIGGER_LABEL = "needs:human"
        calls = []
        issue_obj = {
            "number": 10108, "id": 910108, "state": "open", "title": "Assigned short issue",
            "body": "Body", "labels": [{"name": "needs:human"}, {"name": "needs:compact"}, {"name": "nightly-red"}],
            "assignees": [{"login": "ianzepp"}], "comments": 1,
            "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }

        def fake_gh(*args, check=True, inp=None):
            calls.append((args, inp))
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10108"):
                return json.dumps(issue_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/comments"):
                return json.dumps([[]])
            if args == ("api", "repos/example/app/issues/10108/parent"):
                return ""
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocked_by"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocking"):
                return json.dumps([[]])
            if args[0] == "api" and "pulls?state=all" in args[1]:
                return json.dumps([])
            if args[:4] == ("api", "repos/example/app/issues", "-X", "POST"):
                return json.dumps({"number": 10261, "id": 910261})
            return "{}"

        def fake_run(cmd, **kw):
            Path(cmd[-1]).write_text(json.dumps({
                "structured_output": {"title": "Explicitly compacted replacement", "body": "x" * 250},
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="b8a6eb0981\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        create_idx = next(i for i, (a, _) in enumerate(calls) if a[:4] == ("api", "repos/example/app/issues", "-X", "POST"))
        created_payload = json.loads(calls[create_idx][1])
        self.assertEqual(created_payload.get("assignees"), ["ianzepp"])

    def test_needs_human_auto_compact_skips_partial_compaction_and_red_trackers(self):
        for case in ("already_compacted", "nightly_red"):
            self.mod.TRIGGER_LABEL = "needs:human"
            calls = []
            lbls = [{"name": "needs:human"}] + ([{"name": "nightly-red"}] if case == "nightly_red" else [])
            issue_obj = {
                "number": 10108, "id": 910108, "state": "open", "title": "Tracker or partially compacted",
                "body": "Body", "labels": lbls, "assignees": [], "comments": 7,
                "sub_issues_summary": {"total": 0, "completed": 0},
                "user": {"login": "ianzepp"}, "author_association": "OWNER",
            }
            comments = [
                {"user": {"login": "shipyard-bot[bot]"}, "author_association": "NONE",
                 "created_at": f"2026-12-04T10:0{i}:00Z",
                 "body": "<!-- compacted-into: #10251 -->\n**Compaction partially complete:**" if i == 6 else f"Comment {i}"}
                for i in range(7)
            ]

            def fake_gh(*args, check=True, inp=None):
                calls.append(args)
                if args == ("api", "repos/example/app"):
                    return json.dumps({"private": True})
                if args == ("api", "repos/example/app/issues/10108"):
                    return json.dumps(issue_obj)
                if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                    return json.dumps([[]])
                if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/comments"):
                    return json.dumps([comments])
                return "{}"

            with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
                 mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
                 mock.patch.object(self.mod.subprocess, "run") as run_mock:
                rc = self.mod.main()

            self.assertEqual(rc, 0, case)
            run_mock.assert_not_called()
            self.assertFalse(any("-X" in a and "DELETE" in a for a in calls), case)

    def test_main_composes_compact_overlay_and_workflow_receipt_guards(self):
        issue_obj = {
            "number": 10108, "id": 910108, "state": "open", "title": "Compact overlay test",
            "body": "Body", "labels": [{"name": "needs:compact"}], "assignees": [],
            "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }
        seen_prompt = []

        def fake_gh(*args, check=True, inp=None):
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10108"):
                return json.dumps(issue_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/comments"):
                return json.dumps([[]])
            if args == ("api", "repos/example/app/issues/10108/parent"):
                return ""
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocked_by"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10108/dependencies/blocking"):
                return json.dumps([[]])
            if args[0] == "api" and "pulls?state=all" in args[1]:
                return json.dumps([])
            if args[:4] == ("api", "repos/example/app/issues", "-X", "POST"):
                return json.dumps({"number": 10270, "id": 910270})
            return "{}"

        def fake_run(cmd, **kw):
            seen_prompt.append(Path(cmd[-3]).read_text())
            Path(cmd[-1]).write_text(json.dumps({
                "structured_output": {"title": "Clean compacted replacement", "body": "x" * 250},
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="b8a6eb0981\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run), \
             mock.patch.object(self.mod.prompts, "compose_role_overlay", return_value="REPO COMPACT OVERLAY") as overlay:
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        overlay.assert_called_once_with("compact")
        self.assertEqual(len(seen_prompt), 1)
        self.assertIn("REPO COMPACT OVERLAY", seen_prompt[0])
        self.assertIn(".github/workflows/*", seen_prompt[0])
        self.assertIn("execution receipts", seen_prompt[0])


if __name__ == "__main__":
    unittest.main()
