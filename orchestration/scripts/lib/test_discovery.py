import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orchestration.scripts.lib import config, discovery


def issue(number, *labels, repo="Owner/Repo"):
    return {"number": number, "labels": [{"name": name} for name in labels],
            "repository_url": "https://api.github.com/repos/" + repo}


class DiscoveryTests(unittest.TestCase):
    def lookup(self, responses, **kwargs):
        calls = []
        def api(path):
            calls.append(path)
            value = responses[path]
            if isinstance(value, Exception):
                raise value
            return value
        result = discovery.is_discovery("owner/repo", 1, api, **kwargs)
        return result, calls

    def test_direct_supplied_label_needs_no_api(self):
        result, calls = self.lookup({}, issue={"labels": ["discovery"]})
        self.assertTrue(result)
        self.assertEqual(calls, [])

    def test_direct_fetched_and_inherited(self):
        base = "repos/owner/repo/issues/"
        for responses, expected_calls in [
            ({base + "1": issue(1, "discovery")}, [base + "1"]),
            ({base + "1": issue(1), base + "1/parent": issue(2, "discovery")}, [base + "1", base + "1/parent"]),
            ({base + "1": issue(1), base + "1/parent": issue(2), base + "2/parent": issue(3, "discovery")}, [base + "1", base + "1/parent", base + "2/parent"]),
        ]:
            with self.subTest(responses=responses):
                result, calls = self.lookup(responses)
                self.assertTrue(result)
                self.assertEqual(calls, expected_calls)

    def test_404_only_from_parent_terminates(self):
        result, calls = self.lookup({"repos/owner/repo/issues/1/parent": RuntimeError("gh: HTTP 404: Not Found")}, issue=issue(1))
        self.assertFalse(result)
        self.assertEqual(len(calls), 1)
        with self.assertRaises(discovery.DiscoveryLookupError):
            self.lookup({"repos/owner/repo/issues/1": RuntimeError("HTTP 404")})

    def test_cross_repo_parent_ignored_even_when_labeled(self):
        result, calls = self.lookup({"repos/owner/repo/issues/1/parent": issue(2, "discovery", repo="other/repo")}, issue=issue(1))
        self.assertFalse(result)
        self.assertEqual(len(calls), 1)

    def test_malformed_repository_urls_fail_closed(self):
        path = "repos/owner/repo/issues/1/parent"
        for url in ["not-a-url", "https://api.github.com/repos/other", "https://api.github.com/repos/other/repo?x=1", "https://api.github.com:bad/repos/other/repo", "https://user@api.github.com/repos/other/repo"]:
            with self.subTest(url=url), self.assertRaisesRegex(discovery.DiscoveryLookupError, "repository URL"):
                self.lookup({path: issue(2) | {"repository_url": url}}, issue=issue(1))

    def test_cycle_and_depth_overflow(self):
        base = "repos/owner/repo/issues/"
        with self.assertRaisesRegex(discovery.DiscoveryLookupError, "cycle"):
            self.lookup({base + "1/parent": issue(2), base + "2/parent": issue(1)}, issue=issue(1))
        with self.assertRaisesRegex(discovery.DiscoveryLookupError, "depth"):
            self.lookup({base + "1/parent": issue(2), base + "2/parent": issue(3, "discovery")}, issue=issue(1), max_depth=1)
        result, _ = self.lookup({base + "1/parent": issue(2, "discovery")}, issue=issue(1), max_depth=1)
        self.assertTrue(result)

    def test_errors_and_malformed_responses_fail_closed(self):
        path = "repos/owner/repo/issues/1/parent"
        for response in [RuntimeError("HTTP 403"), RuntimeError("connection lost"), None, {}, issue(2) | {"labels": None}, issue(2) | {"repository_url": 3}]:
            with self.subTest(response=response), self.assertRaises(discovery.DiscoveryLookupError):
                self.lookup({path: response}, issue=issue(1))
        with self.assertRaises(discovery.DiscoveryLookupError):
            self.lookup({"repos/owner/repo/issues/1": issue(2)})

    def test_default_adapter_and_parse_error(self):
        with patch.object(discovery.gh_tokens, "run_gh", return_value=json.dumps(issue(1, "discovery"))) as run:
            self.assertTrue(discovery.is_discovery("owner/repo", 1))
            run.assert_called_once_with(["api", "repos/owner/repo/issues/1"])
        with patch.object(discovery.gh_tokens, "run_gh", return_value="bad json"):
            with self.assertRaises(discovery.DiscoveryLookupError):
                discovery.is_discovery("owner/repo", 1)

    def test_not_a_default_skip_label(self):
        self.assertNotIn("discovery", config.DEFAULT_SKIP_LABELS)
        with patch.dict(os.environ, {"SHIPYARD_SKIP_LABELS": ""}):
            self.assertNotIn("discovery", config.skip_labels(cfg={}))

    def test_cli_with_default_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            cli = Path(tmp) / "shipyard"
            cli.write_text("#!/bin/sh\ncase \"$2\" in\n"
                           "  */parent) echo 'HTTP 404: Not Found' >&2; exit 1;;\n"
                           "esac\n"
                           "case \"$DISCOVERY_TEST_MODE\" in\n"
                           "  true) echo '{\"number\":1,\"labels\":[{\"name\":\"discovery\"}]}' ;;\n"
                           "  false) echo '{\"number\":1,\"labels\":[]}' ;;\n"
                           "  error) echo 'HTTP 403: Forbidden' >&2; exit 1 ;;\n"
                           "esac\n")
            cli.chmod(0o755)
            for mode, code in [("true", 0), ("false", 1), ("error", 2)]:
                env = dict(os.environ, SHIPYARD_CLI=str(cli), DISCOVERY_TEST_MODE=mode)
                proc = subprocess.run([sys.executable, discovery.__file__, "owner/repo", "1"],
                                      env=env, capture_output=True, text=True)
                self.assertEqual(proc.returncode, code, proc.stderr)
                if code == 2:
                    self.assertIn("HTTP 403", proc.stderr)

    def test_cli_codes(self):
        for value, expected in [(True, 0), (False, 1), (discovery.DiscoveryLookupError("failure"), 2)]:
            with self.subTest(value=value), patch.object(discovery, "is_discovery", side_effect=value if isinstance(value, Exception) else None, return_value=value):
                with contextlib.redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(discovery.main(["owner/repo", "1"]), expected)
                if expected == 2:
                    self.assertIn("failure", stderr.getvalue())
        script = Path(discovery.__file__)
        proc = subprocess.run([sys.executable, str(script), "bad"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("usage", proc.stderr)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(discovery.main(["owner/repo", "nope"]), 2)


if __name__ == "__main__":
    unittest.main()
