import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import unittest
from unittest import mock

os.environ["REPO"] = "org/repo"
os.environ["ISSUE"] = "4"
loader = importlib.machinery.SourceFileLoader("run_needs_judge", str(Path(__file__).with_name("run-needs-judge")))
spec = importlib.util.spec_from_loader(loader.name, loader)
runner = importlib.util.module_from_spec(spec)
loader.exec_module(runner)

HEAD = "a" * 40


class OpenChallengeTest(unittest.TestCase):
    def test_live_challenge_is_found_but_stale_head_is_not(self):
        body = (f"<!-- agent-challenge pr:9 sha:{HEAD} round:2 -->\n"
                + runner.challenges.challenge_markdown([{"finding": "x", "evidence": "y", "basis": "z"}]))
        pr = {"number": 9, "state": "open", "draft": False, "head": {"sha": HEAD, "ref": "shipyard/issue-4",
              "repo": {"full_name": "org/repo"}}, "user": {"login": "bot"}}
        comments = [{"body": body, "user": {"login": "bot"}}]

        def fake(*args, **kwargs):
            path = next((a for a in args if a.startswith("repos/")), "")
            if path.startswith("repos/org/repo/pulls?state=open"):
                return [pr]
            if "/issues/9/comments" in path:
                return [[c for c in comments]]
            return []

        with mock.patch.object(runner, "gh_json", side_effect=fake), \
             mock.patch.object(runner, "is_trusted", return_value=True):
            found_pr, found, _comments, stale = runner.find_open_challenge(True)
        self.assertEqual(found_pr["number"], 9)
        self.assertEqual(found["sha"], HEAD)
        self.assertIsNone(stale)

        pr["head"]["sha"] = "b" * 40
        with mock.patch.object(runner, "gh_json", side_effect=fake), \
             mock.patch.object(runner, "is_trusted", return_value=True):
            found_pr, found, _comments, stale = runner.find_open_challenge(True)
        self.assertIsNone(found_pr)
        self.assertEqual(stale[1]["sha"], HEAD)

    def test_untrusted_challenge_comment_is_not_adjudicated(self):
        pr = {"number": 9, "state": "open", "head": {"sha": HEAD,
              "repo": {"full_name": "org/repo"}}, "user": {"login": "bot"}}
        body = (f"<!-- agent-challenge pr:9 sha:{HEAD} round:2 -->\n"
                + runner.challenges.challenge_markdown([{"finding": "x", "evidence": "y", "basis": "z"}]))
        def fake(*args, **kwargs):
            path = next((a for a in args if a.startswith("repos/")), "")
            if path.startswith("repos/org/repo/pulls?state=open"):
                return [pr]
            if "/issues/9/comments" in path:
                return [[{"body": body, "user": {"login": "attacker"}}]]
            return []
        with mock.patch.object(runner, "gh_json", side_effect=fake), \
             mock.patch.object(runner, "is_trusted", side_effect=lambda item: item['user']['login'] == 'bot'):
            self.assertEqual(runner.find_open_challenge(True), (None, None, None, None))

    def test_malformed_challenges_never_reach_adjudication(self):
        pr = {"number": 9, "state": "open", "head": {"sha": HEAD,
              "repo": {"full_name": "org/repo"}}, "user": {"login": "bot"}}
        valid = runner.challenges.challenge_markdown([{"finding": "x", "evidence": "y", "basis": "z"}])
        for marker in (f"<!-- agent-challenge pr:9 sha:{HEAD} round:2 -->\n<!-- agent-challenge-findings: e30= -->",
                       f"<!-- agent-challenge pr:9 sha:{HEAD} round:1 -->\n{valid}",
                       f"<!-- agent-challenge pr:9 sha:{HEAD} -->\n{valid}"):
            def fake(*args, **kwargs):
                path = next((a for a in args if a.startswith("repos/")), "")
                if path.startswith("repos/org/repo/pulls?state=open"):
                    return [pr]
                if "/issues/9/comments" in path:
                    return [[{"body": marker, "user": {"login": "bot"}}]]
                return []
            with self.subTest(marker=marker), mock.patch.object(runner, "gh_json", side_effect=fake), \
                 mock.patch.object(runner, "is_trusted", return_value=True):
                self.assertEqual(runner.find_open_challenge(True), (None, None, None, None))

    def test_mismatched_pr_marker_is_not_a_challenge(self):
        body = (f"<!-- agent-challenge pr:8 sha:{HEAD} round:2 -->\n"
                + runner.challenges.challenge_markdown([{"finding": "x", "evidence": "y", "basis": "z"}]))
        pr = {"number": 9, "state": "open", "draft": False, "head": {"sha": HEAD, "ref": "shipyard/issue-4",
              "repo": {"full_name": "org/repo"}}, "user": {"login": "bot"}}
        comments = [{"body": body, "user": {"login": "bot"}}]

        def fake(*args, **kwargs):
            path = next((a for a in args if a.startswith("repos/")), "")
            if path.startswith("repos/org/repo/pulls?state=open"):
                return [pr]
            if "/issues/9/comments" in path:
                return [comments]
            return []

        with mock.patch.object(runner, "gh_json", side_effect=fake), \
             mock.patch.object(runner, "is_trusted", return_value=True):
            found_pr, found, _comments, stale = runner.find_open_challenge(True)
        self.assertIsNone(found_pr)
        self.assertIsNone(found)
        self.assertIsNotNone(stale)

    def test_head_change_during_adjudication_is_not_binding(self):
        before = {"state": "open", "head": {"sha": HEAD}}
        self.assertTrue(runner.open_head_matches(before, HEAD))
        after = {"state": "open", "head": {"sha": "b" * 40}}
        self.assertFalse(runner.open_head_matches(after, HEAD))
        self.assertFalse(runner.open_head_matches({"state": "closed", "head": {"sha": HEAD}}, HEAD))

    def test_challenge_detection_uses_parsed_findings_from_comment(self):
        marker = runner.challenges.challenge_markdown(
            [{"finding": "scope", "evidence": "path:1", "basis": "out of scope"}])
        parsed = runner.challenges.parse_challenge_comment(
            f"<!-- agent-challenge pr:9 sha:{HEAD} round:2 -->\n{marker}")
        self.assertEqual(parsed["findings"][0]["finding"], "scope")

    def test_verdict_is_posted_on_pr_and_overrule_requests_review(self):
        body = ("<!-- judge-finding: 1 OVERRULE REVIEWER -->\n"
                "<!-- judge-unchallenged: none -->\n<!-- judge-outcome: overrule -->")
        calls = []
        with mock.patch.object(runner, "gh", side_effect=lambda *a: calls.append(a)), \
             mock.patch.object(runner, "clear_label") as clear, \
             mock.patch.object(runner, "trigger_pr_review") as retrigger, \
             mock.patch.object(runner, "apply_labels") as apply:
            applied = runner.route_open_challenge("overrule", 9, HEAD, "shipyard/issue-4", body, "main")
        self.assertEqual(applied, "overrule")
        clear.assert_called_once()
        apply.assert_not_called()
        retrigger.assert_called_once_with(9, "shipyard/issue-4", HEAD)
        posted = [a for a in calls if a[1].endswith("/issues/9/comments")]
        self.assertTrue(posted)
        self.assertIn(f"<!-- judge-verdict sha:{HEAD} pr:9 issue:4 -->", posted[0][-1])

    def test_uphold_leaves_pr_open_and_needs_human_parks(self):
        for tag, expected in (("uphold", "uphold"), ("needs-human", "needs-human")):
            with self.subTest(tag=tag):
                calls = []
                with mock.patch.object(runner, "gh", side_effect=lambda *a: calls.append(a)), \
                     mock.patch.object(runner, "clear_label") as clear, \
                     mock.patch.object(runner, "trigger_pr_review") as retrigger, \
                     mock.patch.object(runner, "apply_labels", return_value="needs-human") as apply:
                    self.assertEqual(runner.route_open_challenge(tag, 9, HEAD, "b", "ruling", "main"), expected)
                retrigger.assert_not_called()
                self.assertFalse(any(a[1].endswith("/pulls/9") for a in calls))
                if tag == "needs-human":
                    apply.assert_called_once_with("needs-human")
                else:
                    apply.assert_not_called()
                    clear.assert_called_once()

    def test_invalid_overrule_parks_without_posting_binding_directives(self):
        for ruling in ("<!-- judge-finding: 1 OVERRULE REVIEWER -->\n<!-- judge-outcome: overrule -->",
                       "<!-- judge-unchallenged: none -->\n<!-- judge-outcome: overrule -->",
                       "<!-- judge-outcome: overrule -->\n<!-- judge-outcome: uphold -->"):
            with self.subTest(ruling=ruling), mock.patch.object(runner, "gh") as gh, \
                 mock.patch.object(runner, "apply_labels") as park, \
                 mock.patch.object(runner, "route_open_challenge") as route:
                self.assertEqual(runner.publish_open_ruling(9, HEAD, "b", ruling, "main", 1), "needs-human")
                route.assert_not_called()
                park.assert_called_once_with("needs-human")
                self.assertNotIn("judge-verdict", str(gh.call_args_list))

    def test_retrigger_reruns_completed_pull_request_workflow_not_close(self):
        pr = {"state": "open", "head": {"sha": HEAD}}
        runs = {"workflow_runs": [{"id": 42, "head_sha": HEAD, "status": "completed",
                                   "pull_requests": [{"number": 9}]}]}
        with mock.patch.object(runner, "gh_json", side_effect=[pr, runs]), \
             mock.patch.object(runner, "gh") as gh:
            runner.trigger_pr_review(9, "branch", HEAD)
        gh.assert_called_once_with("api", "-X", "POST", "repos/org/repo/actions/runs/42/rerun")

    def test_retrigger_waits_for_review_and_rechecks_head(self):
        pr = {"state": "open", "head": {"sha": HEAD}}
        runs = {"workflow_runs": [{"id": 42, "head_sha": HEAD, "status": "completed",
                                   "pull_requests": [{"number": 9}]}]}
        with mock.patch.object(runner, "gh_json", side_effect=[pr, {"workflow_runs": []}, pr, runs]), \
             mock.patch.object(runner.time, "sleep") as sleep, mock.patch.object(runner, "gh") as gh:
            runner.trigger_pr_review(9, "branch", HEAD)
        sleep.assert_called_once_with(10)
        gh.assert_called_once()
        with mock.patch.object(runner, "gh_json", side_effect=[pr, {"workflow_runs": []},
                               {"state": "open", "head": {"sha": "b" * 40}}]), \
             mock.patch.object(runner.time, "sleep"), mock.patch.object(runner, "gh") as gh:
            with self.assertRaisesRegex(RuntimeError, "head changed"):
                runner.trigger_pr_review(9, "branch", HEAD)
        gh.assert_not_called()

    def test_retrigger_failure_parks_without_closing(self):
        with mock.patch.object(runner, "gh") as gh, \
             mock.patch.object(runner, "trigger_pr_review", side_effect=RuntimeError("no run")), \
             mock.patch.object(runner, "apply_labels") as park, \
             mock.patch.object(runner, "clear_label") as clear:
            self.assertEqual(runner.route_open_challenge("overrule", 9, HEAD, "b", "ruling", "main"), "needs-human")
        park.assert_called_once_with("needs-human")
        clear.assert_not_called()
        self.assertNotIn("state=closed", str(gh.call_args_list))

    def test_closed_failed_pr_outcome_parsing_is_unchanged(self):
        self.assertEqual(runner.parse_judge_outcome("<!-- judge-outcome: ready -->"), "ready")
        self.assertEqual(runner.parse_judge_outcome("<!-- judge-outcome: needs-human -->"), "needs-human")
        self.assertEqual(runner.parse_judge_outcome("garbage"), "needs-human")


if __name__ == "__main__":
    unittest.main()
