import unittest
from forge_links import issue_numbers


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
