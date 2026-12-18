"""Tests for the bootstrap workflow and label catalog."""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock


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

    def test_include_pass_cli_and_yaml(self):
        default = bootstrap.render_callers('["runner"]', 'v1', include_ceo=False, include_audit=False)
        self.assertNotIn('pass.yml', default)
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([str(HERE / 'bootstrap'), '--workflows', tmp, '--include-pass',
                            '--ref', 'v1', '--runs-on', '["runner"]'], check=True, capture_output=True, text=True)
            path = Path(tmp) / 'pass.yml'
            text = path.read_text()
            self.assertIn('types: [labeled, closed]', text)
            self.assertIn('shipyard-pass.yml@v1', text)
            self.assertIn('  checks: read\n  contents: read\n  issues: write\n  pull-requests: read', text)
            reusable = (HERE.parent / '.github/workflows/shipyard-pass.yml').read_text()
            self.assertRegex(reusable, r'(?m)^      checks: read$')
            self.assertIn('    secrets: inherit', text)
            for field in ('issue', 'label'):
                self.assertIn(f'      {field}:\n        required: true\n        type: string', text)
                self.assertIn(f'      {field}: ${{{{', text)
            self.assertIn('      event_action: ${{', text)
            self.assertIn("      runs_on: '[\"runner\"]'", text)
            check_loader = importlib.machinery.SourceFileLoader('check_bootstrap_pass', str(HERE / 'check'))
            check = check_loader.load_module()
            check.validate_workflow_yaml(path)

    def test_auditor_matches_caller_and_ref(self):
        source = (HERE.parent / ".github/workflows/needs-auditor.yml").read_text()
        rendered = bootstrap.render_callers('["self-hosted", "shipyard"]', "main", include_ceo=False, include_audit=False)
        self.assertEqual(rendered["needs-auditor.yml"], source)
        rendered = bootstrap.render_callers('["runner"]', "release", include_ceo=False, include_audit=False)
        self.assertIn("shipyard_ref: release", rendered["needs-auditor.yml"])

    def test_cto_caller_matches_checked_in_workflow(self):
        files = bootstrap.render_callers('["self-hosted", "shipyard"]', "main", include_ceo=False, include_audit=False)
        checked_in = (HERE.parent / ".github/workflows/needs-cto.yml").read_text()
        self.assertEqual(files["needs-cto.yml"], bootstrap.add_secret_guidance("needs-cto.yml", checked_in))
        self.assertIn("      max_prs:\n", checked_in)
        self.assertIn("  pull-requests: write", checked_in)

    def test_stuck_caller_matches_checked_in_workflow(self):
        files = bootstrap.render_callers('["self-hosted", "shipyard"]', "main", include_ceo=False, include_audit=False)
        checked_in = (HERE.parent / ".github/workflows/status-stuck.yml").read_text()
        mapping = ("    secrets: inherit\n"
                   "    # If the reusable workflow declares LLM_ENV, replace inherit with:\n"
                   "    # secrets:\n"
                   "    #   APP_ID: ${{ secrets.APP_ID }}\n"
                   "    #   APP_PRIVATE_KEY: ${{ secrets.APP_PRIVATE_KEY }}\n"
                   "    #   AGENT_TOKEN: ${{ secrets.AGENT_TOKEN }}\n"
                   "    #   LLM_ENV: ${{ secrets.SHIPYARD_LLM_ENV }}\n")
        self.assertEqual(files["status-stuck.yml"], checked_in.replace("    secrets: inherit\n", mapping))

    def test_stuck_caller_can_read_commit_statuses(self):
        caller = bootstrap.render_callers('["runner"]', "main", include_ceo=False, include_audit=False)["status-stuck.yml"]
        permissions = re.search(r"^permissions:\n((?:  [^\n]+\n)+)", caller, re.MULTILINE)
        self.assertIsNotNone(permissions)
        self.assertRegex(permissions.group(1), r"(?m)^  statuses: read$")

    def test_auditor_caller_keeps_checked_in_content(self):
        source = (HERE.parent / ".github/workflows/needs-auditor.yml").read_text()
        self.assertIn("    secrets: inherit\n", source)
        self.assertEqual(bootstrap.add_secret_guidance("needs-auditor.yml", source), source)

    def test_include_status_pick(self):
        files = bootstrap.render_callers('["runner"]', 'v1', include_ceo=False, include_audit=False)
        self.assertNotIn('status-pick.yml', files)
        files = bootstrap.render_callers(
            '["runner"]', 'v1', include_ceo=False, include_audit=False, include_status_pick=True,
        )
        caller = files['status-pick.yml']
        self.assertIn('shipyard-status-pick.yml@v1', caller)
        self.assertIn('issues:\n    types: [labeled, closed]', caller)
        self.assertIn('pull_request:\n    types: [closed]', caller)
        self.assertIn('workflow_dispatch:', caller)
        self.assertRegex(caller, r'issue:\n        description: Optional triggering issue number\n        required: false')
        self.assertIn("github.event.action == 'closed'", caller)
        self.assertIn('shipyard_ref: v1', caller)

    def test_include_status_pick_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(HERE / 'bootstrap'), 'example/demo',
                            '--workflows', tmp, '--include-status-pick'], check=True, capture_output=True, text=True)
            self.assertTrue((Path(tmp) / 'status-pick.yml').is_file())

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

    def test_include_pr_reconcile_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(HERE / 'bootstrap'), 'example/demo',
                            '--workflows', tmp, '--include-pr-reconcile'], check=True, capture_output=True, text=True)
            content = (Path(tmp) / 'pr-reconcile.yml').read_text(encoding='utf-8')
            self.assertIn('shipyard-pr-reconcile.yml@main', content)
            self.assertIn('workflow_run:', content)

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


