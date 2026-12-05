"""REST migration coverage for audit context and filing."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest import mock

with mock.patch.dict(os.environ, {"REPO": "org/repo"}):
    loader = importlib.machinery.SourceFileLoader("run_audit", str(Path(__file__).with_name("run-audit")))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    audit = importlib.util.module_from_spec(spec)
    loader.exec_module(audit)


class AuditRestTests(unittest.TestCase):
    def test_context_uses_rest_diff_and_timeline(self):
        calls = []
        def gh(*args, **kwargs):
            calls.append(args)
            endpoint = next((a for a in args if isinstance(a, str) and a.startswith("repos/")), "")
            if endpoint.endswith("/pulls/10/comments"):
                return "[[]]"
            if "Accept: application/vnd.github.diff" in args:
                return "diff --git a/a b/a\n+line\n"
            if endpoint.endswith("/pulls/10"):
                return json.dumps({"number": 10, "title": "Fix", "body": "", "user": {"login": "dev"}, "merge_commit_sha": "abc"})
            if endpoint.endswith("/issues/4"):
                return json.dumps({"number": 4, "title": "Issue", "body": "body", "state": "open", "labels": []})
            raise AssertionError(args)
        def pages(path):
            if "timeline" in path:
                return [{"source": {"issue": {"number": 4, "repository_url": "https://api.github.com/repos/org/repo"}}}]
            if "/reviews?" in path:
                return [{"user": {"login": "reviewer"}, "body": "reviewed", "state": "APPROVED"}]
            if "/issues/4/comments?" in path:
                return [{"user": {"login": "maintainer"}, "body": "Ruling: do it", "created_at": "today"}]
            raise AssertionError(path)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(audit, "gh", side_effect=gh), mock.patch.object(audit, "pages", side_effect=pages):
            pr, nums, diff, _, issues, reviews = audit.gather_pr_context(10, tmp)
        self.assertEqual(nums, [4])
        self.assertEqual(pr["author"]["login"], "dev")
        self.assertIn("+line", diff)
        self.assertIn("Ruling: do it", issues)
        self.assertIn("reviewer", reviews)
        self.assertTrue(all(c[0] == "api" for c in calls))

    def test_recent_merged_and_open_index_are_bounded(self):
        now = "2026-01-02T00:00:00Z"
        old = "2026-01-01T00:00:00Z"
        recent = {"number": 10, "title": "merged", "updated_at": now, "merged_at": now, "merge_commit_sha": "abc"}
        stale = {"number": 11, "title": "old", "updated_at": old, "merged_at": old}
        from datetime import datetime, timezone
        cutoff = datetime(2026, 1, 1, 12, tzinfo=timezone.utc).timestamp()
        with mock.patch.object(audit, "list_pages", return_value=iter([[recent, stale]])):
            self.assertEqual([p["number"] for p in audit.recent_merged_prs(cutoff)], [10])
        issues = [{"number": n, "title": "issue", "labels": []} for n in range(350)]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(audit, "list_pages", return_value=iter([issues[:200], issues[200:]])):
            dest = Path(tmp) / "index"
            audit.fetch_open_issues_index(dest)
            self.assertEqual(len(dest.read_text().splitlines()), 302)
            self.assertNotIn("#300 ", dest.read_text())

    def test_main_files_and_labels_via_rest_including_partial_failure(self):
        for fail_second in (False, True):
            with self.subTest(fail_second=fail_second), tempfile.TemporaryDirectory() as tmp:
                now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                prs = [{"number": 10, "title": "PR", "merged_at": now, "merge_commit_sha": "abc", "labels": []}]
                calls = []
                def gh(*args, **kwargs):
                    calls.append(args)
                    if f"repos/{audit.REPO}/issues" in args:
                        count = sum(f"repos/{audit.REPO}/issues" in call for call in calls)
                        if fail_second and count == 2:
                            raise RuntimeError("write failed")
                        return json.dumps({"number": 40 + count})
                    return "{}"
                def run(cmd, **kwargs):
                    Path(cmd[-1]).write_text(json.dumps({"structured_output": {"verdict": "findings", "summary": "bugs", "findings": [
                        {"title": "one", "body": "body one"}, {"title": "two", "body": "body two"}]}}))
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                pr = {"number": 10, "title": "PR", "author": {}, "mergedAt": now, "mergeCommit": {"oid": "abc"}}
                context = (pr, [4], "diff", "diff-file", "issues", "reviews")
                with mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}), \
                     mock.patch.object(audit, "gh", side_effect=gh), \
                     mock.patch.object(audit, "recent_merged_prs", return_value=[audit.pr_shape(p) for p in prs]), \
                     mock.patch.object(audit, "fetch_open_issues_index"), \
                     mock.patch.object(audit, "merge_commit_in_head", return_value=True), \
                     mock.patch.object(audit, "gather_pr_context", return_value=context), \
                     mock.patch.object(audit.prompts, "compose_role_overlay", return_value=""), \
                     mock.patch.object(audit.tempfile, "mkdtemp", return_value=tmp), \
                     mock.patch.object(audit.subprocess, "check_output", return_value="sha"), \
                     mock.patch.object(audit.subprocess, "run", side_effect=run):
                    audit.main()
                self.assertTrue(all(c[0] == "api" for c in calls))
                issue_calls = [c for c in calls if f"repos/{audit.REPO}/issues" in c]
                self.assertEqual(len(issue_calls), 2)
                self.assertIn("labels[]=status:triage", issue_calls[0])
                self.assertTrue(any(f"repos/{audit.REPO}/issues/10/labels" in c and "labels[]=audited" in c for c in calls))
                comments = [c for c in calls if f"repos/{audit.REPO}/issues/10/comments" in c]
                self.assertEqual(len(comments), 0 if fail_second else 1)
