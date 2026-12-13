import importlib.machinery
import importlib.util
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent


class PlanDiscoveryTests(unittest.TestCase):
    def test_unruled_gate_parks_without_human(self):
        os.environ.setdefault("SHIPYARD_ORG_CONFIG_DIR", tempfile.gettempdir())
        os.environ.setdefault("REPO", "example/app")
        os.environ.setdefault("ISSUE", "1")
        loader = importlib.machinery.SourceFileLoader("plan_gate_test", str(HERE / "run-status-plan"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        issue = {"labels": [{"name": mod.GATE_LABEL}, {"name": "status:plan"}, {"name": "status:auto"}]}
        with mock.patch.object(mod, "gh_json", return_value=issue), mock.patch.object(mod, "add_labels") as add, mock.patch.object(mod, "remove_labels") as remove:
            self.assertIn("parked", mod.apply_labels())
        add.assert_called_once_with(["status:parked"], {mod.GATE_LABEL, "status:plan", "status:auto"})
        self.assertIn("status:plan", remove.call_args.args[0])
        self.assertIn("status:auto", remove.call_args.args[0])
        self.assertNotIn(mod.GATE_LABEL, remove.call_args.args[0])

    def test_discovery_prompts_and_lookup_failure(self):
        os.environ.setdefault("SHIPYARD_ORG_CONFIG_DIR", tempfile.gettempdir())
        os.environ.setdefault("REPO", "example/app")
        os.environ.setdefault("ISSUE", "1")
        loader = importlib.machinery.SourceFileLoader("plan_discovery_test", str(HERE / "run-status-plan"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        for mode in ("direct", "inherited", "ordinary", "error"):
            with self.subTest(mode=mode):
                issue = {"number": 1, "state": "open", "body": "",
                         "labels": [{"name": "status:plan"}] + ([{"name": "discovery"}] if mode == "direct" else [])}
                prompts_seen = []
                def gh_json(*args, **kwargs):
                    path = args[-1]
                    if path == "repos/example/app":
                        return {"private": True}
                    if path.endswith("/parent"):
                        if mode == "inherited":
                            return {"number": 2, "labels": [{"name": "discovery"}]}
                        raise RuntimeError("HTTP 503" if mode == "error" else "HTTP 404")
                    return issue
                def run(args, **kwargs):
                    if "--role" in args:
                        prompts_seen.append(Path(args[args.index("--raw") + 1]).read_text())
                        return SimpleNamespace(returncode=1, stdout="", stderr="")
                    return SimpleNamespace(returncode=1 if args[1].endswith("/ruling") else 0, stdout="issue thread", stderr="")
                with mock.patch.object(mod, "REPO", "example/app"), mock.patch.object(mod, "ISSUE", 1), \
                     mock.patch.object(mod, "EVENT_NAME", "issues"), mock.patch.object(mod, "MODELS_TOML", Path("/nonexistent-models-toml")), \
                     mock.patch.object(mod, "gh_json", side_effect=gh_json), mock.patch.object(mod, "has_open_pr", return_value=False), \
                     mock.patch.object(mod, "post_infra_failure", return_value=2) as failure, \
                     mock.patch.object(mod.subprocess, "check_output", return_value="abc"), \
                     mock.patch.object(mod.subprocess, "run", side_effect=run), \
                     mock.patch.object(mod.prompts, "compose_role_overlay", return_value=""):
                    self.assertEqual(mod.main(), 2)
                if mode == "error":
                    self.assertFalse(prompts_seen)
                    self.assertIn("discovery lookup failed", failure.call_args.args[0])
                else:
                    self.assertEqual(len(prompts_seen), 1)
                    prompt = prompts_seen[0]
                    self.assertEqual("**Discovery mode:**" in prompt, mode != "ordinary")
                    if mode != "ordinary":
                        self.assertIn("reproducible measurements", prompt)
                        self.assertIn("never PRs or committed code", prompt)

    def test_circuit_breaker_fast_fails_before_llm(self):
        os.environ.setdefault("SHIPYARD_ORG_CONFIG_DIR", tempfile.gettempdir())
        os.environ.setdefault("REPO", "example/app")
        os.environ.setdefault("ISSUE", "1")
        loader = importlib.machinery.SourceFileLoader("plan_breaker_test", str(HERE / "run-status-plan"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        issue = {"number": 1, "state": "open", "body": "", "labels": [{"name": "status:plan"}]}
        pick_events = [
            {"event": "labeled", "label": {"name": "status:pick"}, "created_at": f"2026-12-01T0{i}:00:00Z"}
            for i in range(4)
        ]
        added = []
        removed = []
        posted = []
        def gh_json(*args, **kwargs):
            path = args[-1]
            if path == "repos/example/app":
                return {"private": True}
            if "/comments?" in path:
                return [[]]
            if "/events?" in path:
                return [pick_events]
            return issue
        with mock.patch.object(mod, "REPO", "example/app"), mock.patch.object(mod, "ISSUE", 1), \
             mock.patch.object(mod, "EVENT_NAME", "issues"), mock.patch.object(mod, "MODELS_TOML", Path("/nonexistent-models-toml")), \
             mock.patch.object(mod, "gh_json", side_effect=gh_json), mock.patch.object(mod, "has_open_pr", return_value=False), \
             mock.patch.object(mod, "add_labels", side_effect=lambda lbs, ex: (added.extend(lbs), ex.update(lbs))), \
             mock.patch.object(mod, "remove_labels", side_effect=lambda lbs, ex: removed.extend(lbs)), \
             mock.patch.object(mod, "gh", side_effect=lambda *a, **k: (posted.append(a), "")[1]), \
             mock.patch.object(mod.subprocess, "run") as run:
            self.assertEqual(mod.main(), 0)
            run.assert_not_called()
        self.assertEqual(added, ["status:parked", "needs:human"])
        self.assertIn("status:plan", removed)
        self.assertTrue(any(any("<!-- circuit-breaker" in x for x in c) for c in posted))
