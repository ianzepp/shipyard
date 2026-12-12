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
        self.assertEqual(payload["commit_id"], SHA)
        self.assertIn("**Blocking**: **Bug**", payload["body"])
        self.assertEqual(payload["comments"][0]["line"], 2)
        self.assertTrue(history.is_review(payload["body"]))

    def test_clean_review_renders_capped_non_binding_suggestions_without_filing_issues(self):
        suggestions = [
            {"severity": "suggestion", "title": f"Simplify {i}", "detail": f"Drop wrapper {i}.", "path": "a.py", "line": i}
            for i in range(1, 5)
        ]
        rc, verdict, calls = self.run_review(
            {"summary": "Works cleanly.", "findings": suggestions}, [result()]
        )
        self.assertEqual((rc, verdict), (0, "clear"))
        # Only 1 API call (the PR review itself) — zero issues filed.
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].args[0], "repos/owner/repo/pulls/42/reviews")
        body = calls[0].args[1]["body"]
        self.assertIn("### Non-binding simplification notes", body)
        self.assertIn("- **Suggestion**: **Simplify 1** — Drop wrapper 1. (`a.py:1`)", body)
        self.assertIn("- **Suggestion**: **Simplify 3** — Drop wrapper 3. (`a.py:3`)", body)
        self.assertNotIn("Simplify 4", body)
        self.assertTrue(history.is_review(body))

    def test_blocking_review_includes_suggestions_and_preserves_commit_id_on_inline_422(self):
        findings = [
            {"severity": "blocking", "title": "Bug", "detail": "Line one\nLine two", "path": "a.py", "line": 2},
            {"severity": "suggestion", "title": "Collapse branch", "detail": "Single guard suffices.", "path": "a.py", "line": 9},
        ]
        # 2-step retry: Call 1 fails 422 due to inline line -> Call 2 drops comments, KEEPS commit_id.
        rc, verdict, calls = self.run_review(
            {"summary": "Fix bug.", "findings": findings},
            [result(1, stderr="HTTP 422"), result()],
        )
        self.assertEqual((rc, verdict), (0, "blocking"))
        self.assertEqual(len(calls), 2)
        first, second = (c.args[1] for c in calls)
        self.assertEqual(first["commit_id"], SHA)
        self.assertEqual(len(first["comments"]), 1)
        self.assertEqual(second["commit_id"], SHA)
        self.assertNotIn("comments", second)
        self.assertIn("- **Blocking**: **Bug** — Line one Line two (`a.py:2`)", second["body"])
        self.assertIn("### Non-binding simplification notes", second["body"])
        self.assertIn("Collapse branch", second["body"])

        # 3-step retry: stale commit_id causes Call 2 to also 422 -> Call 3 drops commit_id.
        rc3, verdict3, calls3 = self.run_review(
            {"summary": "Fix bug.", "findings": findings},
            [result(1, stderr="HTTP 422"), result(1, stderr="HTTP 422"), result()],
        )
        self.assertEqual((rc3, verdict3), (0, "blocking"))
        self.assertEqual(len(calls3), 3)
        self.assertEqual(calls3[1].args[1]["commit_id"], SHA)
        self.assertNotIn("commit_id", calls3[2].args[1])

    def test_followup_and_suggestion_files_only_followup(self):
        findings = [
            {"severity": "follow-up", "title": "Edge case", "detail": "Handle empty input.", "path": "a.py", "line": 4},
            {"severity": "suggestion", "title": "Drop helper", "detail": "Inline one-liner.", "path": "a.py", "line": 8},
        ]
        with mock.patch.object(post.subprocess, "run", return_value=result(stdout="")):
            rc, verdict, calls = self.run_review(
                {"summary": "Good.", "findings": findings},
                [result(stdout='{"number": 99}'), result()], env={"APP_TOKEN": "mock-app"},
            )
        self.assertEqual((rc, verdict), (0, "clear"))
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].args[0], "repos/owner/repo/issues")
        self.assertIn("follow-up: Edge case", calls[0].args[1]["title"])
        self.assertEqual(calls[0].args[1]["labels"], ["status:triage"])
        self.assertEqual(calls[0].kwargs["token"], "mock-app")
        self.assertIn("<!-- pr-followup pr:42 key:", calls[0].args[1]["body"])
        self.assertEqual(calls[1].args[0], "repos/owner/repo/pulls/42/reviews")
        self.assertIn("Drop helper", calls[1].args[1]["body"])

    def test_mixed_review_queues_each_distinct_followup_once(self):
        followup = {"severity": "follow-up", "title": "Edge", "detail": "Check empty input."}
        findings = [followup, followup, dict(followup, title="Second"),
                    {"severity": "blocking", "title": "Bug", "detail": "Fix crash."}]
        data = {"summary": "Fix crash.", "findings": findings}
        with mock.patch.object(post.subprocess, "run", return_value=result(stdout="")):
            rc, verdict, calls = self.run_review(data, [result(stdout="{}"), result(stdout="{}"), result()])
        self.assertEqual((rc, verdict), (0, "blocking"))
        self.assertEqual(len(calls), 3)
        for call in calls[:2]:
            self.assertEqual(call.args[0], "repos/owner/repo/issues")
            self.assertEqual(call.args[1]["labels"], ["status:triage"])
        existing = "\n".join(call.args[1]["body"] for call in calls[:2])
        with mock.patch.object(post.subprocess, "run", return_value=result(stdout=existing)):
            rc, verdict, repeated = self.run_review(data, [result()])
        self.assertEqual((rc, verdict), (0, "blocking"))
        self.assertEqual([c.args[0] for c in repeated], ["repos/owner/repo/pulls/42/reviews"])

    def test_review_history_trust_dedup_last_sha_and_api_error(self):
        sha1 = "a" * 40
        sha2 = "b" * 40
        reviews = [
            {
                "id": 1,
                "commit_id": sha1,
                "author_association": "NONE",
                "user": {"login": "random-outsider[bot]"},
                "body": "**PR review: approved at `aaaaaaaaaa`** — spoofed",
            },
            {
                "id": 10,
                "commit_id": sha1,
                # Missing user/author_association must fail closed.
                "body": "**PR review: approved at `aaaaaaaaaa`** — anonymous-spoof",
            },
            {
                "id": 2,
                "commit_id": sha1,
                "author_association": "NONE",
                "user": {"login": "shipyard-agents[bot]"},
                "body": (
                    "_Reviewer: `m` (`medium`)_\n\n"
                    "**PR review: 1 blocking** — this holds the merge.\n\n"
                    "- **Blocking**: **Bug** — Fix it (`a.py:2`)\n\n"
                    "### Non-binding simplification notes\n\n"
                    "- **Suggestion**: **Simplify** — Drop wrapper (`a.py:5`)"
                ),
            },
            {
                "id": 3,
                "commit_id": sha2,
                "author_association": "CONTRIBUTOR",
                "user": {"login": "collab-dev"},
                "body": "**PR review: approved at `bbbbbbbbbb`** — no blocking findings.",
            },
            {
                "id": 4,
                "commit_id": "not-a-sha",
                "author_association": "MEMBER",
                "user": {"login": "maintainer"},
                "body": "**PR review: approved at `not-a-sha`** — no blocking findings.",
            },
        ]
        comments = [
            # Duplicate of top-level blocking line on review 2 (should be deduplicated).
            {
                "pull_request_review_id": 2,
                "path": "a.py",
                "line": 2,
                "body": "**Blocking**: **Bug**\n\nFix it",
            },
            # Distinct inline-only comment (should be preserved).
            {
                "pull_request_review_id": 2,
                "path": "b.py",
                "line": 9,
                "body": "**Blocking**: **Second bug**\n\nAlso fix b.py",
            },
        ]

        perm_calls = []

        def fake_perm(cmd, **kwargs):
            perm_calls.append(cmd)
            endpoint = cmd[2]
            if "random-outsider%5Bbot%5D" in endpoint:
                return result(1, stderr="HTTP 404 Not Found")
            if "collab-dev" in endpoint:
                return result(0, stdout='{"permission": "write"}')
            return result(1, stderr="HTTP 404 Not Found")

        with mock.patch.object(history.shipyard_config, "trusted_bots", return_value={"shipyard-agents[bot]"}), \
             mock.patch.object(history.subprocess, "run", side_effect=fake_perm):
            matched = history.filter_reviews(reviews, repo="owner/repo")
            rendered = history._render_filtered(matched, comments)
            last_sha = history._last_commit_filtered(matched)

        # Untrusted [bot] login was URL-encoded and rejected; anonymous review failed closed.
        self.assertTrue(any("random-outsider%5Bbot%5D" in c[2] for c in perm_calls))
        self.assertEqual(len(perm_calls), 2)
        self.assertNotIn("spoofed", rendered)
        self.assertNotIn("anonymous-spoof", rendered)
        self.assertEqual(rendered.count("**Blocking**: **Bug**"), 1)
        self.assertIn("**Blocking**: **Second bug**", rendered)
        self.assertIn("**Suggestion**: **Simplify**", rendered)
        # Review 4 had invalid commit_id, so last_review_commit falls back to review 3's valid SHA.
        self.assertEqual(last_sha, sha2)

        # Transient 500 on collaborator check propagates as RuntimeError (never silently drops reviews).
        with mock.patch.object(history.shipyard_config, "trusted_bots", return_value=set()), \
             mock.patch.object(history.subprocess, "run", return_value=result(1, stderr="HTTP 500")):
            with self.assertRaises(RuntimeError):
                history.filter_reviews([reviews[3]], repo="owner/repo")

        # API fetch failure in items() raises RuntimeError.
        with mock.patch.object(history.subprocess, "run", return_value=result(1, stderr="HTTP 500")):
            with self.assertRaises(RuntimeError):
                history.items("pulls/42/reviews", "owner/repo")

    def test_review_history_cli_json_filters_once(self):
        sha = "c" * 40
        reviews = [
            {
                "id": 7,
                "commit_id": sha,
                "author_association": "CONTRIBUTOR",
                "user": {"login": "dev"},
                "body": "**PR review: approved at `cccccccccc`** — no blocking findings.",
            }
        ]
        perm_calls = []

        def fake_run(cmd, **kwargs):
            joined = " ".join(cmd)
            if "pulls/42/reviews" in joined:
                return result(0, stdout=json.dumps(reviews[0]) + "\n")
            if "pulls/42/comments" in joined:
                return result(0, stdout="")
            perm_calls.append(cmd)
            return result(0, stdout='{"permission": "write"}')

        buf = []
        with mock.patch.object(history.shipyard_config, "trusted_bots", return_value=set()), \
             mock.patch.object(history.subprocess, "run", side_effect=fake_run), \
             mock.patch.object(sys, "argv", ["review-history.py", "--json", "42", "owner/repo"]), \
             mock.patch("builtins.print", side_effect=lambda s: buf.append(s)):
            history.main()

        payload = json.loads("".join(buf))
        self.assertEqual(payload["last_sha"], sha)
        self.assertEqual(payload["rounds"], 1)
        self.assertIn("Round 1", payload["history"])
        self.assertEqual(len(perm_calls), 1)

    def test_blocking_finding_renders_snippet_in_body_and_inline(self):
        sha = "d" * 40
        payload = {
            "structured_output": {
                "summary": "Missing include_disabled breaks unified lookup.",
                "findings": [
                    {
                        "severity": "blocking",
                        "path": "scripts/claimed/run-status-claimed.py",
                        "line": 184,
                        "title": "Materialize unified models.toml before iterating",
                        "detail": "In `active_runs_in_repo`, iterating unified `cfg['models']` yields string keys and raises `AttributeError`. Materialize via `materialize_legacy_view` and add a unified TOML test.",
                        "snippet": "```python\nraw = tomllib.loads(MODELS_TOML.read_text())\ncfg = models.materialize_legacy_view(raw, include_disabled=True)\n```",
                    }
                ],
            },
            "model": "gemini/gemini-4-hydrogen",
            "thinking": "low",
        }
        posted = []

        def fake_run(cmd, input=None, **kwargs):
            posted.append(json.loads(input))
            return result(0, stdout="{}")

        with tempfile.TemporaryDirectory() as td:
            ans = Path(td) / "ans.json"
            verdict = Path(td) / "verdict"
            ans.write_text(json.dumps(payload))
            env = {
                **os.environ,
                "REPO": "owner/repo",
                "PR_HEAD_SHA": sha,
                "RUN_URL": "https://example.test/run/1",
                "VERDICT_FILE": str(verdict),
            }
            with mock.patch.dict(os.environ, env, clear=True), \
                 mock.patch.object(sys, "argv", ["post-review", str(ans), "77"]), \
                 mock.patch.object(post.subprocess, "run", side_effect=fake_run):
                self.assertEqual(post.main(), 0)

        self.assertEqual(len(posted), 1)
        review_body = posted[0]["body"]
        self.assertIn("  ```python\n  raw = tomllib.loads(MODELS_TOML.read_text())\n  cfg = models.materialize_legacy_view(raw, include_disabled=True)\n  ```", review_body)
        # Outer fences stripped cleanly (no double fencing).
        self.assertNotIn("```python\n```python", review_body)
        # Inline comment also carries the fenced code block.
        inline_body = posted[0]["comments"][0]["body"]
        self.assertIn("```python\nraw = tomllib.loads(MODELS_TOML.read_text())", inline_body)
        # review-history still parses the concise single-line summary cleanly.
        rendered = history._render_filtered(
            [{"id": 1, "commit_id": sha, "body": review_body}],
            [],
        )
        self.assertIn("- **Blocking**: **Materialize unified models.toml before iterating**", rendered)


if __name__ == "__main__":
    unittest.main()
