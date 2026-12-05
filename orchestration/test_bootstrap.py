"""Tests for the bootstrap workflow and label catalog."""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest


HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("bootstrap", str(HERE / "bootstrap"))
spec = importlib.util.spec_from_loader(loader.name, loader)
bootstrap = importlib.util.module_from_spec(spec)
loader.exec_module(bootstrap)

CORE = {
    "agent.yml", "needs-auditor.yml", "needs-compact.yml", "needs-cto.yml", "needs-judge.yml",
    "pr-review.yml", "status-claimed.yml", "status-plan.yml", "status-ready.yml",
    "status-reject.yml", "status-triage.yml", "status-stuck.yml",
}


class RenderCallersTests(unittest.TestCase):
    def test_workflow_sets_and_content(self):
        runners = '["self-hosted", "custom-runner"]'
        ref = "feature/test-ref"
        for ceo, audit in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(ceo=ceo, audit=audit):
                files = bootstrap.render_callers(runners, ref, include_ceo=ceo, include_audit=audit)
                expected = CORE | ({"needs-ceo.yml"} if ceo else set()) | ({"pr-audit.yml"} if audit else set())
                self.assertEqual(set(files), expected)
                for name, content in files.items():
                    with self.subTest(workflow=name):
                        self.assertIn(
                            f"uses: ianzepp/shipyard/.github/workflows/shipyard-{name}@{ref}",
                            content,
                        )
                        match = re.search(r"^\s+runs_on: '([^']*)'\s*$", content, re.MULTILINE)
                        self.assertIsNotNone(match)
                        self.assertEqual(json.loads(match.group(1)), json.loads(runners))
                        permissions = re.search(r"^permissions:\n((?:  [^\n]+\n)+)", content, re.MULTILINE)
                        self.assertIsNotNone(permissions)
                        self.assertRegex(permissions.group(1), r"(?m)^  issues: write$")
                        self.assertRegex(permissions.group(1), r"(?m)^  pull-requests: (?:read|write)$")

    def test_auditor_matches_caller_and_ref(self):
        source = (HERE.parent / ".github/workflows/needs-auditor.yml").read_text()
        rendered = bootstrap.render_callers('["self-hosted", "shipyard"]', "main", include_ceo=False, include_audit=False)
        self.assertEqual(rendered["needs-auditor.yml"], source)
        rendered = bootstrap.render_callers('["runner"]', "release", include_ceo=False, include_audit=False)
        self.assertIn("shipyard_ref: release", rendered["needs-auditor.yml"])

    def test_stuck_caller_matches_checked_in_workflow(self):
        files = bootstrap.render_callers('["self-hosted", "shipyard"]', "main", include_ceo=False, include_audit=False)
        self.assertEqual(files["status-stuck.yml"], (HERE.parent / ".github/workflows/status-stuck.yml").read_text())

    def test_include_cso(self):
        files = bootstrap.render_callers('["runner"]', 'v1', include_ceo=False, include_audit=False, include_cso=True)
        caller = files['needs-cso.yml']
        self.assertIn('shipyard-needs-cso.yml@v1', caller)
        self.assertIn("github.event.label.name == 'needs:cso'", caller)
        self.assertIn('workflow_dispatch:', caller)
        self.assertIn('shipyard_ref: v1', caller)
        self.assertNotIn('needs-cso.yml', bootstrap.render_callers('["runner"]', 'v1', include_ceo=False, include_audit=False))

    def test_scheduled_report_inputs_optional(self):
        files = bootstrap.render_callers('["runner"]', 'v1', include_ceo=True, include_cso=True, include_audit=False)
        for name in ('needs-ceo.yml', 'needs-cso.yml'):
            with self.subTest(workflow=name):
                self.assertRegex(files[name], r'issue:\n        description: Issue number \(leave empty for a scheduled report\)\n        required: false')
                self.assertIn('|| inputs.issue', files[name])

    def test_include_cso_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(HERE / 'bootstrap'), 'example/demo',
                            '--workflows', tmp, '--include-cso'], check=True, capture_output=True, text=True)
            self.assertTrue((Path(tmp) / 'needs-cso.yml').is_file())

    def test_invalid_runners(self):
        for value in ("not json", "[", '"runner"', '{}', 'null', '["runner", 1]', '[true]', '[null]'):
            with self.subTest(value=value):
                with self.assertRaises((json.JSONDecodeError, SystemExit)):
                    bootstrap.render_callers(value, "main", include_ceo=False, include_audit=False)


class WriteWorkflowsTests(unittest.TestCase):
    def test_write_and_dry_run(self):
        files = bootstrap.render_callers('["runner"]', "main", include_ceo=True, include_audit=True)
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            destination = root / "nested" / "workflows"
            bootstrap.write_workflows(destination, files, dry=True)
            self.assertFalse(destination.exists())
            bootstrap.write_workflows(destination, files, dry=False)
            self.assertEqual({p.name for p in destination.iterdir()}, set(files))
            for name, content in files.items():
                self.assertEqual((destination / name).read_text(encoding="utf-8"), content)
            # A dry run must not overwrite existing files either.
            bootstrap.write_workflows(destination, {name: "changed" for name in files}, dry=True)
            for name, content in files.items():
                self.assertEqual((destination / name).read_text(encoding="utf-8"), content)


class LabelsTests(unittest.TestCase):
    def test_auditor_label(self):
        with (HERE / "labels.toml").open("rb") as source:
            labels = tomllib.load(source)["labels"]
        self.assertEqual([label for label in labels if label["name"] == "needs:auditor"], [{
            "name": "needs:auditor", "color": "5319e7",
            "description": "Queued for read-only audit research and report",
        }])

    def test_catalog_fields(self):
        with (HERE / "labels.toml").open("rb") as source:
            labels = tomllib.load(source)["labels"]
        self.assertTrue(labels)
        for label in labels:
            with self.subTest(label=label):
                for field in ("name", "color", "description"):
                    self.assertIsInstance(label[field], str)
                    self.assertTrue(label[field].strip(), field)


if __name__ == "__main__":
    unittest.main()
