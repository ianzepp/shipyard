"""Regression tests for workflow hygiene checks."""
import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest

loader = importlib.machinery.SourceFileLoader("orchestration_check", str(Path(__file__).with_name("check")))
spec = importlib.util.spec_from_loader(loader.name, loader)
check = importlib.util.module_from_spec(spec)
loader.exec_module(check)


class WorkflowValidationTests(unittest.TestCase):
    def validate(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workflow.yml"
            path.write_text(text, encoding="utf-8")
            check.validate_workflow_yaml(path)

    def test_valid_workflow(self):
        self.validate("permissions: {contents: read}\njobs:\n  build:\n    permissions: {issues: write}\n")

    def test_yaml_alias_cycle(self):
        self.validate("jobs: &jobs {build: *jobs}\n")

    def test_invalid_yaml(self):
        with self.assertRaisesRegex(SystemExit, "invalid workflow YAML"):
            self.validate("jobs: [\n")

    def test_duplicate_permissions_at_any_level(self):
        for text in (
            "permissions:\n  contents: read\n  contents: write\njobs: {}\n",
            "jobs:\n  build:\n    permissions: {issues: read, issues: write}\n",
        ):
            with self.subTest(text=text), self.assertRaisesRegex(SystemExit, "duplicate permission key"):
                self.validate(text)


if __name__ == "__main__":
    unittest.main()
