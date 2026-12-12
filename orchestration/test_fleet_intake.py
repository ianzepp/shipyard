import base64
from datetime import datetime, timezone
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_actions_fleet import INSTALLATION, REPO, SETTINGS
from test_fleet import CONFIG
from fleet.intake import tick
from fleet.registry import Registry


class IntakeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "installation.toml"
        self.path.write_text(INSTALLATION + "\n[intake]\nauthor_id = 99\ngrace_minutes = 15\n")
        self.models = self.root / "models.toml"
        self.models.write_text(CONFIG.replace("PORT", "8119"))
        self.registry = Registry(self.root, self.models)
        self.cfg = SETTINGS
        self.issues = [self.item()]
        self.change = {}
        self.writes = []
        self.prs = []

    def item(self, number=1, age=901):
        created = datetime.fromtimestamp(100000 - age, timezone.utc).isoformat()
        return dict(number=number, created_at=created, state="open", user={"id": 99},
                    labels=[], assignees=[], locked=False, issue_dependencies_summary={"blocked_by": 0},
                    sub_issues_summary={"total": 0})

    def api(self, path, *, data=None, pages=False):
        if data:
            self.writes.append((path, data))
            self.issues[0]["labels"] = [{"name": "status:triage"}]
            return
        if path == f"repos/{REPO}":
            return dict(id=7, default_branch="main", private=True)
        if "contents/" in path:
            return dict(content=base64.b64encode(self.cfg.encode()).decode())
        if pages:
            if "/pulls?" in path:
                return [self.prs]
            self.assertIn("/issues?state=open", path)
            return [self.issues[:1], self.issues[1:]]
        if path.endswith("/issues/123"):
            return {"state": "open"}
        n = int(path.split("/")[-1])
        return dict(next(i for i in self.issues if i["number"] == n), **self.change)

    def run_pass(self, apply=True):
        with patch("fleet.intake.time.time", return_value=100000):
            return tick(self.registry, self.path, apply, self.api)

    def test_age_creation_and_only_triage(self):
        for age in (0, 899, 900):
            self.issues = [self.item(age=age)]
            self.assertEqual(self.run_pass(), [])
        self.issues = [dict(self.item(), updated_at=datetime.fromtimestamp(99999, timezone.utc).isoformat())]
        self.assertFalse(self.run_pass(False)[0]["applied"])
        self.assertFalse(self.writes)
        self.assertTrue(self.run_pass()[0]["applied"])
        self.assertEqual(self.run_pass(), [])
        self.assertEqual(self.writes, [(f"repos/{REPO}/issues/1/labels", {"labels": ["status:triage"]})])

    def test_rechecks_before_labeling(self):
        for self.change in (dict(labels=[{"name": "personal"}]), dict(assignees=[{"id": 99}]),
                            dict(assignee={"id": 99}), dict(user={"id": 98}), dict(locked=True),
                            dict(state="closed"), dict(pull_request={}), dict(sub_issues_summary={"total": 1}),
                            dict(issue_dependencies_summary={"blocked_by": 1}), dict(issue_dependencies_summary={}),
                            dict(body="Depends on #123")):
            with self.subTest(change=self.change):
                self.assertEqual(self.run_pass(), [])
        self.assertFalse(self.writes)

    def test_disabled_and_drained(self):
        self.cfg += "implement = false\n"
        self.assertEqual(self.run_pass(), [])
        self.cfg = SETTINGS
        self.models.write_text("[flows]\ntriage=false\n")
        self.assertEqual(self.run_pass(), [])
        self.models.write_text(CONFIG)
        self.path.write_text(INSTALLATION)
        self.assertEqual(self.run_pass(), [])
        self.assertFalse(self.writes)

    def test_missing_dependency_does_not_starve_later_candidates(self):
        self.issues = [dict(self.item(), body="Depends on #123"), self.item(2)]
        error = "HTTP 404"

        def api(path, **kwargs):
            if path.endswith("/issues/123"):
                raise RuntimeError(error)
            return self.api(path, **kwargs)

        self.assertEqual([d["issue"] for d in tick(self.registry, self.path, False, api)], [2])
        error = "HTTP 403"
        with self.assertRaises(RuntimeError):
            tick(self.registry, self.path, True, api)
        self.assertFalse(self.writes)

    def test_pagination_busy_and_batch(self):
        self.prs = [{"head": {"ref": "agent/issue-4"}}]
        self.issues = [self.item(n, 901+n) for n in (1, 2, 3, 4, 3)]
        self.assertEqual([d["issue"] for d in self.run_pass(False)], [3, 2])
