import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


HERE = Path(__file__).resolve().parent


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


post = load("post_review", HERE / "post-review")
history = load("review_history", HERE / "review-history.py")
SHA = "0123456789abcdef" * 2 + "01234567"


def result(code=0, stdout="", stderr=""):
    return subprocess.CompletedProcess([], code, stdout, stderr)


class PostReviewTests(unittest.TestCase):
    def run_review(self, data, responses, env=None, raw=None):
        with tempfile.TemporaryDirectory() as tmp:
            answer = Path(tmp) / "answer.json"
            verdict = Path(tmp) / "verdict"
            answer.write_text(json.dumps({"structured_output": data, **(raw or {})}))
            variables = {"REPO": "owner/repo", "RUN_URL": "https://example/run",
                         "VERDICT_FILE": str(verdict), "PR_HEAD_SHA": SHA}
            variables.update(env or {})
            with mock.patch.dict(os.environ, variables, clear=True), \
                 mock.patch.object(sys, "argv", ["post-review", str(answer), "42"]), \
                 mock.patch.object(post, "gh_api", side_effect=responses) as api:
                rc = post.main()
            return rc, verdict.read_text() if verdict.exists() else None, api.call_args_list

    def test_clean_comment_pinned_and_recognized(self):
        rc, verdict, calls = self.run_review(
            {"summary": "Looks good.", "findings": []}, [result()],
            raw={"model": "model", "thinking": "high", "total_cost_usd": 0.12})
        self.assertEqual((rc, verdict), (0, "clear"))
        self.assertEqual(calls[0].args[0], "repos/owner/repo/pulls/42/reviews")
        payload = calls[0].args[1]
        self.assertEqual(payload["event"], "COMMENT")
        self.assertEqual(payload["commit_id"], SHA)
        self.assertEqual(payload["body"],
                         "_Reviewer: `model` (`high`)_\n\n"
                         "**PR review: approved at `0123456789`** — no blocking findings.\n\n"
                         "Looks good.\n\n<sub>PR review (read-only) · [run](https://example/run) · $0.12</sub>")
        self.assertTrue(history.is_review(payload["body"]))

    def test_422_retries_without_commit_id(self):
        rc, verdict, calls = self.run_review(
            {"summary": "Fine", "findings": []},
            [result(1, stderr="HTTP 422"), result()])
        self.assertEqual((rc, verdict), (0, "clear"))
        self.assertEqual(len(calls), 2)
        first, second = (call.args[1] for call in calls)
        self.assertEqual(first["commit_id"], SHA)
        self.assertNotIn("commit_id", second)
        self.assertEqual({k: v for k, v in first.items() if k != "commit_id"}, second)
        self.assertTrue(history.is_review(second["body"]))
        self.assertNotIn("_Reviewer:", second["body"])
        self.assertNotIn(" · $", second["body"])

    def test_clean_post_failure_keeps_clear(self):
        for response in (result(1, stderr="HTTP 500"), OSError("gh missing")):
            with self.subTest(response=response):
                rc, verdict, calls = self.run_review(
                    {"summary": "Fine", "findings": []}, [response])
                self.assertEqual((rc, verdict), (0, "clear"))
                self.assertEqual(len(calls), 1)

    def test_fallback_head_and_invalid_sha(self):
        with mock.patch.object(post.subprocess, "run", side_effect=[result(1), result(stdout=SHA + "\n")]) as git:
            rc, verdict, calls = self.run_review(
                {"summary": "Fine", "findings": []}, [result()], env={"PR_HEAD_SHA": ""})
        self.assertEqual((rc, verdict), (0, "clear"))
        self.assertEqual(calls[0].args[1]["commit_id"], SHA)
        self.assertEqual(git.call_args_list[0].args[0], ["git", "rev-parse", "-q", "--verify", "HEAD^2"])
        self.assertEqual(git.call_args_list[1].args[0], ["git", "rev-parse", "HEAD"])
        _, _, calls = self.run_review({"summary": "Fine", "findings": []}, [result()],
                                      env={"PR_HEAD_SHA": "not-a-sha"})
        self.assertNotIn("commit_id", calls[0].args[1])

    def test_retry_failure_keeps_clear(self):
        rc, verdict, calls = self.run_review(
            {"summary": "Fine", "findings": []},
            [result(1, stderr="HTTP 422"), result(1, stderr="HTTP 500")])
        self.assertEqual((rc, verdict), (0, "clear"))
        self.assertEqual(len(calls), 2)

    def test_parent_head_fallback(self):
        with mock.patch.object(post.subprocess, "run", return_value=result(stdout=SHA + "\n")) as git:
            rc, verdict, calls = self.run_review(
                {"summary": "Fine", "findings": []}, [result()], env={"PR_HEAD_SHA": ""})
        self.assertEqual((rc, verdict), (0, "clear"))
        self.assertEqual(calls[0].args[1]["commit_id"], SHA)
        self.assertEqual(git.call_count, 1)

    def test_blocking_retry_without_inline_comments(self):
        finding = {"severity": "blocking", "title": "Bug", "path": "a.py", "line": 2}
        rc, verdict, calls = self.run_review(
            {"summary": "Fix this", "findings": [finding]}, [result(1), result()])
        self.assertEqual((rc, verdict), (0, "blocking"))
        self.assertIn("comments", calls[0].args[1])
        self.assertNotIn("comments", calls[1].args[1])
        self.assertIn("Bug", calls[1].args[1]["body"])

    def test_blocking_review(self):
        finding = {"severity": "blocking", "title": "Bug", "detail": "Broken", "path": "a.py", "line": 2}
        rc, verdict, calls = self.run_review({"summary": "Fix this", "findings": [finding]}, [result()])
        self.assertEqual((rc, verdict), (0, "blocking"))
        payload = calls[0].args[1]
        self.assertEqual(payload["event"], "COMMENT")
        self.assertIn("**Blocking**: **Bug**", payload["body"])
        self.assertEqual(payload["comments"][0]["line"], 2)
        self.assertTrue(history.is_review(payload["body"]))


if __name__ == "__main__":
    unittest.main()
