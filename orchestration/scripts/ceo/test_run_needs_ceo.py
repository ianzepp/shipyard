"""Unit tests for scripts/ceo/run-needs-ceo proactive process-fixing logic and guardrails."""
import importlib.machinery
import importlib.util
import unittest
import os
import tempfile
from pathlib import Path
from unittest import mock

SCRIPT_PATH = Path(__file__).resolve().parent / "run-needs-ceo"


def _load_ceo():
    loader = importlib.machinery.SourceFileLoader("run_needs_ceo_mod", str(SCRIPT_PATH))
    spec = importlib.util.spec_from_loader("run_needs_ceo_mod", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


os.environ["SHIPYARD_ORG_CONFIG_DIR"] = tempfile.gettempdir()
ceo = _load_ceo()


def _issue(num: int, labels: list[str], *, blocked_by: int = 0, sub_total: int = 0, sub_done: int = 0,
           state: str = "open", title: str = "", body: str = "", assignees: list[str] | None = None,
           updated_at: str = "2026-12-05T10:00:00Z") -> dict:
    return {
        "id": 10000 + num,
        "number": num,
        "title": title or f"Issue {num}",
        "body": body,
        "state": state,
        "updated_at": updated_at,
        "labels": [{"name": lb} for lb in labels],
        "assignees": [{"login": a} for a in (assignees or [])],
        "issue_dependencies_summary": {"blocked_by": blocked_by, "blocking": 0},
        "sub_issues_summary": {"total": sub_total, "completed": sub_done},
        "author_association": "MEMBER",
        "comments": 2,
    }


def _base_state(by_num: dict[int, dict], **overrides) -> dict:
    state = {
        "is_public": False,
        "timer_triggered": True,
        "force": False,
        "flows": {"status_pick": True, "triage": True, "needs_ceo": True},
        "telemetry": {"quota_holds": []},
        "metrics": {
            "total_open_issues": len(by_num),
            "unblocked_pick": 5,
            "blocked_pick": 0,
            "actionable_ready": 10,
            "blocked_ready": 0,
            "open_agent_prs": 5,
            "stuck_agent_prs": 0,
            "stale_claimed": 0,
            "stalled_triage": 0,
            "done_parents": 0,
            "legacy_parked_no_human": 0,
            "unlabeled_leaf": 0,
            "assigned_no_human": 0,
            "unpicked_p0": 0,
            "special_epics": 0,
            "special_actionable": 0,
            "needs_human": 0,
            "unruled_language": 0,
            "active_triage_labels": 0,
            "active_runs_by_workflow": {},
            "stage_counts": {},
        },
        "by_num": by_num,
        "busy_issues": set(),
        "pr_by_issue": {},
        "special_epics": [],
        "special_issue_nums": set(),
        "stuck_agent_prs": [],
        "unblocked_pick": [],
        "blocked_pick": [],
        "actionable_ready": [],
        "blocked_ready": [],
        "stale_claimed": [],
        "stalled_triage": [],
        "done_parents": [],
        "audited_done_parents": set(),
        "legacy_parked_no_human": [],
        "unlabeled_leaf": [],
        "assigned_no_human": [],
        "unpicked_p0": [],
    }
    state.update(overrides)
    return state


class ConfiguredTriggerTests(unittest.TestCase):
    def test_trigger_routing_not_protected_by_repo_skip_labels(self):
        with tempfile.TemporaryDirectory() as td:
            config = Path(td) / 'config.toml'
            config.write_text('[repo]\nskip_labels = ["needs:cto", "needs:judge", "custom-protected"]\n')
            with mock.patch.dict(os.environ, {'SHIPYARD_CONFIG': str(config), 'SHIPYARD_ORG_CONFIG_DIR': td}):
                configured_ceo = _load_ceo()
            state = _base_state({1: _issue(1, []), 2: _issue(2, []), 3: _issue(3, [])})
            plan = {'label_ops': [
                {'issue': 1, 'add': ['needs:cto']},
                {'issue': 2, 'add': ['needs:judge']},
                {'issue': 3, 'add': ['custom-protected']},
            ]}
            with mock.patch.object(configured_ceo, 'ISSUE', 100), \
                 mock.patch.object(configured_ceo, 'gh_json', side_effect=lambda *a, **k: state['by_num'][int(a[1].rsplit('/', 1)[1])]), \
                 mock.patch.object(configured_ceo, 'add_labels') as add:
                executed, rejected = configured_ceo.execute_plan(plan, state, dry_run=False)
            self.assertEqual(len(executed), 2)
            self.assertEqual(len(rejected), 1)
            self.assertIn('cannot add protected CEO labels', rejected[0])
            self.assertEqual([call.args[1] for call in add.call_args_list], [['needs:cto'], ['needs:judge']])


class IgnoreTests(unittest.TestCase):
    def test_ignore_is_protected_from_add_remove_and_operations(self):
        self.assertIn('status:ignore', ceo.PROTECTED_LABELS)
        self.assertIn('status:ignore', ceo.FORBIDDEN_REMOVE_LABELS)
        state = _base_state({1: _issue(1, []), 2: _issue(2, ['status:ignore', 'status:pick'])})
        plan = {'label_ops': [
            {'issue': 1, 'add': ['status:ignore']},
            {'issue': 2, 'remove': ['status:ignore'], 'comment': 'no'},
            {'issue': 1, 'remove': ['status:ignore']},
        ]}
        with mock.patch.object(ceo, 'ISSUE', 100), \
             mock.patch.object(ceo, 'gh_json', side_effect=lambda *a, **k: state['by_num'][int(a[1].rsplit('/', 1)[1])]), \
             mock.patch.object(ceo, 'gh') as gh:
            executed, rejected = ceo.execute_plan(plan, state, dry_run=False)
        self.assertFalse(executed)
        self.assertEqual(len(rejected), 3)
        self.assertTrue(any("cannot remove protected" in r for r in rejected))
        gh.assert_not_called()

    def test_pr_operations_check_ignored_suffixed_managed_branches(self):
        state = _base_state({})
        for branch in ('shipyard/issue-123-fix', 'agent/issue-123/fix'):
            for action in ('close', 'merge'):
                for linked in (_issue(123, ['status:ignore'], state='closed'), None):
                    with self.subTest(branch=branch, action=action, linked=linked):
                        pr = {'state': 'OPEN', 'isCrossRepository': False, 'headRefName': branch,
                              'headRefOid': 'abc', 'labels': [{'name': 'status:stuck'}]}
                        plan = {'pr_ops': [{'pr': 9, 'action': action, 'comment': 'comment'}]}
                        with mock.patch.object(ceo, '_fetch_pr_rest', return_value=pr), \
                             mock.patch.object(ceo, '_fetch_pr_view_resolved', return_value=pr), \
                             mock.patch.object(ceo, 'gh_json', return_value=linked) as fetch, \
                             mock.patch.object(ceo, 'gh') as write:
                            executed, rejected = ceo.execute_plan(plan, state)
                        self.assertFalse(executed)
                        self.assertIn('linked issue unavailable or ignored', rejected[0])
                        self.assertTrue(fetch.call_args.args[1].endswith('/issues/123'))
                        write.assert_not_called()

    def test_ignored_ceo_and_epic_receive_no_report(self):
        ignored = _issue(1, ['status:ignore', 'special'])
        with mock.patch.object(ceo, 'ISSUE', 1), mock.patch.object(ceo, 'gh_json', return_value=ignored), \
             mock.patch.object(ceo, 'gh') as write:
            ceo.finalize_issue('report', 'summary', existing_labels=set())
            state = _base_state({1: _issue(1, ['special'])}, special_epics=[{'epic': 1, 'nodes': []}])
            self.assertEqual(ceo.sync_special_progress_comments(state), [])
            write.assert_not_called()

    def test_live_ignore_blocks_stale_snapshot_actions(self):
        state = _base_state({1: _issue(1, []), 2: _issue(2, [])})
        ignored = _issue(1, ['status:ignore'])
        plan = {'label_ops': [{'issue': 1, 'add': ['status:pick'], 'comment': 'move'}],
                'wire_blocked_by_ops': [{'issue': 2, 'blocked_by': 1}]}
        def read(*args, **kwargs):
            return ignored if args[1].endswith('/1') else state['by_num'][2]
        with mock.patch.object(ceo, 'ISSUE', 100), mock.patch.object(ceo, 'gh_json', side_effect=read), \
             mock.patch.object(ceo, 'gh') as write:
            executed, rejected = ceo.execute_plan(plan, state, dry_run=False)
        self.assertEqual(executed, [])
        self.assertEqual(len(rejected), 2)
        write.assert_not_called()

    def test_checklist_summary_excludes_ignored_issues(self):
        epic = _issue(10, ['special', 'epic'], body='- [ ] #11 ignored\n- [ ] #12 live')
        live = _issue(12, ['status:ready'])
        self.assertEqual(ceo.effective_sub_summary(epic, {10: epic, 12: live}, {11}),
                         {'total': 1, 'completed': 0})

    def test_special_checklist_excludes_closed_ignored_children(self):
        epic = _issue(10, ['special', 'epic'], body='- [ ] #11 ignored\n- [ ] #12 live')
        live = _issue(12, ['status:ready'])
        ignored = _issue(11, ['status:ignore'], state='closed')
        cache = ceo.GraphCache({10: epic, 12: live}, False)
        with mock.patch.object(ceo, 'gh_json', return_value=ignored):
            self.assertEqual(cache.special_checklist_summary(epic), {'total': 1, 'completed': 0})
        self.assertIn(11, cache.ignored_nums)

    def test_special_tree_ignores_closed_checklist_grandchild(self):
        epic = _issue(10, ['special', 'epic'], body='- [ ] #12 child')
        child = _issue(12, [], body='- [ ] #11 ignored')
        ignored = _issue(11, ['status:ignore'], state='closed')
        by_num = {10: epic, 12: child}
        cache = ceo.GraphCache(by_num, False)
        cache._subs.update({10: [child], 12: []})
        cache._blockers.update({10: [], 12: []})
        with mock.patch.object(ceo, 'gh_json', return_value=ignored):
            trees, _ = ceo.trace_special_epics([epic], by_num, set(), cache)
        node = next(n for n in trees[0]['nodes'] if n['number'] == 12)
        self.assertEqual(node['cls'], 'unlabeled_actionable')
        self.assertNotIn(11, {n['number'] for n in trees[0]['nodes']})

    def test_special_tree_excludes_native_ignored_grandchild(self):
        epic = _issue(10, ['special', 'epic'], body='- [ ] #12 child')
        child = _issue(12, [], sub_total=1)
        ignored = _issue(11, ['status:ignore'])
        by_num = {10: epic, 12: child}
        cache = ceo.GraphCache(by_num, False)
        cache._subs.update({10: [child], 12: [ignored]})
        cache._blockers.update({10: [], 12: []})
        with mock.patch.object(ceo, 'gh_json', return_value=[ignored]):
            trees, _ = ceo.trace_special_epics([epic], by_num, set(), cache)
        node = next(n for n in trees[0]['nodes'] if n['number'] == 12)
        self.assertEqual(node['cls'], 'unlabeled_actionable')
        self.assertNotIn(11, {n['number'] for n in trees[0]['nodes']})

    def test_special_progress_excludes_ignored_children(self):
        epic = _issue(10, ['special', 'epic'], sub_total=2, sub_done=0)
        ignored = _issue(11, ['status:ignore', 'needs:human'])
        live = _issue(12, ['status:ready'])
        cache = ceo.GraphCache({10: epic, 12: live}, False)
        cache._subs[10] = [ignored, live]
        cache.nodes[11] = ignored
        with mock.patch.object(ceo, 'gh_json', return_value=[ignored, live]):
            summary = cache.special_sub_summary(10)
        tree = {'epic': 10, 'sub_issues_summary': summary, 'nodes': [{'number': 10, 'role': 'epic'},
                                     {'number': 11, 'role': 'descendant'},
                                     {'number': 12, 'role': 'descendant'}]}
        _, text = ceo.render_special_progress(tree, {10: epic, 12: live}, set(), {}, cache)
        self.assertIn('0/1 direct sub-issues closed', text)
        self.assertNotIn('#11', text)
        self.assertIn('#12', text)
        ignored['state'] = 'closed'
        with mock.patch.object(ceo, 'gh_json', return_value=[ignored, live]):
            self.assertEqual(cache.special_sub_summary(10), {'total': 1, 'completed': 0})

    def test_special_progress_does_not_publish_unverified_native_counts(self):
        epic = _issue(10, ['special', 'epic'], sub_total=2, sub_done=1)
        tree = {'epic': 10, 'sub_issues_summary': {'unavailable': True}, 'nodes': []}
        _, text = ceo.render_special_progress(tree, {10: epic}, set(), {})
        self.assertIn('direct sub-issue counts unavailable', text)
        self.assertNotIn('1/2 direct', text)

    def test_snapshot_excludes_ignored_issues(self):
        ignored = _issue(1, ['status:ignore', 'needs:human', 'status:pick', 'special'])
        normal = _issue(2, ['status:ready'])
        ignored_triage = _issue(3, ['status:ignore', 'status:triage'])
        ignored_blocked = _issue(4, ['status:ignore', 'status:ready'], blocked_by=1)
        ignored_untriaged = _issue(5, ['status:ignore'])
        with mock.patch.object(ceo, 'fetch_open_issues', return_value=[ignored, normal, ignored_triage, ignored_blocked, ignored_untriaged]), \
             mock.patch.object(ceo, 'fetch_open_prs', return_value=[{'number': 5, 'head': {'ref': 'shipyard/issue-1'}, 'labels': []}]), \
             mock.patch.object(ceo, 'fetch_active_runs', return_value={'by_workflow': {}, 'agent_busy_issues': set()}):
            state = ceo.collect_repo_state(_issue(999, ['needs:ceo']), False, {'triage': True, 'status_pick': True})
        self.assertEqual(set(state['by_num']), {2})
        self.assertEqual(state['metrics']['blocked_ready'], 0)
        self.assertEqual(state['metrics']['unlabeled_leaf'], 0)
        self.assertEqual(state['metrics']['active_triage_labels'], 0)
        self.assertEqual(state['metrics']['needs_human'], 0)
        self.assertEqual(state['metrics']['unblocked_pick'], 0)
        self.assertEqual(state['metrics']['special_epics'], 0)
        self.assertEqual(state['metrics']['open_agent_prs'], 0)
        self.assertEqual(state['metrics']['actionable_ready'], 1)


class DoneParentPingPongTests(unittest.TestCase):
    def test_already_audited_ready_parent_excluded_from_done_parents(self):
        audited = _issue(3471, ["status:ready"], sub_total=2, sub_done=2)
        unaudited_ready = _issue(4001, ["status:ready"], sub_total=2, sub_done=2)
        stale_triage_ready = _issue(4002, ["status:ready"], sub_total=2, sub_done=2)
        api_err_ready = _issue(4004, ["status:ready"], sub_total=2, sub_done=2)
        unaudited_split = _issue(4003, ["status:split"], sub_total=2, sub_done=2)
        leaf_ready = _issue(5000, ["status:ready"])

        by_num = {it["number"]: it for it in [audited, unaudited_ready, stale_triage_ready, api_err_ready, unaudited_split, leaf_ready]}
        gcache = ceo.GraphCache(by_num, is_public=False)

        comments_by_num = {
            3471: [{"created_at": "2026-12-05T10:20:00Z", "body": "<!-- triage-outcome: ready run:1 -->\nready", "author_association": "MEMBER"}],
            4001: [{"created_at": "2026-12-05T08:00:00Z", "body": "Some regular comment", "author_association": "MEMBER"}],
            4002: [{"created_at": "2026-12-05T08:00:00Z", "body": "<!-- triage-outcome: ready run:2 -->\nready", "author_association": "MEMBER"}],
            4004: [{"created_at": "2026-12-05T10:20:00Z", "body": "<!-- triage-outcome: ready run:3 -->\nready", "author_association": "MEMBER"}],
            4003: [],
        }
        closed_sub_max_by_num = {
            3471: ceo._parse_iso_ts("2026-12-05T09:00:00Z"),  # child closed BEFORE triage -> already audited
            4001: ceo._parse_iso_ts("2026-12-05T09:00:00Z"),
            4002: ceo._parse_iso_ts("2026-12-05T10:00:00Z"),  # child closed AFTER triage -> needs re-audit
            4004: None,                                        # API error / fail-closed -> NOT marked audited
            4003: ceo._parse_iso_ts("2026-12-05T09:00:00Z"),
        }

        with mock.patch.object(gcache, "get_comments", side_effect=lambda n: comments_by_num[n]), \
             mock.patch.object(gcache, "get_closed_sub_issue_max_ts", side_effect=lambda n: closed_sub_max_by_num[n]):
            unaudited, filtered_ready, audited_set = ceo.filter_unaudited_done_parents(
                [audited, unaudited_ready, stale_triage_ready, api_err_ready, unaudited_split],
                [audited, unaudited_ready, stale_triage_ready, api_err_ready, leaf_ready],
                gcache,
                is_public=False,
            )

        self.assertEqual(audited_set, {3471})
        self.assertEqual([it["number"] for it in unaudited], [4001, 4002, 4004, 4003])
        self.assertEqual([it["number"] for it in filtered_ready], [3471, 5000])

    def test_filter_ready_before_slice_prevents_split_parents_crowding_out_ready_parents(self):
        # 30 non-ready split parents precede 1 audited status:ready parent
        split_parents = [_issue(1000 + i, ["status:split"], sub_total=1, sub_done=1) for i in range(30)]
        audited = _issue(3471, ["status:ready"], sub_total=1, sub_done=1)
        by_num = {it["number"]: it for it in split_parents + [audited]}
        gcache = ceo.GraphCache(by_num, is_public=False)

        with mock.patch.object(
            gcache,
            "get_comments",
            return_value=[{"created_at": "2026-12-05T10:20:00Z", "body": "<!-- triage-outcome: ready run:1 -->", "author_association": "MEMBER"}],
        ), mock.patch.object(
            gcache,
            "get_closed_sub_issue_max_ts",
            return_value=ceo._parse_iso_ts("2026-12-05T09:00:00Z"),
        ):
            unaudited, filtered_ready, audited_set = ceo.filter_unaudited_done_parents(
                split_parents + [audited],
                [audited],
                gcache,
                is_public=False,
            )

        self.assertEqual(audited_set, {3471})
        self.assertEqual([it["number"] for it in filtered_ready], [3471])
        self.assertNotIn(3471, {it["number"] for it in unaudited})

    def test_get_closed_sub_issue_max_ts_fails_closed_and_includes_cross_repo(self):
        gcache = ceo.GraphCache({}, is_public=False)
        # API error (None) -> fail-closed None
        with mock.patch.object(ceo, "REPO", "example/app"), mock.patch.object(ceo, "gh_json", return_value=None):
            self.assertIsNone(gcache.get_closed_sub_issue_max_ts(10))

        # Missing closed_at -> fail-closed None
        with mock.patch.object(ceo, "REPO", "example/app"), \
             mock.patch.object(ceo, "gh_json", return_value=[{"state": "closed", "closed_at": None}]):
            self.assertIsNone(gcache.get_closed_sub_issue_max_ts(11))

        # Cross-repo sub-issue closing later IS counted
        subs = [
            {"state": "closed", "closed_at": "2026-12-05T08:00:00Z", "repository_url": "https://api.github.com/repos/example/app"},
            {"state": "closed", "closed_at": "2026-12-05T11:00:00Z", "repository_url": "https://api.github.com/repos/example/lib"},
        ]
        with mock.patch.object(ceo, "REPO", "example/app"), mock.patch.object(ceo, "gh_json", return_value=subs):
            ts = gcache.get_closed_sub_issue_max_ts(12)
        self.assertEqual(ts, ceo._parse_iso_ts("2026-12-05T11:00:00Z"))

    def test_executor_blocks_retriaging_audited_done_parent(self):
        parent = _issue(3471, ["status:ready"], sub_total=2, sub_done=2)
        state = _base_state({3471: parent}, audited_done_parents={3471})
        plan = {
            "decision": "act",
            "label_ops": [
                {"issue": 3471, "add": ["status:triage"], "remove": ["status:ready"], "comment": "", "reason": "audit again"},
                {"issue": 3471, "add": ["status:pick"], "remove": ["status:ready"], "comment": "", "reason": "promote audited parent"},
            ],
        }
        executed, rejected = ceo.execute_plan(plan, state, dry_run=True)
        self.assertEqual(len(rejected), 1)
        self.assertIn("audited-parent-ready", rejected[0])
        self.assertEqual(len(executed), 1)
        self.assertIn("#3471 labels +['status:pick']", executed[0])


class StuckPrRetryTests(unittest.TestCase):
    def test_inspect_stuck_pr_retries_unknown_mergeability_and_filters_untrusted_on_public(self):
        pr_unknown = {
            "number": 10690,
            "title": "Fix imports",
            "state": "OPEN",
            "isDraft": False,
            "isCrossRepository": False,
            "headRefName": "agent/issue-10573",
            "headRefOid": "abcdef123456",
            "mergeable": "UNKNOWN",
            "mergeStateStatus": "UNKNOWN",
            "labels": [{"name": "status:stuck"}],
            "createdAt": "2026-12-05T08:00:00Z",
            "updatedAt": "2026-12-05T08:30:00Z",
            "statusCheckRollup": [{"name": "build", "status": "COMPLETED", "conclusion": "SUCCESS"}],
        }
        pr_resolved = dict(pr_unknown, mergeable="MERGEABLE", mergeStateStatus="CLEAN")

        # 1 trusted comment followed by 6 untrusted comments (must not crowd out trusted note!)
        pr_comments = [
            {"created_at": "2026-12-05T08:40:00Z", "body": "Stuck after linked issue closed.", "author_association": "MEMBER"},
        ] + [
            {"created_at": f"2026-12-05T08:5{i}:00Z", "body": f"Untrusted spam {i}", "author_association": "NONE", "user": {"login": "outsider"}}
            for i in range(6)
        ]

        def fake_gh_json(*args, **kwargs):
            if args[0] == "api" and "/issues/10573" in args[1]:
                return {"number": 10573, "state": "closed", "labels": [{"name": "status:claimed"}]}
            if args[0] == "api" and "/issues/10690/comments" in args[1]:
                return pr_comments if "page=1" in args[1] else []
            return None

        with mock.patch.object(ceo, "REPO", "example/lib"), \
             mock.patch.object(ceo, "gh_json", side_effect=fake_gh_json), \
             mock.patch.object(ceo, "_fetch_pr_rest", side_effect=[pr_unknown, pr_resolved]) as view, \
             mock.patch.object(ceo, "has_write_access", return_value=False):
            res = ceo.inspect_stuck_pr(10690, 10573, is_public=True, retry_delay=0.0)

        self.assertEqual(view.call_count, 2)
        self.assertEqual(res["mergeable"], "MERGEABLE")
        self.assertEqual(res["merge_state"], "CLEAN")
        self.assertEqual(len(res["notes"]), 1)
        self.assertIn("Stuck after linked issue closed", res["notes"][0])


class RestPrTests(unittest.TestCase):
    def test_rest_mapping_and_incomplete_checks_fail_closed(self):
        pull = {"number": 7, "state": "open", "draft": False, "mergeable": True,
                "mergeable_state": "clean", "labels": [{"name": "status:stuck"}],
                "head": {"ref": "agent/issue-8", "sha": "abc", "repo": {"full_name": "org/repo"}}}
        status = {"total_count": 1, "statuses": [{"context": "ci", "state": "success"}]}
        runs = {"total_count": 1, "check_runs": [{"name": "build", "status": "completed", "conclusion": "success"}]}
        with mock.patch.object(ceo, "REPO", "org/repo"), mock.patch.object(ceo, "gh_json", side_effect=[pull, status, runs]) as api:
            info = ceo._fetch_pr_rest(7)
        self.assertEqual([c.args[:2] for c in api.call_args_list], [
            ("api", "repos/org/repo/pulls/7"),
            ("api", "repos/org/repo/commits/abc/status?per_page=100&page=1"),
            ("api", "repos/org/repo/commits/abc/check-runs?per_page=100&page=1")])
        self.assertFalse(info["isCrossRepository"])
        self.assertEqual((info["mergeable"], info["mergeStateStatus"]), ("MERGEABLE", "CLEAN"))
        self.assertTrue(ceo._is_pr_all_green(info, linked_issue={"state": "closed"})[0])
        for failed in (None, {"total_count": 2, "check_runs": runs["check_runs"]}):
            with self.subTest(failed=failed), mock.patch.object(ceo, "REPO", "org/repo"), \
                 mock.patch.object(ceo, "gh_json", side_effect=[pull, status, failed]):
                info = ceo._fetch_pr_rest(7)
                self.assertEqual(info["statusCheckRollup"], [])
                self.assertFalse(ceo._is_pr_all_green(info, linked_issue={"state": "closed"})[0])
        fork = {**pull, "mergeable": None, "head": {**pull["head"], "repo": {"full_name": "other/repo"}}}
        with mock.patch.object(ceo, "REPO", "org/repo"), mock.patch.object(ceo, "gh_json", side_effect=[fork, status, runs]):
            info = ceo._fetch_pr_rest(7)
            self.assertTrue(info["isCrossRepository"])
            self.assertEqual(info["mergeable"], "UNKNOWN")


class BlockedReadyAndHumanDemotionTests(unittest.TestCase):
    def test_trace_root_blockers_includes_blocked_ready_when_pick_empty(self):
        ready_child = _issue(269, ["status:ready"], blocked_by=1)
        human_root = _issue(266, ["status:parked", "needs:human", "priority:p0"], blocked_by=0)
        by_num = {269: ready_child, 266: human_root}
        gcache = ceo.GraphCache(by_num, is_public=False)

        with mock.patch.object(gcache, "get_blockers", side_effect=lambda n: [human_root] if n == 269 else []), \
             mock.patch.object(gcache, "get_comments", return_value=[]):
            roots = ceo.trace_pick_root_blockers([], by_num, is_public=False, cache=gcache, blocked_ready=[ready_child])

        self.assertEqual(len(roots), 1)
        self.assertEqual(roots[0]["number"], 266)
        self.assertEqual(roots[0]["unblocks_pick_count"], 0)
        self.assertEqual(roots[0]["unblocks_ready_count"], 1)
        self.assertEqual(roots[0]["blocked_ready"], [269])

    def test_demotion_guards_prevent_bypass_and_p1_bounce_and_busy_demotion(self):
        p2_pick = _issue(100, ["status:pick", "priority:p2"], blocked_by=1)
        unblocked_p1_pick = _issue(101, ["status:pick", "priority:p1"], blocked_by=0)
        busy_pick = _issue(102, ["status:pick", "priority:p2"], blocked_by=1)
        parked_p1 = _issue(103, ["status:parked", "priority:p1"], blocked_by=0)
        by_num = {100: p2_pick, 101: unblocked_p1_pick, 102: busy_pick, 103: parked_p1}

        state = _base_state(by_num, busy_issues={102})
        state["metrics"]["unblocked_pick"] = ceo.PICK_WATERMARK  # pick_headroom = 0
        plan = {
            "decision": "act",
            "label_ops": [
                # Valid demotion of non-P0/P1 pick (allowed even at pick_headroom=0)
                {"issue": 100, "add": ["status:ready"], "remove": ["status:pick"], "comment": "", "reason": "human-blocked"},
                # Unblocked P1 demotion MUST be rejected (status-ready.yml would immediately re-promote)
                {"issue": 101, "add": ["status:ready"], "remove": ["status:pick"], "comment": "", "reason": "would bounce"},
                # Busy pick demotion MUST be rejected
                {"issue": 102, "add": ["status:ready"], "remove": ["status:pick"], "comment": "", "reason": "busy"},
                # Bypass attempt: removing status:pick on an issue that isn't in status:pick must NOT bypass pick_headroom
                {"issue": 103, "add": ["status:ready", "status:auto"], "remove": ["status:pick", "status:parked"], "comment": "", "reason": "bypass"},
            ],
        }
        executed, rejected = ceo.execute_plan(plan, state, dry_run=True)
        self.assertEqual(len(executed), 1)
        self.assertIn("#100 labels +['status:ready'] -['status:pick']", executed[0])
        self.assertEqual(len(rejected), 3)
        self.assertTrue(any("#101" in r and "status-ready.yml" in r for r in rejected))
        self.assertTrue(any("#102" in r and "active run/PR" in r for r in rejected))
        self.assertTrue(any("#103" in r and "headroom reached" in r for r in rejected))


class StalledTriageAndReopenTests(unittest.TestCase):
    def test_stalled_triage_retrigger_uses_separate_cap_and_rejects_non_stalled(self):
        stalled = _issue(777, ["status:triage"])
        in_flight = _issue(778, ["status:triage"])
        normal_intake = _issue(779, [])
        state = _base_state({777: stalled, 778: in_flight, 779: normal_intake}, stalled_triage=[stalled])
        state["metrics"]["active_triage_labels"] = ceo.MAX_ACTIVE_TRIAGE_TOTAL - 1  # triage_headroom = 1
        plan = {
            "decision": "act",
            "label_ops": [
                # Stalled re-trigger does NOT consume triage_headroom
                {"issue": 777, "add": ["status:triage"], "remove": ["status:triage"], "comment": "", "reason": "re-trigger stalled"},
                # Normal triage intake still gets the 1 slot of triage_headroom
                {"issue": 779, "add": ["status:triage"], "remove": [], "comment": "", "reason": "intake"},
                # Non-stalled issue cannot bypass triage_headroom via remove+add
                {"issue": 778, "add": ["status:triage"], "remove": ["status:triage"], "comment": "", "reason": "not stalled"},
            ],
        }
        executed, rejected = ceo.execute_plan(plan, state, dry_run=True)
        self.assertEqual(len(executed), 2)
        self.assertEqual(len(rejected), 1)
        self.assertIn("#778", rejected[0])
        self.assertIn("triage cap reached", rejected[0])

    def test_post_authority_parks_are_surfaced_and_not_retriaged(self):
        parked = _issue(801, ["status:parked"])
        legacy = _issue(802, ["status:parked"])
        ceo_issue = _issue(999, ["needs:ceo"])
        def is_post_authority(issue, is_public):
            return issue["number"] == 801
        with mock.patch.object(ceo, "fetch_open_issues", return_value=[parked, legacy]), \
             mock.patch.object(ceo, "fetch_open_prs", return_value=[]), \
             mock.patch.object(ceo, "fetch_active_runs", return_value={"by_workflow": {}, "agent_busy_issues": set()}), \
             mock.patch.object(ceo, "post_authority_park", is_post_authority):
            state = ceo.collect_repo_state(ceo_issue, is_public=False, flows={"triage": True, "status_pick": True})
        self.assertEqual([i["number"] for i in state["post_authority_parked"]], [801])
        self.assertEqual([i["number"] for i in state["legacy_parked_no_human"]], [802])
        prompt = ceo.build_board_prompt(ceo_issue, state, [], "abc")
        self.assertIn("Post-authority parks", prompt)
        self.assertIn("#801", prompt)
        plan = {"decision": "act", "label_ops": [{"issue": 801, "add": ["status:triage"], "remove": [], "reason": "retry"}]}
        executed, rejected = ceo.execute_plan(plan, state, dry_run=True)
        self.assertFalse(executed)
        self.assertTrue(any("post-authority park" in r for r in rejected))

    def test_park_marker_reads_all_pages_and_fails_closed(self):
        issue = _issue(801, ["status:parked"])
        pages = [[{"body": "legacy"}], [{"body": "<!-- post-authority-park -->", "author_association": "MEMBER"}]]
        with mock.patch.object(ceo, "gh_json", return_value=pages):
            self.assertTrue(ceo.post_authority_park(issue, True))
        pages[-1][0]["author_association"] = "NONE"
        with mock.patch.object(ceo, "gh_json", return_value=pages), mock.patch.object(ceo, "is_trusted", return_value=False):
            self.assertFalse(ceo.post_authority_park(issue, True))
        with mock.patch.object(ceo, "gh_json", return_value=None):
            with self.assertRaises(RuntimeError):
                ceo.post_authority_park(issue, False)

    def test_collect_repo_state_skips_stalled_triage_when_flow_paused_or_peer(self):
        old_triage = _issue(801, ["status:triage"], updated_at="2026-12-05T01:00:00Z")
        peer_triage = _issue(802, ["status:triage", "peer:candidate"], updated_at="2026-12-05T01:00:00Z")
        ceo_iss = _issue(999, ["needs:ceo"], body="<!-- ceo-timer -->")

        with mock.patch.object(ceo, "fetch_open_issues", return_value=[old_triage, peer_triage]), \
             mock.patch.object(ceo, "fetch_open_prs", return_value=[]), \
             mock.patch.object(ceo, "fetch_active_runs", return_value={"by_workflow": {}, "agent_busy_issues": set()}):
            st_active = ceo.collect_repo_state(ceo_iss, is_public=False, flows={"triage": True, "status_pick": True})
            st_paused = ceo.collect_repo_state(ceo_iss, is_public=False, flows={"triage": False, "status_pick": True})

        self.assertEqual([it["number"] for it in st_active["stalled_triage"]], [801])
        self.assertEqual(st_paused["stalled_triage"], [])

    def test_reopen_ops_strips_stale_labels_before_reopen_and_uses_replan_note(self):
        closed_iss = _issue(10118, ["status:claimed", "status:pick"], state="closed")
        state = _base_state({})
        plan = {
            "decision": "act",
            "reopen_ops": [
                {"issue": 10118, "add": ["status:triage"], "remove": [], "comment": "Driver wiring never landed.", "reason": "false inspected close"},
            ],
        }
        events = []

        def fake_gh(*args, **kwargs):
            events.append(("gh", args))
            return ""

        def fake_del(n, lb, ex=None):
            events.append(("del", n, lb))
            if ex is not None:
                ex.discard(lb)
            return True

        def fake_add(n, lbs, ex=None):
            events.append(("add", n, list(lbs)))
            return list(lbs)

        with mock.patch.object(ceo, "REPO", "example/app"), \
             mock.patch.object(ceo, "gh_json", return_value=closed_iss), \
             mock.patch.object(ceo, "gh", side_effect=fake_gh), \
             mock.patch.object(ceo, "delete_label", side_effect=fake_del), \
             mock.patch.object(ceo, "add_labels", side_effect=fake_add):
            executed, rejected = ceo.execute_plan(plan, state, dry_run=False)

        self.assertEqual(rejected, [])
        self.assertEqual(len(executed), 1)
        # Verify stale status:claimed & status:pick deleted BEFORE PATCH state=open
        del_idx_claimed = events.index(("del", 10118, "status:claimed"))
        del_idx_pick = events.index(("del", 10118, "status:pick"))
        patch_idx = next(i for i, e in enumerate(events) if e[0] == "gh" and "state=open" in e[1])
        self.assertLess(del_idx_claimed, patch_idx)
        self.assertLess(del_idx_pick, patch_idx)
        # Verify comment starts with REPLAN_NOTE_PREFIX (and does NOT emit BOUNCE_MARK)
        comment_ev = next(e[1] for e in events if e[0] == "gh" and any("/comments" in str(x) for x in e[1]))
        body_arg = [x for x in comment_ev if str(x).startswith("body=")][0][5:]
        self.assertTrue(body_arg.startswith(ceo.REPLAN_NOTE_PREFIX))
        self.assertNotIn("bounced-to-triage", body_arg)

    def test_reopen_closed_issue_with_stale_pick_still_enforces_pick_headroom(self):
        closed_iss = _issue(10119, ["status:pick"], state="closed")
        state = _base_state({10119: closed_iss})
        state["metrics"]["unblocked_pick"] = ceo.PICK_WATERMARK  # pick_headroom = 0
        plan = {
            "decision": "act",
            "reopen_ops": [
                {"issue": 10119, "add": [], "remove": [], "comment": "reopen directly as pick", "reason": "test"},
            ],
        }
        executed, rejected = ceo.execute_plan(plan, state, dry_run=True)
        self.assertEqual(executed, [])
        self.assertEqual(len(rejected), 1)
        self.assertIn("headroom reached", rejected[0])

    def test_recent_notes_skips_cto_header_and_surfaces_body_reopen_hint(self):
        iss = _issue(
            10762,
            ["status:parked"],
            body="Compacted issue.\n\n### Open Human Decision\nResolve closed prerequisite: reopen #10118 if it still owns driver work.\n",
        )
        gcache = ceo.GraphCache({10762: iss}, is_public=False)
        cto_comment = {
            "created_at": "2026-12-05T06:22:52Z",
            "author_association": "MEMBER",
            "body": "<!-- cto-opinion -->\n_CTO (`main` `84ac1b2cd1` · [run](https://example.com))_\n\n**Decision: uphold the rejection. #10117 is blocked on #10118.**",
        }
        with mock.patch.object(gcache, "get_comments", return_value=[cto_comment]):
            notes = gcache.get_recent_notes(10762)
        self.assertEqual(len(notes), 1)
        self.assertIn("Decision: uphold the rejection", notes[0])
        hint = gcache.get_body_decision_hint(10762)
        self.assertIn("reopen #10118", hint)


class FailFastStalledTriageTests(unittest.TestCase):
    def test_pick_pool_healthy_does_not_fail_fast_when_stalled_triage_present(self):
        state = _base_state({})
        state["metrics"]["unblocked_pick"] = ceo.PICK_WATERMARK
        state["metrics"]["stalled_triage"] = 3
        self.assertIsNone(ceo.evaluate_fail_fast(state))

        state["metrics"]["stalled_triage"] = 0
        res = ceo.evaluate_fail_fast(state)
        self.assertIsNotNone(res)
        self.assertEqual(res[0], "pick_pool_healthy")



class ScheduledCeoTests(unittest.TestCase):
    def test_dedup_ignores_prs_and_skips_issue(self):
        with mock.patch.object(ceo, 'REPO', 'o/r'), mock.patch.object(ceo, 'ISSUE', 0), \
             mock.patch.object(ceo, 'EVENT_NAME', 'workflow_dispatch'), \
             mock.patch.object(ceo, 'gh_json', side_effect=[{'private': True}, [[{'pull_request': {}}, {'number': 3}]]]) as api:
            self.assertEqual(0, ceo.main())
            self.assertEqual(2, api.call_count)

    def test_creates_report_and_closes_with_telemetry(self):
        calls = []
        issue = _issue(10, ['ceo-report'], body='<!-- ceo-timer -->')
        def api(*args, **kwargs):
            calls.append(args)
            if '--slurp' in args:
                return [[{'pull_request': {}}]]
            if args == ('api', 'repos/o/r'):
                return {'private': True}
            if args[:2] == ('api', 'repos/o/r/issues'):
                body = next(x[5:] for x in args if x.startswith('body='))
                issue['body'] = body
                return {'number': 10}
            return issue
        with mock.patch.object(ceo, 'REPO', 'o/r'), mock.patch.object(ceo, 'ISSUE', 0), \
             mock.patch.object(ceo, 'EVENT_NAME', 'workflow_dispatch'), \
             mock.patch.object(ceo, 'gh_json', side_effect=api), mock.patch.object(ceo, 'gh') as gh, \
             mock.patch.object(ceo, 'evaluate_fail_fast', return_value=('test', 'reason')), \
             mock.patch.dict('os.environ', {'TELEMETRY_JSON': '{"quota_holds": ["x"]}'}):
            self.assertEqual(0, ceo.main())
            self.assertEqual({'quota_holds': ['x']}, ceo.parse_telemetry_json(issue['body']))
            self.assertIn('<!-- ceo-timer -->', issue['body'])
            self.assertIn('labels[]=ceo-report', repr(calls))
            self.assertIn('state=closed', repr(gh.call_args_list))
            self.assertIn('ceo-report', repr(gh.call_args_list))

    def test_scheduled_cycle_runs_model_and_posts_report(self):
        import json
        import subprocess
        issue = _issue(10, ['ceo-report'], body='<!-- ceo-timer -->')
        def api(*args, **kwargs):
            if '--slurp' in args:
                return [[]]
            if args == ('api', 'repos/o/r'):
                return {'private': True}
            if args[:2] == ('api', 'repos/o/r/issues'):
                return {'number': 10}
            return issue
        state = _base_state({})
        state.update(graph_cache=None, done_parents=[], actionable_ready=[], special_epics=[],
                     blocked_pick=[], by_num={}, busy_issues=set())
        def run(args, **kwargs):
            Path(args[-1]).write_text(json.dumps({'decision': 'noop'}))
            return subprocess.CompletedProcess(args, 0, stdout='', stderr='')
        with mock.patch.object(ceo, 'REPO', 'o/r'), mock.patch.object(ceo, 'ISSUE', 0), \
             mock.patch.object(ceo, 'EVENT_NAME', 'workflow_dispatch'), \
             mock.patch.object(ceo, 'gh_json', side_effect=api), mock.patch.object(ceo, 'gh') as gh, \
             mock.patch.object(ceo, 'evaluate_fail_fast', return_value=None), \
             mock.patch.object(ceo, 'collect_repo_state', return_value=state), \
             mock.patch.object(ceo, 'filter_unaudited_done_parents', return_value=([], [], set())), \
             mock.patch.object(ceo, 'attach_special_notes'), mock.patch.object(ceo, 'find_human_blocked_picks', return_value=[]), \
             mock.patch.object(ceo, 'build_board_prompt', return_value='prompt'), \
             mock.patch.object(ceo.prompts, 'compose_role_overlay', return_value=''), \
             mock.patch.object(ceo, 'sync_special_progress_comments'), \
             mock.patch.object(ceo.subprocess, 'check_output', return_value='abc'), \
             mock.patch.object(ceo.subprocess, 'run', side_effect=run) as model, \
             mock.patch.dict('os.environ', {'TELEMETRY_JSON': ''}):
            self.assertEqual(0, ceo.main())
            model.assert_called_once()
            self.assertIn('ceo-report status:noop', repr(gh.call_args_list))
            self.assertIn('state=closed', repr(gh.call_args_list))

    def test_ceo_prompt_with_and_without_repo_addendum(self):
        import json
        import subprocess
        import tempfile
        issue = _issue(10, ['ceo-report'], body='<!-- ceo-timer -->')
        def api(*args, **kwargs):
            if '--slurp' in args:
                return [[]]
            if args == ('api', 'repos/o/r'):
                return {'private': True}
            if args[:2] == ('api', 'repos/o/r/issues'):
                return {'number': 10}
            return issue
        state = _base_state({})
        state.update(graph_cache=None, done_parents=[], actionable_ready=[], special_epics=[],
                     blocked_pick=[], by_num={}, busy_issues=set())
        for addendum in ('', 'CEO repository guidance'):
            with self.subTest(addendum=addendum), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                if addendum:
                    cfg = root / '.github/shipyard/config.toml'
                    cfg.parent.mkdir(parents=True)
                    cfg.write_text('[prompts]\nceo = "CEO repository guidance"\n')
                captured = []
                def run(args, **kwargs):
                    captured.append(Path(args[-3]).read_text())
                    Path(args[-1]).write_text(json.dumps({'decision': 'noop'}))
                    return subprocess.CompletedProcess(args, 0, stdout='', stderr='')
                with mock.patch.object(ceo, 'REPO', 'o/r'), mock.patch.object(ceo, 'ISSUE', 0), \
                     mock.patch.object(ceo, 'EVENT_NAME', 'workflow_dispatch'), \
                     mock.patch.object(ceo, 'gh_json', side_effect=api), mock.patch.object(ceo, 'gh'), \
                     mock.patch.object(ceo, 'evaluate_fail_fast', return_value=None), \
                     mock.patch.object(ceo, 'collect_repo_state', return_value=state), \
                     mock.patch.object(ceo, 'filter_unaudited_done_parents', return_value=([], [], set())), \
                     mock.patch.object(ceo, 'attach_special_notes'), mock.patch.object(ceo, 'find_human_blocked_picks', return_value=[]), \
                     mock.patch.object(ceo, 'sync_special_progress_comments'), \
                     mock.patch.object(ceo.prompts.config, 'find_repo_root', return_value=root), \
                     mock.patch.object(ceo.subprocess, 'check_output', return_value='abc'), \
                     mock.patch.object(ceo.subprocess, 'run', side_effect=run), \
                     mock.patch.dict('os.environ', {'TELEMETRY_JSON': ''}):
                    self.assertEqual(ceo.main(), 0)
                prompt = captured[0]
                self.assertIn('triage role', prompt)
                self.assertIn('pick pipeline', prompt)
                self.assertNotIn('ianzepp', prompt)
                self.assertEqual(prompt.count('CEO repository guidance'), int(bool(addendum)))

    def test_annotate_note_refs_resolves_open_closed_and_pr_states(self):
        by_num = {
            9507: _issue(9507, ["status:ready"]),
            10647: _issue(10647, ["status:parked", "needs:human"]),
        }
        gcache = ceo.GraphCache(by_num, is_public=False)

        calls: list[tuple] = []

        def fake_gh_json(*args, **kwargs):
            calls.append(args)
            if args == ("api", "repos/o/r/issues/10282"):
                return {"number": 10282, "state": "closed", "repository_url": "https://api.github.com/repos/o/r"}
            if args == ("api", "repos/o/r/issues/11050"):
                return {
                    "number": 11050,
                    "state": "closed",
                    "pull_request": {"merged_at": "2026-12-05T15:00:00Z"},
                    "repository_url": "https://api.github.com/repos/o/r",
                }
            return None

        with mock.patch.object(ceo, "REPO", "o/r"), mock.patch.object(ceo, "gh_json", side_effect=fake_gh_json):
            note = (
                "2026-12-05T13:18 Returning #9507 to ready while #10282 and #10647 are held "
                "(see #11050 and other/repo#999)."
            )
            annotated = ceo.annotate_note_refs(note, owner_num=9507, by_num=by_num, gcache=gcache)
            # Repeat call hits cache for #10282 and #11050.
            annotated2 = ceo.annotate_note_refs(note, owner_num=9507, by_num=by_num, gcache=gcache)

        self.assertEqual(annotated, annotated2)
        self.assertIn("[live refs: #10282=closed, #10647=open(needs:human), #11050=PR merged]", annotated)
        self.assertNotIn("#9507=", annotated)
        self.assertNotIn("#999=", annotated)
        # Only #10282 and #11050 required API calls; #10647 came from by_num.
        self.assertEqual(len(calls), 2)

    def test_build_board_prompt_annotates_stale_hold_notes_and_includes_rule(self):
        by_num = {
            3970: _issue(3970, ["status:split"]),
            9507: _issue(9507, ["status:ready"]),
        }
        gcache = ceo.GraphCache(by_num, is_public=False)
        state = _base_state({})
        state.update(
            by_num=by_num,
            graph_cache=gcache,
            special_epics=[],
            stuck_agent_prs=[],
            unpicked_p0=[],
            stale_claimed=[],
            stalled_triage=[],
            done_parents=[],
            audited_done_parents=set(),
            assigned_no_human=[],
            actionable_ready=[by_num[9507]],
            legacy_parked_no_human=[],
            unlabeled_leaf=[],
        )
        root_blockers = [{
            "number": 3970,
            "title": "Expose dot4",
            "unblocks_pick_count": 1,
            "blocked_picks": [9999],
            "unblocks_ready_count": 0,
            "blocked_ready": [],
            "labels": ["status:split"],
            "assignees": [],
            "notes": [],
            "open_sub_issues": [{
                "number": 9507,
                "title": "Lower dot4",
                "labels": ["status:ready"],
                "assignees": [],
                "notes": ["2026-12-05T13:18 Returning to ready while prerequisite #10282 is operator-held."],
            }],
        }]

        def fake_gh_json(*args, **kwargs):
            if args == ("api", "repos/o/r/issues/10282"):
                return {"number": 10282, "state": "closed", "repository_url": "https://api.github.com/repos/o/r"}
            return None

        with mock.patch.object(ceo, "REPO", "o/r"), mock.patch.object(ceo, "ISSUE", 11062), \
             mock.patch.object(ceo, "gh_json", side_effect=fake_gh_json):
            prompt = ceo.build_board_prompt(_issue(11062, ["ceo-report"]), state, root_blockers, "deadbeef")

        self.assertIn("Verify holds against live state (never trust stale hold comments)", prompt)
        self.assertIn("prerequisite #10282 is operator-held. [live refs: #10282=closed]", prompt)

    def test_execute_plan_rejects_wiring_closed_blockers_and_closed_targets(self):
        open_ready = _issue(9507, ["status:ready"])
        closed_blk = _issue(10282, ["language:ruled"], state="closed")
        closed_tgt = _issue(9001, ["status:ready"], state="closed")
        open_blk = _issue(10647, ["status:parked", "needs:human"])
        issues_by_num = {
            9507: open_ready,
            10282: closed_blk,
            9001: closed_tgt,
            10647: open_blk,
        }
        state = _base_state({})
        state.update(
            by_num={9507: open_ready, 10647: open_blk},
            busy_issues=set(),
            special_issue_nums=set(),
            done_parents=[],
            audited_done_parents=set(),
        )
        plan = {
            "wire_blocked_by_ops": [
                {"issue": 9507, "blocker": 10282, "reason": "stale hold note"},
                {"issue": 9001, "blocker": 10647, "reason": "closed target"},
            ],
            "create_issue_ops": [
                {
                    "title": "Follow-up",
                    "body": "Work",
                    "labels": ["status:ready"],
                    "blocked_by": [10282],
                    "reason": "closed blocker on create",
                },
            ],
        }

        def fake_gh_json(*args, **kwargs):
            if len(args) == 2 and args[0] == "api" and args[1].startswith("repos/o/r/issues/"):
                num = int(args[1].rsplit("/", 1)[-1])
                return issues_by_num.get(num)
            return None

        with mock.patch.object(ceo, "REPO", "o/r"), mock.patch.object(ceo, "ISSUE", 11062), \
             mock.patch.object(ceo, "gh_json", side_effect=fake_gh_json), \
             mock.patch.object(ceo, "gh") as mock_gh:
            executed, rejected = ceo.execute_plan(plan, state, dry_run=False)

        self.assertEqual(executed, [])
        self.assertEqual(len(rejected), 3)
        self.assertTrue(any("blocker #10282 is closed" in r for r in rejected), rejected)
        self.assertTrue(any("target issue #9001 is closed" in r for r in rejected), rejected)
        self.assertTrue(any("blocker #10282: issue is closed" in r for r in rejected), rejected)
        mock_gh.assert_not_called()

    def test_execute_plan_blocks_pick_promotions_when_picker_owns_promotions(self):
        ready = _issue(501, ["status:ready"])
        state = _base_state({})
        state.update(
            implement_enabled=True, picker_owns_promotions=True,
            by_num={501: ready},
            busy_issues=set(),
            special_issue_nums={501},
            done_parents=[],
            audited_done_parents=set(),
        )
        plan = {
            "label_ops": [
                {"issue": 501, "add": ["status:pick"], "remove": ["status:ready"], "reason": "promote"},
                {"issue": 501, "add": ["status:auto"], "remove": [], "reason": "indirect promote"},
            ],
        }
        with mock.patch.object(ceo, "REPO", "o/r"), mock.patch.object(ceo, "ISSUE", 11062), \
             mock.patch.object(ceo, "gh_json", return_value=ready), \
             mock.patch.object(ceo, "gh") as mock_gh:
            executed, rejected = ceo.execute_plan(plan, state, dry_run=False)
        self.assertEqual(executed, [])
        self.assertEqual(len(rejected), 2)
        self.assertTrue(all("deterministic picker" in r for r in rejected), rejected)
        mock_gh.assert_not_called()

    def test_execute_plan_blocks_pick_promotions_when_implement_disabled(self):
        ready = _issue(501, ["status:ready"])
        state = _base_state({})
        state.update(
            implement_enabled=False,
            by_num={501: ready},
            busy_issues=set(),
            special_issue_nums={501},
            done_parents=[],
            audited_done_parents=set(),
        )
        plan = {
            "label_ops": [
                {"issue": 501, "add": ["status:pick"], "remove": ["status:ready"], "reason": "promote"},
                {"issue": 501, "add": ["status:auto"], "remove": [], "reason": "indirect promote"},
            ],
        }
        with mock.patch.object(ceo, "REPO", "o/r"), mock.patch.object(ceo, "ISSUE", 11062), \
             mock.patch.object(ceo, "gh_json", return_value=ready), \
             mock.patch.object(ceo, "gh") as mock_gh:
            executed, rejected = ceo.execute_plan(plan, state, dry_run=False)
        self.assertEqual(executed, [])
        self.assertEqual(len(rejected), 2)
        self.assertTrue(all("draining (implement = false)" in r for r in rejected), rejected)
        mock_gh.assert_not_called()

    def test_draining_idle_fail_fast_skips_llm_when_no_hygiene_or_stuck_prs(self):
        state = _base_state({"unblocked_pick": 0, "stale_claimed": 0, "stalled_triage": 0, "done_parents": 0})
        state["implement_enabled"] = False
        res = ceo.evaluate_fail_fast(state)
        self.assertIsNotNone(res)
        self.assertEqual(res[0], "draining_idle")

        # Still wakes up if a stuck PR needs resolution while draining.
        state["stuck_agent_prs"] = [{"number": 99}]
        self.assertIsNone(ceo.evaluate_fail_fast(state))

    def test_ceo_refuses_unpark_or_requeue_when_circuit_breaker_tripped(self):
        parked = _issue(707, ["status:parked"])
        state = _base_state({707: parked})
        plan = {
            "label_ops": [
                {"issue": 707, "add": ["status:plan"], "remove": ["status:parked"], "reason": "retry parked"},
            ],
        }
        pick_events = [
            {"event": "labeled", "label": {"name": "status:pick"}, "created_at": f"2026-12-01T0{i}:00:00Z"}
            for i in range(4)
        ]
        added = []
        posted = []
        def gh_json(*args, **kwargs):
            path = args[-1]
            if "/comments?" in path:
                return [[]]
            if "/events?" in path:
                return [pick_events]
            return parked
        with mock.patch.object(ceo, "REPO", "o/r"), mock.patch.object(ceo, "ISSUE", 11062), \
             mock.patch.object(ceo, "gh_json", side_effect=gh_json), \
             mock.patch.object(ceo, "add_labels", side_effect=lambda n, lbs, ex: added.append((n, lbs))), \
             mock.patch.object(ceo, "delete_label"), \
             mock.patch.object(ceo, "gh", side_effect=lambda *a, **k: (posted.append(a), "")[1]):
            executed, rejected = ceo.execute_plan(plan, state, dry_run=False)
        self.assertEqual(executed, [])
        self.assertEqual(len(rejected), 1)
        self.assertIn("circuit breaker tripped", rejected[0])
        self.assertEqual(added, [(707, ["status:parked", "needs:human"])])
        self.assertTrue(any(any("<!-- circuit-breaker" in x for x in c) for c in posted))


if __name__ == "__main__":
    unittest.main()
