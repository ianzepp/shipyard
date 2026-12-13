import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent


def load_ready(env: dict[str, str]):
    with mock.patch.dict(os.environ, env, clear=False):
        loader = importlib.machinery.SourceFileLoader("run_status_ready_test", str(HERE / "run-status-ready"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod


class StatusReadyCircuitBreakerTests(unittest.TestCase):
    def test_promotes_within_budget_and_trips_at_pick_limit(self):
        with tempfile.TemporaryDirectory() as td:
            env = {
                "REPO": "org/repo",
                "ISSUE": "42",
                "ACTOR": "shipyard-agents[bot]",
                "GH_TOKEN": "tok",
                "SHIPYARD_ORG_CONFIG_DIR": td,
            }
            mod = load_ready(env)
            issue = {
                "number": 42,
                "state": "open",
                "labels": [{"name": "status:ready"}, {"name": "status:auto"}],
                "assignees": [],
                "author_association": "OWNER",
                "user": {"login": "owner"},
            }
            # 3 prior status:pick entries -> 4th entry is allowed
            events_ok = [
                {"event": "labeled", "label": {"name": "status:pick"}, "created_at": f"2026-12-01T0{i}:00:00Z"}
                for i in range(3)
            ]
            writes = []
            deleted = []
            with mock.patch.object(mod, "gh_json", side_effect=[{"private": True}, issue, [[]], [[]], [events_ok]]), \
                 mock.patch.object(mod, "gh", side_effect=lambda *a, **k: (writes.append(a), "")[1]), \
                 mock.patch.object(mod, "delete_label", side_effect=lambda lb: deleted.append(lb)):
                self.assertEqual(mod.main(), 0)
            self.assertTrue(any("labels[]=status:pick" in a for a in writes))
            self.assertEqual(deleted, ["status:ready", "status:auto", "status:claimed"][:2])

            # 4 prior status:pick entries -> 5th entry trips circuit breaker and parks with needs:human
            events_over = events_ok + [
                {"event": "labeled", "label": {"name": "status:pick"}, "created_at": "2026-12-01T04:00:00Z"}
            ]
            writes.clear()
            deleted.clear()
            with mock.patch.object(mod, "gh_json", side_effect=[{"private": True}, issue, [[]], [[]], [events_over]]), \
                 mock.patch.object(mod, "gh", side_effect=lambda *a, **k: (writes.append(a), "")[1]), \
                 mock.patch.object(mod, "delete_label", side_effect=lambda lb: deleted.append(lb)):
                self.assertEqual(mod.main(), 0)
            self.assertFalse(any("labels[]=status:pick" in a for a in writes))
            self.assertTrue(any("labels[]=status:parked" in a and "labels[]=needs:human" in a for a in writes))
            self.assertTrue(any(any("<!-- circuit-breaker" in x for x in a) for a in writes))
            self.assertIn("status:ready", deleted)
            self.assertIn("status:auto", deleted)


if __name__ == "__main__":
    unittest.main()