class PRReconcileCallerTests(unittest.TestCase):
    @staticmethod
    def load_check():
        loader = importlib.machinery.SourceFileLoader("shipyard_check", str(HERE / "check"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        return module

    def test_caller_is_opt_in_and_wired_to_reusable_workflow(self):
        default = bootstrap.render_callers('["runner"]', "v1", include_ceo=False, include_audit=False)
        self.assertNotIn("pr-reconcile.yml", default)
        files = bootstrap.render_callers('["runner"]', "v1", include_ceo=False, include_audit=False,
                                         include_pr_reconcile=True)
        self.assertEqual(set(files) - set(default), {"pr-reconcile.yml"})
        caller = files["pr-reconcile.yml"]
        self.assertIn("uses: ianzepp/shipyard/.github/workflows/shipyard-pr-reconcile.yml@v1", caller)
        self.assertIn("shipyard_ref: v1", caller)
        match = re.search(r"^\s+runs_on: '([^']*)'\s*$", caller, re.MULTILINE)
        self.assertIsNotNone(match)
        self.assertEqual(json.loads(match.group(1)), ["runner"])
        self.assertIn("secrets: inherit", caller)
        # The reusable workflow declares AGENT_TOKEN, so the commented mapping includes it.
        self.assertIn("#   AGENT_TOKEN: ${{ secrets.AGENT_TOKEN }}", caller)

    def test_caller_triggers_and_pr_passthrough(self):
        caller = bootstrap.render_callers('["runner"]', "main", include_ceo=False, include_audit=False,
                                          include_pr_reconcile=True)["pr-reconcile.yml"]
        self.assertRegex(caller, r"(?m)^  workflow_run:\n    workflows: \[\"CI\", \"PR review\"\]\n    types: \[completed\]$")
        self.assertRegex(caller, r"(?m)^  push:\n    branches: \[main\]$")
        self.assertRegex(caller, r"(?m)^  workflow_dispatch:\n    inputs:\n      pr:\n        description: Optional PR number \(leave empty to sweep open managed PRs\)\n        required: false$")
        # Associated workflow_run PR number when present, dispatch input otherwise, empty for sweeps.
        self.assertIn("pr: ${{ format('{0}', github.event.workflow_run.pull_requests[0].number || inputs.pr || '') }}", caller)

    def test_caller_passes_workflow_yaml_validation(self):
        check = self.load_check()
        for explicit_secrets in (False, True):
            with self.subTest(explicit_secrets=explicit_secrets):
                rendered = bootstrap.render_callers('["runner"]', "main", include_ceo=False,
                                                    include_audit=False, include_pr_reconcile=True,
                                                    explicit_secrets=explicit_secrets)
                content = rendered["pr-reconcile.yml"]
                if explicit_secrets:
                    self.assertNotIn("secrets: inherit", content)
                    self.assertIn("      APP_ID: ${{ secrets.APP_ID }}\n", content)
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / "pr-reconcile.yml"
                    path.write_text(content, encoding="utf-8")
                    check.validate_workflow_yaml(path)

    def test_caller_permissions_declared_once(self):
        caller = bootstrap.render_callers('["runner"]', "main", include_ceo=False, include_audit=False,
                                          include_pr_reconcile=True)["pr-reconcile.yml"]
        permissions = re.search(r"^permissions:\n((?:  [^\n]+\n)+)", caller, re.MULTILINE)
        self.assertIsNotNone(permissions)
        for key in ("actions: write", "checks: read", "contents: write", "issues: write", "pull-requests: write",
                    "statuses: read"):
            self.assertRegex(permissions.group(1), rf"(?m)^  {re.escape(key)}$")
        self.assertEqual(len(re.findall(r"(?m)^permissions:$", caller)), 1)

    def test_cli_flag_writes_caller(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(HERE / "bootstrap"), "example/demo", "--workflows", tmp,
                            "--include-pr-reconcile", "--dry-run"], check=True, capture_output=True, text=True)
            self.assertEqual(list(Path(tmp).iterdir()), [])
            subprocess.run([sys.executable, str(HERE / "bootstrap"), "example/demo", "--workflows", tmp,
                            "--include-pr-reconcile"], check=True, capture_output=True, text=True)
            self.assertIn("pr-reconcile.yml", {p.name for p in Path(tmp).iterdir()})


class ModelsStarterTests(unittest.TestCase):
    def test_cli_creates_valid_routable_config_and_never_overwrites(self):
        sys.path.insert(0, str(HERE / "scripts/lib"))
        try:
            import models
            with tempfile.TemporaryDirectory() as tmp:
                cmd = [sys.executable, str(HERE / "bootstrap"), "--init-models"]
                subprocess.run(cmd + ["--dry-run"], cwd=tmp, check=True, capture_output=True)
                path = Path(tmp) / ".github/shipyard/models.toml"
                self.assertFalse(path.exists())
                subprocess.run(cmd, cwd=tmp, check=True, capture_output=True)
                with path.open("rb") as f:
                    cfg = tomllib.load(f)
                providers = models._providers(cfg)
                self.assertEqual({p.driver for p in providers.values()}, {"pi", "claude", "command"})
                for tier in ("t0", "t1", "t2", "t3"):
                    self.assertEqual(models.resolve_candidates(cfg, tier=tier)[0].provider, "gateway")
                for role in ("triage", "plan"):
                    models.resolve_candidates(cfg, role=role)
                path.write_text("existing config\n")
                result = subprocess.run(cmd, cwd=tmp, check=True, capture_output=True, text=True)
                self.assertIn("keeping existing", result.stdout)
                self.assertEqual(path.read_text(), "existing config\n")
                subprocess.run([sys.executable, str(HERE / "bootstrap"), "example/demo", "--all", "--dry-run"], cwd=tmp, check=True, capture_output=True)
                self.assertEqual(path.read_text(), "existing config\n")
        finally:
            sys.path.pop(0)

    def test_all_creates_models_and_preserves_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(bootstrap, "sync_labels"), mock.patch.object(sys, "argv", ["bootstrap", "example/demo", "--all"]):
                old = Path.cwd()
                try:
                    import os
                    os.chdir(tmp)
                    bootstrap.main()
                    path = Path(tmp) / ".github/shipyard/models.toml"
                    self.assertEqual(path.read_text(), bootstrap.MODELS_STARTER)
                    path.write_text("keep")
                    bootstrap.main()
                    self.assertEqual(path.read_text(), "keep")
                finally:
                    os.chdir(old)

    def test_secret_mapping_is_commented_and_conditional(self):
        files = bootstrap.render_callers('["runner"]', 'main', include_ceo=True, include_audit=True, include_cso=True)
        for name, content in files.items():
            if name == 'needs-auditor.yml':
                self.assertNotIn('If the reusable workflow declares LLM_ENV', content)
                continue
            self.assertIn('#   LLM_ENV: ${{ secrets.SHIPYARD_LLM_ENV }}', content)
            self.assertIn('If the reusable workflow declares LLM_ENV', content)
            self.assertEqual('#   AGENT_TOKEN:' in content, name != 'pr-review.yml')

    def test_explicit_secrets_for_cross_org_callers(self):
        files = bootstrap.render_callers(
            '["runner"]', 'main', include_ceo=True, include_audit=True, include_cso=True, explicit_secrets=True,
        )
        for name, content in files.items():
            self.assertNotIn('secrets: inherit', content, name)
            self.assertIn('      APP_ID: ${{ secrets.APP_ID }}\n', content, name)
            self.assertIn('      APP_PRIVATE_KEY: ${{ secrets.APP_PRIVATE_KEY }}\n', content, name)
            self.assertEqual('      AGENT_TOKEN: ${{ secrets.AGENT_TOKEN }}\n' in content, name != 'pr-review.yml', name)


class LabelsTests(unittest.TestCase):
    def test_agent_tiers_include_t3(self):
        with (HERE / "labels.toml").open("rb") as source:
            labels = tomllib.load(source)["labels"]
        self.assertEqual({label["name"] for label in labels if label["name"].startswith("agent:t")},
                         {"agent:t0", "agent:t1", "agent:t2", "agent:t3"})

    def test_auditor_label(self):
        with (HERE / "labels.toml").open("rb") as source:
            labels = tomllib.load(source)["labels"]
        self.assertEqual([label for label in labels if label["name"] == "needs:auditor"], [{
            "name": "needs:auditor", "color": "5319e7",
            "description": "Queued for read-only audit research and report",
        }])

    def test_discovery_label(self):
        with (HERE / "labels.toml").open("rb") as source:
            labels = tomllib.load(source)["labels"]
        self.assertEqual([label for label in labels if label["name"] == "discovery"], [{
            "name": "discovery", "color": "bfdadc",
            "description": "Issue and descendants run in no-PR discovery mode and report findings via comments",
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


class LabelSyncTests(unittest.TestCase):
    def test_create_patch_and_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = Path(tmp) / "labels.toml"
            catalog.write_text('[[labels]]\nname="status:one"\ncolor="abcdef"\ndescription="text"\n')
            with mock.patch.object(bootstrap, "LABELS_TOML", catalog):
                for lookup, method, endpoint in ((0, "PATCH", "labels/status%3Aone"),
                                                  (1, "POST", "labels")):
                    with self.subTest(method=method), mock.patch.object(bootstrap.subprocess, "run", side_effect=[
                        subprocess.CompletedProcess([], lookup, "", "HTTP 404" if lookup else ""),
                        subprocess.CompletedProcess([], 0, "", "")]) as run:
                        bootstrap.sync_labels("org/repo", dry=False)
                        get, write = (c.args[0] for c in run.call_args_list)
                        self.assertEqual(get[0], str(HERE / "shipyard"))
                        self.assertTrue(get[-1].endswith("labels/status%3Aone"))
                        self.assertEqual(write[2:5], ["-X", method, f"repos/org/repo/{endpoint}"])
                        self.assertIn("description=text", write)
                with mock.patch.object(bootstrap.subprocess, "run") as run:
                    bootstrap.sync_labels("org/repo", dry=True)
                    run.assert_not_called()
                with mock.patch.object(bootstrap.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "HTTP 403")) as run:
                    with self.assertRaisesRegex(RuntimeError, "lookup failed"):
                        bootstrap.sync_labels("org/repo", dry=False)
                    self.assertEqual(run.call_count, 1)

    def test_real_rest_sync_is_idempotent(self):
        class Handler(BaseHTTPRequestHandler):
            exists = False
            calls = []
            def log_message(self, *args):
                pass
            def handle_call(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length)
                self.calls.append((self.command, self.path, self.headers.get("Authorization"), json.loads(body) if body else None))
                status = 404 if self.command == "GET" and not self.exists else 200
                if self.command == "POST":
                    type(self).exists = True
                self.send_response(status)
                self.end_headers()
                self.wfile.write(b"{}")
            do_GET = do_POST = do_PATCH = handle_call
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                catalog = Path(tmp) / "labels.toml"
                catalog.write_text('[[labels]]\nname="status:one"\ncolor="abcdef"\ndescription="text"\n')
                env = {"SHIPYARD_API_URL": f"http://127.0.0.1:{server.server_port}", "SHIPYARD_API_TOKEN": "test-token"}
                with mock.patch.object(bootstrap, "LABELS_TOML", catalog), mock.patch.dict(os.environ, env):
                    bootstrap.sync_labels("org/repo", dry=False)
                    bootstrap.sync_labels("org/repo", dry=False)
            self.assertEqual([c[0] for c in Handler.calls], ["GET", "POST", "GET", "PATCH"])
            self.assertEqual(Handler.calls[0][1], "/repos/org/repo/labels/status%3Aone")
            self.assertEqual(Handler.calls[1][1], "/repos/org/repo/labels")
            self.assertEqual(Handler.calls[3][1], "/repos/org/repo/labels/status%3Aone")
            self.assertTrue(all(c[2] == "Bearer test-token" for c in Handler.calls))
            self.assertEqual(Handler.calls[1][3], {"name": "status:one", "color": "abcdef", "description": "text"})
            self.assertEqual(Handler.calls[3][3], {"new_name": "status:one", "color": "abcdef", "description": "text"})
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
