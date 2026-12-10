import subprocess
import unittest
from types import SimpleNamespace
from forge_links import filter_existing_issues, is_not_found_error, issue_numbers, strip_markdown_code


class IssueLinkTests(unittest.TestCase):
    def test_same_repo_text_urls_and_timeline(self):
        pr = {"number": 8, "title": "Fixes #2", "body": "Refs org/repo#3, other/repo#9, https://github.com/org/repo/issues/4 and #8"}
        timeline = [
            {"source": {"issue": {"number": 5, "repository_url": "https://api.github.com/repos/org/repo"}}},
            {"source": {"issue": {"number": 6, "repository_url": "https://api.github.com/repos/else/repo"}}},
            {"source": {"issue": {"number": 7, "repository_url": "https://api.github.com/repos/org/repo", "pull_request": {"url": "x"}}}},
            {"subject": {"type": "Issue", "url": "https://api.github.com/repos/org/repo/issues/12"}},
            {"subject": {"type": "PullRequest", "url": "https://api.github.com/repos/org/repo/issues/13"}},
        ]
        self.assertEqual(issue_numbers(pr, timeline, "org/repo"), [2, 3, 4, 5, 12])

    def test_ignores_inline_code_and_fenced_blocks(self):
        pr = {
            "number": 82,
            "title": "Render `#123` links safely (Fixes #10)",
            "body": (
                "Supports Markdown with `#123` linked to the issue and `` `#456` `` too.\n"
                "Inline triple backticks ```#789``` are also code.\n"
                "\n"
                "```markdown\n"
                "Fixes #200\n"
                "Refs org/repo#201\n"
                "```\n"
                "\n"
                "~~~\n"
                "https://github.com/org/repo/issues/202\n"
                "~~~\n"
                "\n"
                "> ```\n"
                "> Fixes #203\n"
                "> ```\n"
                "Refs #11\n"
            ),
        }
        self.assertEqual(issue_numbers(pr, [], "org/repo"), [10, 11])

    def test_unmatched_backtick_and_title_do_not_swallow_prose(self):
        pr = {
            "number": 82,
            "title": "Handle stray ` backtick",
            "body": (
                "First paragraph has an unmatched ` backtick.\n"
                "\n"
                "Second paragraph says Fixes #42 and has another stray ` backtick.\n"
            ),
        }
        self.assertEqual(issue_numbers(pr, [], "org/repo"), [42])

    def test_blockquote_ending_closes_fenced_block(self):
        text = "> ```\n> #100\nFixes #25\n"
        self.assertEqual(issue_numbers({"number": 1, "title": "", "body": text}, [], "org/repo"), [25])

    def test_deeper_blockquote_does_not_close_outer_fence(self):
        text = "> ```\n> > ```\n> #100\n> ```\n> Fixes #27\n"
        self.assertEqual(issue_numbers({"number": 1, "title": "", "body": text}, [], "org/repo"), [27])

    def test_list_item_fenced_blocks_do_not_invert_state(self):
        text = (
            "- ```markdown\n"
            "  Fixes #100\n"
            "  ```\n"
            "1. ~~~\n"
            "   Fixes #101\n"
            "   ~~~\n"
            "Refs #28\n"
        )
        self.assertEqual(issue_numbers({"number": 1, "title": "", "body": text}, [], "org/repo"), [28])

    def test_escaped_backticks_do_not_open_code_span(self):
        text = (
            r"Handle \` in prose (Fixes #29) and \` too." "\n"
            r"Escaped backslash before real code span: \\`#102` and Refs #30." "\n"
            r"Backslash inside code span closes normally: `#103\` and Fixes #31." "\n"
        )
        self.assertEqual(issue_numbers({"number": 1, "title": "", "body": text}, [], "org/repo"), [29, 30, 31])

    def test_nested_fence_lengths(self):
        text = "````md\n```\n#100\n```\n#101\n````\nFixes #26\n"
        self.assertEqual(issue_numbers({"number": 1, "title": "", "body": text}, [], "org/repo"), [26])

    def test_strip_markdown_code_handles_empty(self):
        self.assertEqual(strip_markdown_code(""), "")

    def test_is_not_found_error_strict_matching(self):
        self.assertTrue(is_not_found_error("gh: Not Found (HTTP 404)\n"))
        self.assertTrue(is_not_found_error("gh: This issue was deleted (HTTP 410)\n"))
        self.assertTrue(is_not_found_error('HTTP 404: {"message":"Not Found"}\n'))
        self.assertTrue(is_not_found_error('HTTP 410: {"message":"Gone"}\n'))
        # Non-404/410 errors must never be misclassified even if body text or an earlier line mentions HTTP 404.
        self.assertFalse(is_not_found_error('HTTP 500: {"message":"upstream HTTP 404"}\n'))
        self.assertFalse(is_not_found_error("HTTP 502: bad gateway\nHTTP 404: inner body\n"))
        self.assertFalse(is_not_found_error("HTTP 502: bad gateway\ngh: Not Found (HTTP 404)\n"))
        self.assertFalse(is_not_found_error("gh: outer (HTTP 404)\ngh: Internal Server Error (HTTP 500)\n"))
        self.assertFalse(is_not_found_error("gh: Internal Server Error (HTTP 500)\n"))
        self.assertFalse(is_not_found_error("gh: API rate limit exceeded (HTTP 403)\n"))
        self.assertFalse(is_not_found_error(""))

    def test_filter_existing_issues_skips_404_and_410(self):
        calls = []

        def fake_runner(cmd, **kwargs):
            calls.append(cmd)
            self.assertEqual(kwargs.get("timeout"), 60)
            endpoint = cmd[-1]
            if endpoint.endswith("/10"):
                return SimpleNamespace(returncode=0, stdout='{"number": 10}', stderr="")
            if endpoint.endswith("/123"):
                return SimpleNamespace(returncode=1, stdout='{"status":"404"}', stderr="gh: Not Found (HTTP 404)\n")
            if endpoint.endswith("/124"):
                return SimpleNamespace(returncode=1, stdout="", stderr='HTTP 410: {"message":"Gone"}\n')
            raise AssertionError(f"unexpected endpoint {endpoint}")

        existing, missing = filter_existing_issues("org/repo", [10, 123, 124], cli="shipyard", runner=fake_runner)
        self.assertEqual(existing, [10])
        self.assertEqual(missing, [123, 124])
        # 404/410 should not be retried.
        self.assertEqual(len(calls), 3)

    def test_filter_existing_issues_retries_then_raises_on_infra_error(self):
        attempts = {"10": 0, "11": 0, "12": 0}

        def fake_runner(cmd, **kwargs):
            num = cmd[-1].rsplit("/", 1)[-1]
            attempts[num] += 1
            if num == "10" and attempts[num] == 2:
                return SimpleNamespace(returncode=0, stdout='{"number": 10}', stderr="")
            if num == "12":
                raise subprocess.TimeoutExpired(cmd=cmd, timeout=60)
            return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502: Bad Gateway\n")

        existing, missing = filter_existing_issues("org/repo", [10], cli="shipyard", runner=fake_runner)
        self.assertEqual(existing, [10])
        self.assertEqual(missing, [])
        self.assertEqual(attempts["10"], 2)

        with self.assertRaisesRegex(RuntimeError, "could not verify #11"):
            filter_existing_issues("org/repo", [11], cli="shipyard", runner=fake_runner)
        self.assertEqual(attempts["11"], 2)

        with self.assertRaisesRegex(RuntimeError, "could not verify #12"):
            filter_existing_issues("org/repo", [12], cli="shipyard", runner=fake_runner)
        self.assertEqual(attempts["12"], 2)


if __name__ == "__main__":
    unittest.main()
