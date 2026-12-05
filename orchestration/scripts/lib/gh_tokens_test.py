#!/usr/bin/env python3
"""Unit tests for scripts/lib/gh_tokens.py."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_tokens


class GhTokensTest(unittest.TestCase):
    def setUp(self):
        gh_tokens._read_token_disabled = False

    def test_is_read_gh_classifies_reads_and_writes(self):
        self.assertTrue(gh_tokens.is_read_gh(["api", "repos/faberlang/radix/issues/1"]))
        self.assertTrue(gh_tokens.is_read_gh(["api", "--paginate", "repos/faberlang/radix/issues"]))
        self.assertTrue(gh_tokens.is_read_gh(["api", "graphql", "-f", "query={ viewer { login } }", "-F", "n=1"]))
        self.assertTrue(gh_tokens.is_read_gh(["pr", "view", "10", "-R", "faberlang/radix"]))
        self.assertTrue(gh_tokens.is_read_gh(["issue", "list", "-R", "faberlang/radix"]))
        self.assertTrue(gh_tokens.is_read_gh(["pr", "diff", "10"]))

        self.assertFalse(gh_tokens.is_read_gh(["api", "-X", "POST", "repos/faberlang/radix/issues/1/labels", "-f", "labels[]=x"]))
        self.assertFalse(gh_tokens.is_read_gh(["api", "-XPOST", "repos/faberlang/radix/issues/1/labels"]))
        self.assertFalse(gh_tokens.is_read_gh(["api", "-XDELETE", "repos/faberlang/radix/issues/1/labels/x"]))
        self.assertFalse(gh_tokens.is_read_gh(["api", "repos/faberlang/radix/issues/1/labels", "-flabels[]=x"]))
        self.assertFalse(gh_tokens.is_read_gh(["api", "repos/faberlang/radix/issues/1/labels", "-Fissue_id=1"]))
        self.assertFalse(gh_tokens.is_read_gh(["api", "repos/faberlang/radix/issues/1/labels", "-f", "labels[]=x"]))
        self.assertFalse(gh_tokens.is_read_gh(["api", "-X", "DELETE", "repos/faberlang/radix/issues/1/labels/x"]))
        self.assertFalse(gh_tokens.is_read_gh(["api", "repos/faberlang/radix/issues/1", "--input", "-"]))
        self.assertFalse(gh_tokens.is_read_gh(["api", "graphql", "-f", "query=mutation { addLabel }"]))
        self.assertFalse(gh_tokens.is_read_gh(["api", "graphql", "-F", "query=mutation { addLabel }"]))
        self.assertFalse(gh_tokens.is_read_gh(["api", "graphql", "-F", "query=@mut.gql"]))
        self.assertFalse(gh_tokens.is_read_gh(["api", "graphql", "--field=query=@mut.gql"]))
        self.assertFalse(gh_tokens.is_read_gh(["issue", "create", "-R", "faberlang/radix"]))
        self.assertFalse(gh_tokens.is_read_gh(["issue", "comment", "1"]))
        self.assertFalse(gh_tokens.is_read_gh(["pr", "merge", "10"]))

    def test_read_token_used_for_reads_and_falls_back_on_403(self):
        calls = []

        def fake_run(cmd, **kwargs):
            tok = (kwargs.get("env") or os.environ).get("GH_TOKEN")
            calls.append((cmd, tok))
            if tok == "read-tok":
                return mock.Mock(returncode=1, stdout="", stderr="gh: Resource not accessible by integration (HTTP 403)")
            return mock.Mock(returncode=0, stdout='{"ok": true}', stderr="")

        with mock.patch.dict(os.environ, {"GH_READ_TOKEN": "read-tok", "GH_TOKEN": "app-tok"}, clear=False):
            with mock.patch.object(gh_tokens.subprocess, "run", side_effect=fake_run):
                out = gh_tokens.run_gh(["api", "repos/faberlang/radix/issues/1"])
                self.assertEqual(out, '{"ok": true}')
                self.assertEqual([t for _, t in calls], ["read-tok", "app-tok"])
                self.assertTrue(gh_tokens._read_token_disabled)

                # Subsequent call goes straight to app-tok without retrying read-tok.
                calls.clear()
                gh_tokens.run_gh(["api", "repos/faberlang/radix/issues/2"])
                self.assertEqual([t for _, t in calls], ["app-tok"])

    def test_scrub_env_removes_all_token_vars(self):
        env = gh_tokens.scrub_env({
            "PATH": "/usr/bin",
            "GH_TOKEN": "a",
            "GITHUB_TOKEN": "b",
            "GH_READ_TOKEN": "c",
            "APP_TOKEN": "d",
            "DISPATCH_TOKEN": "e",
        })
        self.assertEqual(env, {"PATH": "/usr/bin"})


if __name__ == "__main__":
    unittest.main()
