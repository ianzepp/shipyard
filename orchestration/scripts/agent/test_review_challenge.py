import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

os.environ["REPO"] = "org/repo"
SCRIPT = Path(__file__).with_name("review-challenge")
loader = importlib.machinery.SourceFileLoader("review_challenge", str(SCRIPT))
spec = importlib.util.spec_from_loader(loader.name, loader)
runner = importlib.util.module_from_spec(spec)
loader.exec_module(runner)

HEAD = "a" * 40
PR = {"number": 9, "state": "open", "head": {"sha": HEAD, "repo": {"full_name": "org/repo"}},
      "user": {"login": "bot"}}


class ReviewChallengeTest(unittest.TestCase):
    def args(self, directory, text):
        path = Path(directory) / ".shipyard-challenge.json"
        path.write_text(text)
        out = Path(directory) / "out.md"
        return type("Args", (), {"file": str(path), "round": "2", "branch": "shipyard/issue-4",
                                 "markdown_out": str(out), "issue": "4", "repo": "org/repo"})

    def test_valid_challenge_is_accepted_on_fix_round(self):
        with tempfile.TemporaryDirectory() as td:
            args = self.args(td, json.dumps({"findings": [{"finding": "scope", "evidence": "README:1"}]}))
            with mock.patch.object(runner, "gh_json", side_effect=lambda *a: [PR] if "pulls?state=open" in a[1] else [[]]), \
                 mock.patch.object(runner, "trusted", return_value=True), \
                 mock.patch.object(runner, "blocking_reviews", return_value=[{"body": "blocking"}]):
                result = runner.check(args)
            self.assertTrue(result["eligible"])
            self.assertEqual(result["pr"], 9)
            self.assertIn("Challenged pr-review findings", Path(args.markdown_out).read_text())

    def test_untrusted_pull_request_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            args = self.args(td, json.dumps({"findings": [{"finding": "scope", "evidence": "README:1"}]}))
            with mock.patch.object(runner, "gh_json", return_value=[PR]), \
                 mock.patch.object(runner, "trusted", return_value=False), \
                 mock.patch.object(runner, "blocking_reviews", return_value=[{"body": "blocking"}]):
                result = runner.check(args)
            self.assertFalse(result["eligible"])
            self.assertIn("not trusted", result["reason"])

    def test_second_challenge_and_invalid_files_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            args = self.args(td, json.dumps({"findings": [{"finding": "scope", "evidence": "README:1"}]}))
            verdict = {"body": f"<!-- judge-verdict sha:{HEAD} pr:9 -->", "user": {"login": "bot"}}
            with mock.patch.object(runner, "gh_json", side_effect=lambda *a: [PR] if "pulls?state=open" in a[1] else [[verdict]]), \
                 mock.patch.object(runner, "trusted", return_value=True), \
                 mock.patch.object(runner, "blocking_reviews", return_value=[{"body": "blocking"}]):
                self.assertFalse(runner.check(args)["eligible"])
            args.round = "1"
            with mock.patch.object(runner, "gh_json", side_effect=lambda *a: [PR] if "pulls?state=open" in a[1] else [[]]), \
                 mock.patch.object(runner, "trusted", return_value=True), \
                 mock.patch.object(runner, "blocking_reviews", return_value=[{"body": "blocking"}]):
                self.assertFalse(runner.check(args)["eligible"])
            bad = self.args(td, "{}")
            self.assertFalse(runner.check(bad)["eligible"])


if __name__ == "__main__":
    unittest.main()
