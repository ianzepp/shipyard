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
    os.environ.setdefault("ISSUE", "10115")
    os.environ.setdefault("RUN_ID", "99999")
    os.environ.setdefault("RUN_URL", "https://github.com/example/app/actions/runs/99999")
    loader = importlib.machinery.SourceFileLoader("run_status_reject_mod", str(HERE / "run-status-reject"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class RunStatusRejectTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.mod.REPO = "example/app"
        self.mod.ISSUE = 10115
        self.mod.ACTOR = "shipyard-bot[bot]"
        self.mod.EVENT_NAME = "issues"
        self.mod.RUN_ID = "99999"
        self.mod.RUN_URL = "https://github.com/example/app/actions/runs/99999"
        self.mod.ORG_TOOLS = HERE.parent
        self.mod.TRUSTED_BOTS = {"github-actions[bot]", "shipyard-bot[bot]"}
        self.mod._PERM_CACHE.clear()

    def test_schema_is_valid_json(self):
        schema = json.loads((HERE / "schema.json").read_text())
        self.assertEqual(set(schema["required"]), {"outcome", "escalate_tier", "summary", "guidance", "illegal_done_when"})

    def test_reject_prompt_with_and_without_repo_addendum(self):
        import tempfile
        issue = {
            'number': 10115, 'state': 'open', 'title': 'Test',
            'body': '### Done when\n- Verify work.\n',
            'labels': [{'name': 'status:reject'}],
            'user': {'login': 'owner'}, 'author_association': 'OWNER',
        }
        def gh(*args, **kwargs):
            if args == ('api', 'repos/example/app'):
                return json.dumps({'private': True})
            if args == ('api', 'repos/example/app/issues/10115'):
                return json.dumps(issue)
            if '--slurp' in args:
                return json.dumps([[]])
            return '{}'
        for addendum in ('', 'Reject repository guidance'):
            with self.subTest(addendum=addendum), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                if addendum:
                    cfg = root / '.github/shipyard/config.toml'
                    cfg.parent.mkdir(parents=True)
                    cfg.write_text('[prompts]\nreject = "Reject repository guidance"\n')
                captured = []
                def run(cmd, **kwargs):
                    if 'issue-thread' in str(cmd[1]):
                        return mock.Mock(returncode=0, stdout='# Issue', stderr='')
                    captured.append(Path(cmd[-3]).read_text())
                    Path(cmd[-1]).write_text(json.dumps({'structured_output': {
                        'outcome': 'blocked', 'escalate_tier': 'none', 'summary': 'Blocked',
                        'guidance': '', 'illegal_done_when': []}}))
                    return mock.Mock(returncode=0, stdout='', stderr='')
                with mock.patch.object(self.mod, 'flow_enabled', return_value=True), \
                     mock.patch.object(self.mod, 'gh', side_effect=gh), \
                     mock.patch.object(self.mod.prompts.config, 'find_repo_root', return_value=root), \
                     mock.patch.object(self.mod.subprocess, 'check_output', return_value='abc'), \
                     mock.patch.object(self.mod.subprocess, 'run', side_effect=run):
                    self.assertEqual(self.mod.main(), 0)
                prompt = captured[0]
                self.assertIn('actual capabilities and configured restrictions', prompt)
                self.assertIn('approved verification can occur after merge', prompt)
                self.assertNotIn('cargo', prompt.lower())
                self.assertEqual(prompt.count('Reject repository guidance'), int(bool(addendum)))
        line = json.loads((HERE / 'schema.json').read_text())['properties']['illegal_done_when']['items']['properties']['line']['description']
        self.assertIn('configured restrictions', line)
        self.assertNotIn('cargo', line.lower())

    def test_repeat_rejection_after_prior_review_escalates_mechanically_to_needs_human(self):
        calls = []
        issue_obj = {
            "number": 10115, "state": "open", "title": "Test issue",
            "body": "### Done when\n- Do work.\n",
            "labels": [{"name": "status:reject"}, {"name": "status:auto"}],
            "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }
        comments = [
            {"user": {"login": "shipyard-bot[bot]"}, "author_association": "NONE",
             "created_at": "2026-12-05T01:00:00Z", "body": "<!-- reject-review run:111 outcome:pick -->\nRetry."},
            {"user": {"login": "shipyard-bot[bot]"}, "author_association": "NONE",
             "created_at": "2026-12-05T01:30:00Z", "body": "<!-- agent-rejected -->\n**Rejected by agent:** still cannot."},
        ]

        def fake_gh(*args, check=True, inp=None):
            calls.append((args, inp))
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10115"):
                return json.dumps(issue_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10115/comments"):
                return json.dumps([comments])
            return "{}"

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "run") as run_mock:
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        run_mock.assert_not_called()
        self.assertTrue(any("labels[]=needs:cto" in a for a, _ in calls))
        self.assertFalse(any("labels[]=needs:human" in a for a, _ in calls))
        self.assertTrue(any("-X" in a and "DELETE" in a and "status%3Areject" in a[-1] for a, _ in calls))

    def test_pick_outcome_scrubs_illegal_done_when_escalates_tier_and_comments_before_labels(self):
        calls = []
        issue_obj = {
            "number": 10115, "state": "open", "title": "Expose KIR docs",
            "body": (
                "Context.\n\n"
                "### Done when\n\n"
                "- Run `cargo test -p faber --test emit_kir` and pass.\n"
                "- Unit test in `radix-kir-oracle` verifies decoded fixtures.\n"
            ),
            "labels": [{"name": "status:reject"}, {"name": "agent:t2"}],
            "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }

        def fake_gh(*args, check=True, inp=None):
            calls.append((args, inp))
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10115"):
                return json.dumps(issue_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10115/comments"):
                return json.dumps([[]])
            return "{}"

        def fake_run(cmd, **kw):
            if "issue-thread" in str(cmd[1]):
                return mock.Mock(returncode=0, stdout="# Issue #10115\n", stderr="")
            Path(cmd[-1]).write_text(json.dumps({
                "structured_output": {
                    "outcome": "pick",
                    "escalate_tier": "t1",
                    "summary": "t2 punted on `device_kernels.rs` because of the prohibited `faber` test item.",
                    "guidance": "- Update `device_kernels.rs` and run `cargo test -p radix-kir-oracle`.",
                    "illegal_done_when": [{
                        "line": "- Run `cargo test -p faber --test emit_kir` and pass.",
                        "reason": "prohibited: building/testing faber in agent lane",
                        "replacement": "",
                    }],
                }
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="abcdef1234\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        patch_idx = next(i for i, (a, _) in enumerate(calls) if a[:3] == ("api", "-X", "PATCH") and "issues/10115" in a[3])
        patched = json.loads(calls[patch_idx][1])
        self.assertNotIn("cargo test -p faber", patched["body"])
        self.assertIn("radix-kir-oracle", patched["body"])
        comment_idx = next(i for i, (a, _) in enumerate(calls) if a[:2] == ("api", "repos/example/app/issues/10115/comments"))
        pick_idx = next(i for i, (a, _) in enumerate(calls) if "labels[]=status:pick" in a)
        self.assertLess(comment_idx, pick_idx)
        self.assertTrue(any("labels[]=agent:t1" in a for a, _ in calls))
        self.assertTrue(any("-X" in a and "DELETE" in a and "agent%3At2" in a[-1] for a, _ in calls))

    def test_emptied_done_when_on_pick_reroutes_to_plan(self):
        calls = []
        issue_obj = {
            "number": 10115, "state": "open", "title": "Only illegal done-when",
            "body": "### Done when\n- Run `cargo test -p faber --test emit_kir` and pass.\n",
            "labels": [{"name": "status:reject"}],
            "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }

        def fake_gh(*args, check=True, inp=None):
            calls.append((args, inp))
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10115"):
                return json.dumps(issue_obj)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10115/comments"):
                return json.dumps([[]])
            return "{}"

        def fake_run(cmd, **kw):
            if "issue-thread" in str(cmd[1]):
                return mock.Mock(returncode=0, stdout="# Issue #10115\n", stderr="")
            Path(cmd[-1]).write_text(json.dumps({
                "structured_output": {
                    "outcome": "pick",
                    "escalate_tier": "none",
                    "summary": "Removed illegal Done-when item.",
                    "guidance": "",
                    "illegal_done_when": [{
                        "line": "- Run `cargo test -p faber --test emit_kir` and pass.",
                        "reason": "prohibited",
                        "replacement": "",
                    }],
                }
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="abcdef1234\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        self.assertTrue(any("labels[]=status:plan" in a for a, _ in calls))
        self.assertFalse(any("labels[]=status:pick" in a for a, _ in calls))

    def test_guards_unruled_language_and_close_with_open_subs(self):
        unruled = {"labels": [{"name": "language"}], "sub_issues_summary": {"total": 0, "completed": 0}}
        self.assertEqual(self.mod.resolve_disposition(unruled, "pick"), "needs-human")
        self.assertEqual(self.mod.resolve_disposition(unruled, "ready"), "needs-human")

        with_subs = {"labels": [], "sub_issues_summary": {"total": 2, "completed": 1}}
        self.assertEqual(self.mod.resolve_disposition(with_subs, "close-completed"), "needs-human")
        self.assertEqual(self.mod.resolve_disposition(with_subs, "pick"), "blocked")

    def test_public_repo_trust_gates_actor_and_author(self):
        # 1) Untrusted actor on public repo skips with zero writes.
        calls = []
        self.mod.ACTOR = "random-outsider"

        def fake_gh_actor(*args, check=True, inp=None):
            calls.append(args)
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": False})
            if "collaborators/random-outsider/permission" in args[-1]:
                return json.dumps({"permission": "none"})
            return "{}"

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh_actor), \
             mock.patch.object(self.mod.subprocess, "run") as run_mock:
            rc = self.mod.main()
        self.assertEqual(rc, 0)
        run_mock.assert_not_called()
        self.assertFalse(any("DELETE" in a or "POST" in a or "PATCH" in a for a in calls))

        # 2) Trusted actor but untrusted issue author on public repo deletes status:reject and skips.
        calls.clear()
        self.mod._PERM_CACHE.clear()
        self.mod.ACTOR = "shipyard-bot[bot]"
        untrusted_issue = {
            "number": 10115, "state": "open", "title": "Untrusted",
            "body": "hi", "labels": [{"name": "status:reject"}],
            "assignees": [], "user": {"login": "outsider"}, "author_association": "NONE",
        }

        def fake_gh_author(*args, check=True, inp=None):
            calls.append(args)
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": False})
            if args == ("api", "repos/example/app/issues/10115"):
                return json.dumps(untrusted_issue)
            if "collaborators/outsider/permission" in args[-1]:
                return json.dumps({"permission": "read"})
            return "{}"

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh_author), \
             mock.patch.object(self.mod.subprocess, "run") as run_mock:
            rc = self.mod.main()
        self.assertEqual(rc, 0)
        run_mock.assert_not_called()
        self.assertTrue(any("-X" in a and "DELETE" in a and "status%3Areject" in a[-1] for a in calls))

    def test_assigned_issue_guards_entry_and_mid_run(self):
        # 1) Entry skip on assigned needs:human issue makes zero writes.
        calls = []
        assigned_issue = {
            "number": 10115, "state": "open", "title": "Human owned",
            "body": "body", "labels": [{"name": "status:reject"}, {"name": "needs:human"}],
            "assignees": [{"login": "ianzepp"}],
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }

        def fake_gh_entry(*args, check=True, inp=None):
            calls.append(args)
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10115"):
                return json.dumps(assigned_issue)
            return "{}"

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh_entry), \
             mock.patch.object(self.mod.subprocess, "run") as run_mock:
            rc = self.mod.main()
        self.assertEqual(rc, 0)
        run_mock.assert_not_called()
        self.assertFalse(any("DELETE" in a or "labels[]" in " ".join(a) for a in calls))

        # 2) Mid-run assignment aborts post-LLM without posting or mutating labels.
        calls.clear()
        issue_reads = [0]
        unassigned = dict(assigned_issue, assignees=[])

        def fake_gh_mid(*args, check=True, inp=None):
            calls.append(args)
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10115"):
                issue_reads[0] += 1
                return json.dumps(unassigned if issue_reads[0] == 1 else assigned_issue)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10115/comments"):
                return json.dumps([[]])
            return "{}"

        def fake_run(cmd, **kw):
            if "issue-thread" in str(cmd[1]):
                return mock.Mock(returncode=0, stdout="# Issue\n", stderr="")
            Path(cmd[-1]).write_text(json.dumps({
                "structured_output": {
                    "outcome": "pick", "escalate_tier": "none",
                    "summary": "Can retry.", "guidance": "", "illegal_done_when": [],
                }
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh_mid), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="abcdef1234\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
            rc = self.mod.main()
        self.assertEqual(rc, 0)
        self.assertFalse(any("DELETE" in a or "comments" == a[1].split("/")[-1] and len(a) > 2 for a in calls))
        self.assertFalse(any("labels" in a[-1] for a in calls if "-f" in a))

    def test_has_open_blocking_deps_paginated_and_fail_closed(self):
        # Open blocker on page 2 returns True and prevents close-*
        paginated = [[{"state": "closed"}], [{"state": "open"}]]
        with mock.patch.object(self.mod, "gh_json", return_value=paginated):
            self.assertTrue(self.mod.has_open_blocking_deps())
            iss = {"labels": [], "sub_issues_summary": {"total": 0, "completed": 0}}
            self.assertEqual(self.mod.resolve_disposition(iss, "close-not-planned"), "needs-human")

        # API error (None) fails closed
        with mock.patch.object(self.mod, "gh_json", return_value=None):
            self.assertTrue(self.mod.has_open_blocking_deps())

        # All closed across pages returns False
        with mock.patch.object(self.mod, "gh_json", return_value=[[{"state": "closed"}], []]):
            self.assertFalse(self.mod.has_open_blocking_deps())

    def test_apply_escalation_no_downgrade_caps_at_t1_and_strips_arbitrary_agent_labels(self):
        schema = json.loads((HERE / "schema.json").read_text())
        self.assertEqual(schema["properties"]["escalate_tier"]["enum"], ["none", "t1"])

        # Never downgrade agent:t0 -> agent:t1
        existing_t0 = {"status:reject", "agent:t0"}
        with mock.patch.object(self.mod, "gh") as gh_mock:
            self.assertIsNone(self.mod.apply_escalation("t1", existing_t0))
            self.assertIsNone(self.mod.apply_escalation("t0", existing_t0))
        gh_mock.assert_not_called()
        self.assertIn("agent:t0", existing_t0)

        # Clamps t0 request to agent:t1 (independent of priority; agent:t0 requires operator or needs:cto)
        calls = []
        existing_p1 = {"status:reject", "priority:p1", "agent:t2"}
        with mock.patch.object(self.mod, "gh", side_effect=lambda *a, **kw: (calls.append(a), "{}")[1]):
            res = self.mod.apply_escalation("t0", existing_p1)
        self.assertEqual(res, "agent:t1")
        self.assertIn("agent:t1", existing_p1)
        self.assertNotIn("agent:t0", existing_p1)
        self.assertFalse(any("labels[]=agent:t0" in a for a in calls))

        # Already at agent:t1 is a no-op (never escalates to agent:t0)
        with mock.patch.object(self.mod, "gh") as gh_mock:
            self.assertIsNone(self.mod.apply_escalation("t0", {"status:reject", "agent:t1"}))
            self.assertIsNone(self.mod.apply_escalation("t1", {"status:reject", "agent:t1"}))
        gh_mock.assert_not_called()

        # Escalating to t1 strips arbitrary agent:* labels (e.g. agent:custom-foo)
        calls = []
        existing_custom = {"status:reject", "agent:custom-foo", "agent:t2"}
        with mock.patch.object(self.mod, "gh", side_effect=lambda *a, **kw: (calls.append(a), "{}")[1]):
            res = self.mod.apply_escalation("t1", existing_custom)
        self.assertEqual(res, "agent:t1")
        self.assertIn("agent:t1", existing_custom)
        self.assertNotIn("agent:custom-foo", existing_custom)
        self.assertNotIn("agent:t2", existing_custom)
        self.assertTrue(any("DELETE" in a and "agent%3Acustom-foo" in a[-1] for a in calls))
        self.assertTrue(any("labels[]=agent:t1" in a for a in calls))

    def test_human_disposition_routes_by_authority_history(self):
        issue = {"labels": [{"name": "status:reject"}, {"name": "status:auto"}]}
        for prior in (False, True):
            with self.subTest(prior=prior), mock.patch.object(self.mod, "gh", return_value="{}") as gh:
                self.mod.apply_disposition(issue, "needs-human", "none", resolved=True, prior_authority=prior)
                calls = str(gh.call_args_list)
                self.assertNotIn("labels[]=needs:human", calls)
                self.assertIn("labels[]=status:parked" if prior else "labels[]=needs:cto", calls)
                self.assertEqual("post-authority-park" in calls, prior)
        self.assertTrue(self.mod.has_prior_authority([{"body": "<!-- judge-verdict -->"}]))
        self.assertFalse(self.mod.has_prior_authority([{"body": "<!-- reject-review -->"}]))

    def test_apply_disposition_ready_blocked_and_close_variants(self):
        # ready without auto/p1 adds status:ready and drops status:reject
        calls = []
        with mock.patch.object(self.mod, "gh", side_effect=lambda *a, **kw: (calls.append(a), "{}")[1]):
            iss = {"labels": [{"name": "status:reject"}], "sub_issues_summary": {"total": 0, "completed": 0}}
            self.assertEqual(self.mod.apply_disposition(iss, "ready", "none", resolved=True), "ready")
        self.assertTrue(any("labels[]=status:ready" in a for a in calls))
        self.assertTrue(any("DELETE" in a and "status%3Areject" in a[-1] for a in calls))

        # ready with priority:p1 removes status:reject and triggers status:ready
        calls.clear()
        with mock.patch.object(self.mod, "gh", side_effect=lambda *a, **kw: (calls.append(a), "{}")[1]):
            iss = {"labels": [{"name": "status:reject"}, {"name": "status:ready"}, {"name": "priority:p1"}],
                   "sub_issues_summary": {"total": 0, "completed": 0}}
            self.assertEqual(self.mod.apply_disposition(iss, "ready", "t1", resolved=True), "ready")
        del_idx = next(i for i, a in enumerate(calls) if "DELETE" in a and "status%3Aready" in a[-1])
        add_idx = next(i for i, a in enumerate(calls) if "labels[]=status:ready" in a)
        self.assertLess(del_idx, add_idx)
        self.assertTrue(any("labels[]=agent:t1" in a for a in calls))

        # blocked drops stale labels including status:reject and adds status:parked
        calls.clear()
        with mock.patch.object(self.mod, "gh", side_effect=lambda *a, **kw: (calls.append(a), "{}")[1]):
            iss = {"labels": [{"name": "status:reject"}, {"name": "status:pick"}, {"name": "status:auto"}],
                   "sub_issues_summary": {"total": 0, "completed": 0}}
            self.assertEqual(self.mod.apply_disposition(iss, "blocked", "none", resolved=True), "blocked")
        del_reject = next(i for i, a in enumerate(calls) if "DELETE" in a and "status%3Areject" in a[-1])
        add_parked = next(i for i, a in enumerate(calls) if "labels[]=status:parked" in a)
        self.assertLess(del_reject, add_parked)

        # close-completed and close-not-planned PATCH state_reason and remove status:reject
        for outcome, expected_reason in (("close-completed", "completed"), ("close-not-planned", "not_planned")):
            calls.clear()
            with mock.patch.object(self.mod, "gh", side_effect=lambda *a, **kw: (calls.append(a), "{}")[1]):
                iss = {"labels": [{"name": "status:reject"}, {"name": "status:pick"}],
                       "sub_issues_summary": {"total": 0, "completed": 0}}
                self.assertEqual(self.mod.apply_disposition(iss, outcome, "none", resolved=True), outcome)
            self.assertTrue(any("PATCH" in a and f"state_reason={expected_reason}" in a for a in calls))
            self.assertTrue(any("DELETE" in a and "status%3Areject" in a[-1] for a in calls))

    def test_post_llm_race_aborts_and_invalid_output_posts_infra_failure(self):
        base_issue = {
            "number": 10115, "state": "open", "title": "Race test",
            "body": "### Done when\n- Do work.\n",
            "labels": [{"name": "status:reject"}],
            "assignees": [], "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "ianzepp"}, "author_association": "OWNER",
        }

        def valid_run(cmd, **kw):
            if "issue-thread" in str(cmd[1]):
                return mock.Mock(returncode=0, stdout="# Issue\n", stderr="")
            Path(cmd[-1]).write_text(json.dumps({
                "structured_output": {
                    "outcome": "pick", "escalate_tier": "none",
                    "summary": "Valid.", "guidance": "", "illegal_done_when": [],
                }
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        # Race variants: (1) closed, (2) status:reject removed, (3) open PR appeared
        for mode in ("closed", "label_removed", "open_pr"):
            calls = []
            issue_reads = [0]
            pr_reads = [0]

            def fake_gh(*args, check=True, inp=None):
                calls.append(args)
                if args == ("api", "repos/example/app"):
                    return json.dumps({"private": True})
                if args == ("api", "repos/example/app/issues/10115"):
                    issue_reads[0] += 1
                    if issue_reads[0] == 1:
                        return json.dumps(base_issue)
                    if mode == "closed":
                        return json.dumps(dict(base_issue, state="closed"))
                    if mode == "label_removed":
                        return json.dumps(dict(base_issue, labels=[]))
                    return json.dumps(base_issue)
                if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                    pr_reads[0] += 1
                    if mode == "open_pr" and pr_reads[0] >= 2:
                        return json.dumps([[{"head": {"ref": "agent/issue-10115", "repo": {"full_name": "example/app"}}}]])
                    return json.dumps([[]])
                if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10115/comments"):
                    return json.dumps([[]])
                return "{}"

            with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
                 mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
                 mock.patch.object(self.mod.subprocess, "check_output", return_value="abcdef1234\n"), \
                 mock.patch.object(self.mod.subprocess, "run", side_effect=valid_run):
                rc = self.mod.main()
            self.assertEqual(rc, 0, f"mode={mode}")
            self.assertFalse(any("DELETE" in a or ("-f" in a and "comments" in a[1]) for a in calls), f"mode={mode}")

        # Invalid LLM output posts infra failure comment and returns 2
        calls = []

        def fake_gh_bad(*args, check=True, inp=None):
            calls.append(args)
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10115"):
                return json.dumps(base_issue)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10115/comments"):
                return json.dumps([[]])
            return "{}"

        def bad_run(cmd, **kw):
            if "issue-thread" in str(cmd[1]):
                return mock.Mock(returncode=0, stdout="# Issue\n", stderr="")
            Path(cmd[-1]).write_text("{not-json")
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh_bad), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="abcdef1234\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=bad_run):
            rc = self.mod.main()
        self.assertEqual(rc, 2)
        self.assertTrue(any("<!-- reject-review-failed run:99999 attempts:1 -->" in " ".join(a) for a in calls))

    def test_repeat_rejection_ordering_prefix_and_failed_marker_ignored(self):
        # 1) Same-second comments use id tie-breaker; prefix match supports metadata inside comment marker
        same_sec_repeat = [
            {"id": 100, "created_at": "2026-12-05T01:00:00Z", "body": "<!-- reject-review run:1 outcome:pick -->\nRetry."},
            {"id": 101, "created_at": "2026-12-05T01:00:00Z", "body": "<!-- agent-rejected run:2 -->\nCannot do."},
        ]
        self.assertTrue(self.mod.has_repeat_rejection_after_review(same_sec_repeat))

        # 2) Same-second with rejection BEFORE review is NOT a repeat
        same_sec_first = [
            {"id": 100, "created_at": "2026-12-05T01:00:00Z", "body": "<!-- agent-rejected run:1 -->\nCannot do."},
            {"id": 101, "created_at": "2026-12-05T01:00:00Z", "body": "<!-- reject-review run:2 outcome:pick -->\nRetry."},
        ]
        self.assertFalse(self.mod.has_repeat_rejection_after_review(same_sec_first))

        # 3) Infra failure marker does NOT count as a prior review
        infra_only = [
            {"id": 100, "created_at": "2026-12-05T01:00:00Z", "body": "<!-- reject-review-failed run:1 -->\nInfra."},
            {"id": 101, "created_at": "2026-12-05T01:05:00Z", "body": "<!-- agent-rejected -->\nCannot do."},
        ]
        self.assertFalse(self.mod.has_repeat_rejection_after_review(infra_only))

        # 4) Untrusted comment filtered before has_repeat_rejection_after_review in main()
        untrusted_comment = {
            "id": 200, "created_at": "2026-12-05T01:10:00Z",
            "user": {"login": "outsider"}, "author_association": "NONE",
            "body": "<!-- agent-rejected -->\nSpoofed.",
        }
        with mock.patch.object(self.mod, "gh_json", return_value={"permission": "none"}):
            self.assertFalse(self.mod.is_trusted(untrusted_comment))

        # 5) First rejection after a fresh CTO decision does NOT mechanically short-circuit;
        # a second rejection after a post-CTO reject-review DOES short-circuit.
        first_post_cto = [
            {"id": 100, "created_at": "2026-12-05T01:00:00Z", "body": "<!-- reject-review run:1 outcome:pick -->\nRetry."},
            {"id": 101, "created_at": "2026-12-05T01:10:00Z", "body": "<!-- agent-rejected run:2 -->\nFolded."},
            {"id": 102, "created_at": "2026-12-05T01:15:00Z", "body": "<!-- cto-opinion -->\nFull spec.\n<!-- cto-outcome: ready -->"},
            {"id": 103, "created_at": "2026-12-05T01:25:00Z", "body": "<!-- agent-rejected run:3 -->\nFolded again."},
        ]
        self.assertFalse(self.mod.has_repeat_rejection_after_review(first_post_cto))

        second_post_cto = first_post_cto + [
            {"id": 104, "created_at": "2026-12-05T01:30:00Z", "body": "<!-- reject-review run:4 outcome:pick -->\nRetry Stage 1."},
            {"id": 105, "created_at": "2026-12-05T01:40:00Z", "body": "<!-- agent-rejected run:5 -->\nStill stuck."},
        ]
        self.assertTrue(self.mod.has_repeat_rejection_after_review(second_post_cto))

        # 6) Quoting `<!-- cto-outcome:` inside a reject-review or agent-rejected comment
        # must NOT forge authority or reset the repeat-rejection guard.
        quoted_marker = [
            {"id": 100, "created_at": "2026-12-05T01:00:00Z", "body": "<!-- reject-review run:1 outcome:pick -->\nSaw no <!-- cto-outcome: ready --> yet."},
            {"id": 101, "created_at": "2026-12-05T01:10:00Z", "body": "<!-- agent-rejected run:2 -->\nQuoted <!-- cto-outcome: ready --> in log."},
        ]
        self.assertFalse(self.mod.has_prior_authority(quoted_marker))
        self.assertTrue(self.mod.has_repeat_rejection_after_review(quoted_marker))

    def test_first_post_cto_rejection_runs_llm_with_authority_note_instead_of_auto_parking(self):
        issue = {
            "number": 10115, "state": "open", "title": "Post-CTO test",
            "body": "### Done when\n- Implement Stage 1.\n",
            "labels": [{"name": "status:reject"}],
            "sub_issues_summary": {"total": 0, "completed": 0},
            "user": {"login": "owner"}, "author_association": "OWNER",
        }
        comments = [
            {"id": 10, "created_at": "2026-12-05T01:00:00Z", "user": {"login": "shipyard-bot[bot]"},
             "author_association": "NONE", "body": "<!-- cto-opinion -->\nSpec.\n<!-- cto-outcome: ready -->"},
            {"id": 11, "created_at": "2026-12-05T01:10:00Z", "user": {"login": "shipyard-bot[bot]"},
             "author_association": "NONE", "body": "<!-- agent-rejected run:1 -->\nFolded."},
        ]
        calls = []
        captured_prompts = []

        def fake_gh(*args, check=True, inp=None):
            calls.append(args)
            if args == ("api", "repos/example/app"):
                return json.dumps({"private": True})
            if args == ("api", "repos/example/app/issues/10115"):
                return json.dumps(issue)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10115/comments"):
                return json.dumps([comments])
            if "--slurp" in args:
                return json.dumps([[]])
            return "{}"

        def fake_run(cmd, **kw):
            if "issue-thread" in str(cmd[1]):
                return mock.Mock(returncode=0, stdout="# Issue\n", stderr="")
            captured_prompts.append(Path(cmd[-3]).read_text())
            Path(cmd[-1]).write_text(json.dumps({
                "structured_output": {
                    "outcome": "pick", "escalate_tier": "none",
                    "summary": "Worker folded without citing a conflict with the CTO spec.",
                    "guidance": "Implement Stage 1 from the CTO decision.",
                    "illegal_done_when": [],
                }
            }))
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh", side_effect=fake_gh), \
             mock.patch.object(self.mod.subprocess, "check_output", return_value="abc1234\n"), \
             mock.patch.object(self.mod.subprocess, "run", side_effect=fake_run):
            rc = self.mod.main()

        self.assertEqual(rc, 0)
        self.assertEqual(len(captured_prompts), 1)
        self.assertIn("Post-CTO/Judge review", captured_prompts[0])
        self.assertTrue(any("labels[]=status:pick" in a for a in calls))
        self.assertFalse(any("post-authority-park" in " ".join(a) for a in calls))

    def test_status_claimed_routes_no_change_open_to_status_reject(self):
        loader = importlib.machinery.SourceFileLoader(
            "run_status_claimed_mod", str(HERE.parent / "claimed" / "run-status-claimed")
        )
        spec = importlib.util.spec_from_loader(loader.name, loader)
        claimed = importlib.util.module_from_spec(spec)
        loader.exec_module(claimed)
        claimed.REPO = "example/app"
        claimed.ISSUE = 10115
        claimed.RUN_ID = "77777"
        claimed.RUN_URL = "https://github.com/example/app/actions/runs/77777"
        claimed.TRUSTED_BOTS = {"github-actions[bot]", "shipyard-bot[bot]"}
        claimed._PERM_CACHE.clear()

        calls = []
        comments = [{
            "user": {"login": "shipyard-bot[bot]"},
            "author_association": "NONE",
            "body": "<!-- agent-outcome: no-change-open run:77777 -->\n**Agent: nothing to change**",
        }]
        issue_obj = {
            "number": 10115, "state": "open", "assignees": [],
            "labels": [{"name": "status:pick"}, {"name": "status:claimed"}],
        }

        def fake_gh(*args, check=True):
            calls.append(args)
            if args == ("api", "--paginate", "--slurp", "repos/example/app/pulls?state=open&per_page=100"):
                return json.dumps([[]])
            if args == ("api", "--paginate", "--slurp", "repos/example/app/issues/10115/comments"):
                return json.dumps([comments])
            if args == ("api", "repos/example/app/actions/workflows/status-reject.yml"):
                return json.dumps({"state": "active"})
            if args == ("api", "repos/example/app/issues/10115"):
                return json.dumps(issue_obj)
            return "{}"

        with mock.patch.object(claimed, "gh", side_effect=fake_gh):
            self.assertTrue(claimed.maybe_route_rejection({"status_reject": True}))
        comment_idx = next(i for i, a in enumerate(calls) if a[:2] == ("api", "repos/example/app/issues/10115/comments") and "-f" in a)
        reject_idx = next(i for i, a in enumerate(calls) if "labels[]=status:reject" in a)
        self.assertLess(comment_idx, reject_idx)
        self.assertTrue(any("DELETE" in a and "status%3Apick" in a[-1] for a in calls))
        self.assertTrue(any("DELETE" in a and "status%3Aclaimed" in a[-1] for a in calls))

        # Skips cleanly when status-reject.yml is not active on the repo
        calls.clear()
        with mock.patch.object(claimed, "gh", side_effect=lambda *a, check=True: (
            json.dumps([[]]) if "pulls?" in a[-1]
            else json.dumps([comments]) if "/comments" in a[-1]
            else "" if "status-reject.yml" in a[-1]
            else "{}"
        )):
            self.assertFalse(claimed.maybe_route_rejection({"status_reject": True}))

    def test_circuit_breaker_fast_fails_before_llm(self):
        issue = {
            "number": 10115,
            "state": "open",
            "labels": [{"name": "status:reject"}],
            "assignees": [],
            "author_association": "OWNER",
            "user": {"login": "owner"},
        }
        pick_events = [
            {"event": "labeled", "label": {"name": "status:pick"}, "created_at": f"2026-12-01T0{i}:00:00Z"}
            for i in range(4)
        ]
        added = []
        removed = []
        posted = []
        def gh_json(*args, **kwargs):
            path = args[-1]
            if path == "repos/example/app":
                return {"private": True}
            if "/comments" in path:
                return [[]]
            if "/events?" in path:
                return [pick_events]
            return issue
        with mock.patch.object(self.mod, "flow_enabled", return_value=True), \
             mock.patch.object(self.mod, "gh_json", side_effect=gh_json), \
             mock.patch.object(self.mod, "has_open_pr", return_value=False), \
             mock.patch.object(self.mod, "add_labels", side_effect=lambda lbs, ex: (added.extend(lbs), ex.update(lbs))), \
             mock.patch.object(self.mod, "remove_labels", side_effect=lambda lbs, ex: removed.extend(lbs)), \
             mock.patch.object(self.mod, "gh", side_effect=lambda *a, **k: (posted.append(a), "")[1]), \
             mock.patch.object(self.mod.subprocess, "run") as run:
            self.assertEqual(self.mod.main(), 0)
            run.assert_not_called()
        self.assertEqual(added, ["status:parked", "needs:human"])
        self.assertIn("status:reject", removed)
        self.assertTrue(any(any("<!-- circuit-breaker" in x for x in c) for c in posted))


if __name__ == "__main__":
    unittest.main()
