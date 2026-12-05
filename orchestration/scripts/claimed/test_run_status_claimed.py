import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class ClaimedDispatchTests(unittest.TestCase):
    def test_workflow_passes_availability_for_both_chaining_token_sources(self):
        workflow = (Path(__file__).resolve().parents[3] / ".github/workflows/shipyard-status-claimed.yml").read_text()
        self.assertIn("GH_TOKEN: ${{ steps.app-token.outputs.token || secrets.AGENT_TOKEN || github.token }}", workflow)
        self.assertIn("CHAINING_TOKEN_AVAILABLE: ${{ (steps.app-token.outputs.token != '' || secrets.AGENT_TOKEN != '') && '1' || '0' }}", workflow)

    def test_dispatch_ci_tracks_chaining_token_availability(self):
        with mock.patch.dict(os.environ, {"REPO": "example/app", "ISSUE": "1"}):
            path = Path(__file__).with_name("run-status-claimed")
            loader = importlib.machinery.SourceFileLoader("claimed_test_mod", str(path))
            spec = importlib.util.spec_from_loader(loader.name, loader)
            claimed = importlib.util.module_from_spec(spec)
            loader.exec_module(claimed)

        issue = {"state": "open", "labels": [{"name": "status:claimed"}, {"name": "agent:t2"}]}
        for available, expected in (("0", "1"), ("1", "0"), ("", "1")):
            with self.subTest(available=available), tempfile.TemporaryDirectory() as td:
                runner = Path(td) / "runner"
                runner.write_text("#!/bin/bash\n")
                env = {"GH_TOKEN": "token", "GH_READ_TOKEN": "read", "APP_TOKEN": "app", "RUNNER_TEMP": td,
                       "CHAINING_TOKEN_AVAILABLE": available}
                with mock.patch.dict(os.environ, env, clear=True), \
                     mock.patch.object(claimed, "AGENT_SCRIPT", runner), \
                     mock.patch.object(claimed, "MODELS_TOML", Path(td) / "missing"), \
                     mock.patch.object(claimed, "gh_json", side_effect=[{"private": True}, issue]), \
                     mock.patch.object(claimed, "has_open_pr", return_value=False), \
                     mock.patch.object(claimed, "active_runs_in_repo", return_value=(set(), {}, {})), \
                     mock.patch.object(claimed, "maybe_route_rejection"), \
                     mock.patch.object(claimed.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
                    self.assertEqual(claimed.main(), 0)
                child_env = run.call_args.kwargs["env"]
                self.assertEqual(child_env["DISPATCH_CI"], expected)
                self.assertNotIn("GH_READ_TOKEN", child_env)
                self.assertNotIn("APP_TOKEN", child_env)


if __name__ == "__main__":
    unittest.main()
