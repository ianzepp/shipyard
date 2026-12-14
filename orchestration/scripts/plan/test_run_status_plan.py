import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent


def load_plan_module(name: str = "plan_test_mod"):
    os.environ.setdefault("SHIPYARD_ORG_CONFIG_DIR", tempfile.gettempdir())
    os.environ.setdefault("REPO", "example/app")
    os.environ.setdefault("ISSUE", "1")
    loader = importlib.machinery.SourceFileLoader(name, str(HERE / "run-status-plan"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class PlanDiscoveryTests(unittest.TestCase):
    def test_unruled_gate_parks_without_human(self):
        mod = load_plan_module("plan_gate_test")
        issue = {"labels": [{"name": mod.GATE_LABEL}, {"name": "status:plan"}, {"name": "status:auto"}]}
        with mock.patch.object(mod, "gh_json", return_value=issue), mock.patch.object(mod, "add_labels") as add, mock.patch.object(mod, "remove_labels") as remove:
            self.assertIn("parked", mod.apply_labels())
        add.assert_called_once_with(["status:parked"], {mod.GATE_LABEL, "status:plan", "status:auto"})
        self.assertIn("status:plan", remove.call_args.args[0])
        self.assertIn("status:auto", remove.call_args.args[0])
        self.assertNotIn(mod.GATE_LABEL, remove.call_args.args[0])

    def test_discovery_prompts_and_lookup_failure(self):
        mod = load_plan_module("plan_discovery_test")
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
                        prompts_seen.append(Path(args[args.index("--role") + 2]).read_text())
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
                    self.assertIn("35B–70B", prompt)
                    if mode != "ordinary":
                        self.assertIn("reproducible measurements", prompt)
                        self.assertIn("never PRs or committed code", prompt)

    def test_residual_questions_do_not_block_ready_and_blocking_questions_route(self):
        mod = load_plan_module("plan_questions_test")

        # 1) Residual questions only -> proceeds to status:ready (no park / no needs:human)
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            plan_json = tdir / "plan.json"
            meta_json = tdir / "meta.json"
            plan_json.write_text(json.dumps({
                "structured_output": {
                    "plan": "**Done when**\n- Fix the parser bug and add a targeted unit test in `radix-parse`.",
                    "blocking_questions": [],
                    "residual_questions": ["Should we also document the edge case in a follow-up?"],
                }
            }))
            env = dict(os.environ, PLAN_META_FILE=str(meta_json))
            proc = subprocess.run(["python3", str(HERE / "plan-post"), "plan", str(plan_json)], capture_output=True, text=True, env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("**Residual Questions (non-blocking)**", proc.stdout)
            self.assertNotIn("**Blocking Questions**", proc.stdout)
            meta = json.loads(meta_json.read_text())
            self.assertEqual(meta["blocking_questions"], [])
            self.assertEqual(len(meta["residual_questions"]), 1)

        issue = {"state": "open", "labels": [{"name": "status:plan"}, {"name": "status:auto"}]}
        with mock.patch.object(mod, "gh_json", side_effect=[issue, [[]], [[]]]), \
             mock.patch.object(mod, "trigger_label") as trig, \
             mock.patch.object(mod, "remove_labels") as rem:
            self.assertEqual(mod.apply_labels(blocking_questions=[]), "ready")
        trig.assert_called_once_with("status:ready", {"status:plan", "status:auto"})
        self.assertIn("status:plan", rem.call_args.args[0])

        # 2) Blocking operator question -> parks with status:parked + needs:human and strips status:auto
        with mock.patch.object(mod, "gh_json", side_effect=[issue, [[]], [[]]]), \
             mock.patch.object(mod, "add_labels") as add, \
             mock.patch.object(mod, "remove_labels") as rem:
            res = mod.apply_labels(blocking_questions=[{"question": "Fund feature or annotate 2,000 tests?", "route": "operator"}])
        self.assertIn("parked", res)
        add.assert_called_once_with(["status:parked", "needs:human"], {"status:plan", "status:auto"})
        self.assertIn("status:auto", rem.call_args.args[0])

        # 3) Blocking language question -> adds GATE_LABEL (or parks if already ruled)
        with mock.patch.object(mod, "gh_json", side_effect=[issue, [[]], [[]]]), \
             mock.patch.object(mod, "add_labels") as add, \
             mock.patch.object(mod, "remove_labels") as rem:
            res = mod.apply_labels(blocking_questions=[{"question": "Is mixed-literal extrema valid syntax?", "route": "language"}])
        self.assertEqual(res, f"blocked ({mod.GATE_LABEL})")
        add.assert_called_once_with([mod.GATE_LABEL], {"status:plan", "status:auto"})
        self.assertIn("status:auto", rem.call_args.args[0])

        ruled_issue = {"state": "open", "labels": [{"name": "status:plan"}, {"name": mod.GATE_RULED_LABEL}]}
        with mock.patch.object(mod, "gh_json", side_effect=[ruled_issue, [[]], [[]]]), \
             mock.patch.object(mod, "add_labels") as add, \
             mock.patch.object(mod, "remove_labels"):
            res = mod.apply_labels(blocking_questions=[{"question": "Further language ambiguity?", "route": "language"}])
        self.assertIn("parked", res)
        add.assert_called_once_with(["status:parked", "needs:human"], {"status:plan", mod.GATE_RULED_LABEL})

        # 4) Blocking CTO question -> routes to needs:cto, or parks if prior CTO opinion already exists
        with mock.patch.object(mod, "gh_json", side_effect=[issue, [[]], [[]]]), \
             mock.patch.object(mod, "trigger_label") as trig, \
             mock.patch.object(mod, "remove_labels") as rem:
            res = mod.apply_labels(blocking_questions=[{"question": "Which IR lowering owns this?", "route": "cto"}])
        self.assertIn("needs:cto", res)
        trig.assert_called_once_with("needs:cto", {"status:plan", "status:auto"})
        self.assertIn("status:plan", rem.call_args.args[0])

        prior_cto = [{"author_association": "OWNER", "body": "<!-- cto-opinion -->\nDecided.\n<!-- cto-outcome: plan -->"}]
        with mock.patch.object(mod, "gh_json", side_effect=[issue, [prior_cto], [[]]]), \
             mock.patch.object(mod, "add_labels") as add, \
             mock.patch.object(mod, "remove_labels"):
            res = mod.apply_labels(blocking_questions=[{"question": "Still unclear after CTO", "route": "cto"}])
        self.assertIn("parked", res)
        add.assert_called_once_with(["status:parked", "needs:human"], {"status:plan", "status:auto"})

    def test_plan_post_strips_duplicate_open_questions_and_validates_schema(self):
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            plan_json = tdir / "plan.json"
            plan_json.write_text(json.dumps({
                "structured_output": {
                    "plan": "**Done when**\n- Fix the bug in `foo.rs` with unit tests.\n\n**Open Questions:**\n- Duplicated question?",
                    "blocking_questions": [{"question": "Duplicated question?", "route": "operator"}],
                    "residual_questions": [],
                }
            }))
            proc = subprocess.run(["python3", str(HERE / "plan-post"), "plan", str(plan_json)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn("Open Questions", proc.stdout)
            self.assertIn("**Blocking Questions**", proc.stdout)
            self.assertIn("- (operator) Duplicated question?", proc.stdout)

            # Invalid route rejected by schema
            bad_json = tdir / "bad.json"
            bad_json.write_text(json.dumps({
                "structured_output": {
                    "plan": "**Done when**\n- Fix the bug in `foo.rs` with unit tests.",
                    "blocking_questions": [{"question": "Bad route?", "route": "unknown"}],
                    "residual_questions": [],
                }
            }))
            proc_bad = subprocess.run(["python3", str(HERE / "plan-post"), "plan", str(bad_json)], capture_output=True, text=True)
            self.assertNotEqual(proc_bad.returncode, 0)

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
