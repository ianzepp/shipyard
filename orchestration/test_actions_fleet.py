import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "scripts/lib"))

from fleet.actions import Broker, Identity, ISSUER
from fleet.picker import role_for, tick
from fleet.registry import Registry
from fleet import receiver
from test_fleet import CONFIG

URL = "https://fleet.example/v1"
REF = "example/shipyard/.github/workflows/shipyard-status-claimed.yml@refs/heads/main"
REPO = "example/app"
INSTALLATION = f"""
gateway = "{URL}"
lanes = 2
batch = 2
workflow_ref = "{REF}"
[repositories."example/app"]
id = 7
actor_id = 101
implement = true
"""
SETTINGS = f'[repo]\nfleet_gateway = "{URL}"\ninherit_org = false\n'
CLAIMS = dict(run_id="321", actor_id="101", run_attempt="1", ref="refs/heads/main",
              runner_environment="self-hosted", event_name="issues", repository=REPO,
              repository_id="7", workflow_ref=f"{REPO}/.github/workflows/status-claimed.yml@refs/heads/main",
              job_workflow_ref=REF)


class FleetActions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "installation.toml"
        self.path.write_text(INSTALLATION)
        models = self.root / "models.toml"
        models.write_text(CONFIG.replace("PORT", "8119"))
        self.registry = Registry(self.root, models)
        self.labels = ["status:pick"]
        self.settings = SETTINGS
        self.writes = []
        self.label_writes = []
        self.deleted = []
        self.posted_comments = []
        self.issue_comments = []
        self.issue_events = []
        self.runs = []
        self.fail_write = False
        self.verify = Mock(return_value=CLAIMS)
        self.broker = Broker(self.registry, self.path, self.api, self.verify)

    def item(self):
        return dict(number=55, state="open", created_at="2026-01-01", updated_at="2026-01-01",
                    issue_dependencies_summary=dict(blocked_by=0, blocking=0),
                    labels=[dict(name=n) for n in self.labels])

    def api(self, path, *, pages=False, data=None, delete=False):
        if delete:
            self.deleted.append(path)
            return None
        if data:
            if path.endswith("/comments"):
                self.posted_comments.append((path, data["body"]))
                return {}
            if self.fail_write:
                raise RuntimeError("forge unavailable")
            if data == {"labels": ["status:claimed"]}:
                self.assertEqual(path, "repos/example/app/issues/55/labels")
                self.assertEqual(self.registry.status()[0]["job"], "example/app#55@pending")
                self.labels.append("status:claimed")
                self.writes.append(path)
            else:
                self.label_writes.append((path, data))
            return []
        if "workflows/" in path:
            return [dict(workflow_runs=self.runs)]
        if "/actions/runs/" in path:
            return dict(display_title="Status Claimed #55", run_attempt=1, event="issues", status="in_progress",
                        repository=dict(id=7), actor=dict(id=101), created_at=datetime.now(timezone.utc).isoformat())
        if path == "repos/example/app":
            return dict(id=7, default_branch="main", private=True)
        if "models.toml" in path:
            if not hasattr(self, "overlay"):
                raise RuntimeError("HTTP 404")
            return dict(content=base64.b64encode(self.overlay.encode()).decode())
        if "contents/" in path:
            return dict(content=base64.b64encode(self.settings.encode()).decode())
        if "/pulls?" in path or "labels=status%3Aclaimed" in path:
            return [[]]
        if "labels=status%3Apick" in path:
            return [[self.item()]]
        if "/comments?" in path:
            return [self.issue_comments]
        if "/events?" in path:
            return [self.issue_events]
        if path.endswith("issues/55"):
            return self.item()
        raise AssertionError(path)

    def pick(self, apply=True):
        return tick(self.registry, self.path, apply, self.api)

    def test_external_controls(self):
        controls = self.registry.controls = Mock()
        controls.enabled.return_value = False
        self.assertEqual(self.pick(), [])
        controls.enabled.return_value = True
        controls.held.return_value = True
        self.assertEqual(self.pick(False), [])
        controls.held.return_value = False
        self.pick()
        controls.enabled.return_value = False
        with self.assertRaises(PermissionError):
            self.broker.exchange("identity")

    def test_repo_lane_limit(self):
        self.path.write_text(INSTALLATION + "lanes = 1\n")
        self.registry.allocate("example/app#123@1", "round:1")
        self.assertEqual(self.pick(), [])

    def test_old_queued_run_stalls_only_its_repository(self):
        def queued(path, **kwargs):
            if "status=queued" in path:
                return [dict(workflow_runs=[dict(created_at="2020-01-01T00:00:00Z")])]
            return self.api(path, **kwargs)
        self.assertEqual(tick(self.registry, self.path, True, queued), [])

    def test_private_gateway_pin(self):
        import hashlib
        self.settings = SETTINGS.replace(URL, "sha256:" + hashlib.sha256(URL.encode()).hexdigest())
        self.assertTrue(self.pick())
        self.settings = SETTINGS.replace(URL, "sha256:" + "0" * 64)
        with self.assertRaises(PermissionError):
            self.broker.exchange("identity")

    def test_heavy_requires_explicit_tier(self):
        ordinary = {"release-blocker", "priority:p0", "priority:p1", "remediate:p0",
                    "remediate:p1", "rsi", "split", "language:ruled", "agent:t2", "agent:t3"}
        self.assertEqual(role_for(ordinary), "round:1")
        self.assertEqual(role_for({"agent:t1"}), "round:1:heavy")
        self.assertEqual(role_for(ordinary | {"agent:t1"}), "round:1:heavy")
        self.assertEqual(role_for({"agent:t0"}), "round:1:t0")
        self.assertEqual(role_for(ordinary | {"agent:t0"}), "round:1:t0")
        self.assertEqual(role_for({"agent:t0", "agent:t1"}), "round:1:t0")

    def test_priority_preserved_and_opt_in_rechecked_at_redemption(self):
        self.labels += ["priority:p1"]
        decision = self.pick()[0]
        self.assertEqual((decision["priority"], decision["role"]), ("priority:p1", "round:1"))
        self.labels.append("agent:t1")
        with self.assertRaises(PermissionError):
            self.broker.exchange("identity")

    def test_heavy_reservation_redeems_only_with_opt_in(self):
        # When round:1:t0 is absent from config, agent:t0 cleanly falls back to round:1:heavy candidates.
        self.registry.source.write_text(CONFIG.replace("PORT", "8119") +
                                        '\n"round:1:heavy" = ["second/backup:medium"]\n')
        self.labels += ["agent:t0"]
        self.assertEqual(self.pick()[0]["role"], "round:1:t0")
        self.labels.remove("agent:t0")
        with self.assertRaises(PermissionError):
            self.broker.exchange("identity")
        self.labels.append("agent:t0")
        grant = self.broker.exchange("identity")
        self.assertEqual(self.registry.begin(grant["token"])[1].reasoning, "medium")

    def test_t0_role_uses_dedicated_t0_chain_when_configured(self):
        self.registry.source.write_text(
            CONFIG.replace("PORT", "8119")
            + '\n"round:1:heavy" = ["second/backup:medium"]\n'
            + '"round:1:t0" = ["first/primary:high"]\n'
        )
        self.labels += ["agent:t0"]
        decision = self.pick()[0]
        self.assertEqual((decision["role"], decision["model"]), ("round:1:t0", "primary"))
        grant = self.broker.exchange("identity")
        self.assertEqual(self.registry.begin(grant["token"])[1].reasoning, "high")

    def test_claim_to_gateway(self):
        self.assertFalse(self.pick(False)[0]["applied"])
        self.assertFalse(self.writes or self.registry.status())
        allocated = self.pick()[0]
        self.assertEqual(allocated["provider"], "first")
        self.assertEqual(len(self.writes), 1)
        grant = self.broker.exchange("oidc")
        self.verify.assert_called_once_with("oidc", URL)
        self.assertEqual(grant["job"], "example/app#55@321")
        self.assertNotIn("primary", json.dumps(grant))
        attempt, route, _ = self.registry.begin(grant["token"])
        self.assertEqual(route.model, allocated["model"])
        self.registry.finish(attempt, "completed", {})
        self.broker.close(grant["token"])
        with self.assertRaises(PermissionError):
            self.registry.begin(grant["token"])

    def test_duplicate_and_wrong_claims(self):
        self.pick()
        for k in ("repository_id", "actor_id", "run_attempt", "event_name", "workflow_ref",
                  "ref", "job_workflow_ref", "runner_environment"):
            self.verify.return_value = dict(CLAIMS, **{k: "other"})
            with self.subTest(k=k), self.assertRaises(PermissionError):
                self.broker.exchange("oidc")
        self.verify.return_value = CLAIMS
        def attempt(_):
            try:
                return self.broker.exchange("oidc")
            except PermissionError:
                return None
        with ThreadPoolExecutor(3) as pool:
            grants = list(pool.map(attempt, range(3)))
        self.assertEqual(sum(bool(g) for g in grants), 1)

    def test_draining_unmanaged_and_held(self):
        self.settings += "implement = false\n"
        self.assertFalse(self.pick())
        self.settings = SETTINGS
        for label in ("language", "needs:human", "status:claimed", "agent:concrete"):
            self.labels = ["status:pick", label]
            self.assertFalse(self.pick())
        self.labels = ["status:pick"]
        self.runs = [dict(id=22, display_title="Unaccounted")]
        self.assertIn("deferred", self.pick()[0])
        self.assertFalse(self.writes or self.registry.status())

    def test_concurrent_legacy_retry(self):
        issue = 55

        def api(path, **kwargs):
            if "/agent.yml/runs?" in path and ("status=queued" in path or "status=in_progress" in path):
                return [dict(workflow_runs=[dict(id=123, display_title=f"Agent #{issue} (round 2)")])]
            return self.api(path, **kwargs)

        def preview():
            return tick(self.registry, self.path, False, api)

        self.registry.source.write_text(CONFIG.replace("PORT", "8119").replace("slots = 1", "slots = 2"))
        self.assertEqual(preview(), [])  # Same issue
        issue = 100
        self.assertEqual(preview()[0]["provider"], "first")  # One run observed twice
        self.path.write_text(INSTALLATION + "lanes = 1\n")
        self.assertEqual(preview(), [])
        self.path.write_text(INSTALLATION.replace("lanes = 2", "lanes = 1"))
        self.assertEqual(preview(), [])
        self.path.write_text(INSTALLATION)
        self.registry.source.write_text(CONFIG.replace("PORT", "8119"))
        self.assertEqual(preview(), [])  # Both providers have only one slot

    def test_stale_agent_reserves_shared_capacity_across_repositories(self):
        self.path.write_text(INSTALLATION + """
[repositories."example/other"]
id = 8
actor_id = 101
implement = true
""")

        def api(path, **kwargs):
            if "example/other/actions/" in path:
                runs = []
                if "/agent.yml/runs?status=queued" in path:
                    runs.append(dict(id=77, display_title="Agent #100", created_at="2020-01-01T00:00:00Z"))
                return [dict(workflow_runs=runs)]
            return self.api(path, **kwargs)

        self.assertEqual(tick(self.registry, self.path, False, api), [])

    def test_failed_write(self):
        self.fail_write = True
        with self.assertRaises(RuntimeError):
            self.pick()
        self.assertTrue(self.registry.status()[0]["revoked"])

    def test_change_after_claim(self):
        self.pick()
        self.labels.append("needs:human")
        with self.assertRaises(PermissionError):
            self.broker.exchange("oidc")
        self.labels.pop()
        self.settings += "implement = false\n"
        with self.assertRaises(PermissionError):
            self.broker.exchange("oidc")

    def test_receiver(self):
        env = dict(ACTIONS_ID_TOKEN_REQUEST_TOKEN="test", ACTIONS_ID_TOKEN_REQUEST_URL="https://example/oidc",
                   SHIPYARD_FLEET_GATEWAY=URL, SHIPYARD_LLM_ENV="test")
        def worker(grant, argv):
            self.assertNotIn("ACTIONS_ID_TOKEN_REQUEST_TOKEN", os.environ)
            self.assertNotIn("SHIPYARD_LLM_ENV", os.environ)
            return 7
        responses = [dict(value="jwt"), dict(gateway=URL, token="grant"), {}]
        with (patch.dict(os.environ, env), patch.object(receiver, "request", side_effect=responses) as req,
              patch.object(receiver, "run_grant", side_effect=worker)):
            self.assertEqual(receiver.run(["worker"]), 7)
            req.assert_called_with(URL + "/actions/close", "grant", "POST")

    @unittest.skipUnless(importlib.util.find_spec("jwt"), "optional Actions broker dependency")
    def test_signed_identity(self):
        import jwt
        from cryptography.hazmat.primitives.asymmetric import rsa
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        now = int(time.time())
        body = dict(CLAIMS, iss=ISSUER, aud=URL, sub="example", exp=now+60, iat=now, nbf=now)
        identity = Identity()
        identity.keys = Mock()
        identity.keys.get_signing_key_from_jwt.return_value.key = private.public_key()
        signed = jwt.encode(body, private, algorithm="RS256")
        self.assertEqual(identity(signed, URL)["repository"], REPO)
        with self.assertRaises(PermissionError):
            identity(signed, "https://different.example/v1")

    def test_bootstrap(self):
        import subprocess
        args = [HERE / "bootstrap", REPO, "--workflows", self.root, "--fleet-gateway", URL]
        subprocess.run(args, check=True, capture_output=True)
        caller = (self.root / "status-claimed.yml").read_text()
        self.assertIn("id-token: write", caller)
        self.assertIn("fleet_gateway: '" + URL + "'", caller)
        self.assertNotIn("secrets: inherit", caller)
        self.assertNotIn("workflow_dispatch' ||", caller)
        self.assertFalse((self.root / "status-pick.yml").exists())
        self.assertNotEqual(subprocess.run([*args, "--include-status-pick"], capture_output=True).returncode, 0)

    def test_repository_can_narrow_routes(self):
        self.overlay = 'inherit_runner=true\n[slots]\n"round:1"=["second/backup:medium"]'
        self.assertEqual(self.pick()[0]["provider"], "second")
        self.overlay = 'inherit_runner=true\n[slots]\n"round:1"=["first/primary:low"]'
        with self.assertRaises(PermissionError):
            self.broker.exchange("oidc")

    def test_pending_recovery(self):
        from fleet.picker import recover_pending
        from fleet.actions import installation
        from contextlib import closing
        self.pick()
        with closing(self.registry.connect()) as db, db:
            db.execute("UPDATE pending SET created=created-900")
            db.execute("UPDATE sessions SET expires=expires-900")
        event = dict(event="labeled", label={"name": "status:claimed"}, actor={"id": 101}, id=1,
                     created_at=datetime.fromtimestamp(time.time()-890, timezone.utc).isoformat())
        deletes = []
        def forge(path, *, pages=False, delete=False):
            if pages:
                return [[event]]
            if delete:
                deletes.append(path)
                return
            return self.item()
        recover_pending(self.registry, installation(self.path), forge)
        self.assertEqual(deletes, ["repos/example/app/issues/55/labels/status%3Aclaimed"])
        recover_pending(self.registry, installation(self.path), forge)
        self.assertEqual(len(deletes), 1)

    def test_hold_before_exchange(self):
        from contextlib import closing
        self.pick()
        with closing(self.registry.connect()) as db, db:
            db.execute("INSERT INTO holds VALUES ('first',?)", (int(time.time()) + 600,))
        with self.assertRaises(PermissionError):
            self.broker.exchange("oidc")

    def test_repo_fills_before_write(self):
        with patch("fleet.picker.capacity", side_effect=[(set(), 1), (set(), 0)]):
            self.assertEqual(self.pick(), [])
        self.assertFalse(self.writes)

    def test_http_exchange(self):
        from urllib.request import Request, urlopen
        from urllib.error import HTTPError
        import threading
        from fleet.gateway import server
        self.pick()
        with server(self.registry, 0, self.broker) as http:
            thread = threading.Thread(target=http.serve_forever, args=(.01,), daemon=True)
            thread.start()
            try:
                def post(action, token):
                    req = Request(f"http://127.0.0.1:{http.server_port}/v1/actions/{action}", method="POST",
                                  headers={"Authorization": "Bearer " + token})
                    with urlopen(req, timeout=3) as response:
                        return json.load(response)
                grant = post("claim", "local-identity")
                with self.assertRaises(HTTPError) as rejected:
                    post("claim", "local-identity")
                rejected.exception.close()
                self.assertEqual(rejected.exception.code, 403)
                self.assertEqual(post("close", grant["token"]), {})
                self.assertTrue(self.registry.status()[0]["revoked"])
            finally:
                http.shutdown()
                thread.join()

    def test_cross_repo_priority_and_shared_slot(self):
        self.path.write_text(INSTALLATION.replace("lanes = 2", "lanes = 1") +
                             '\n[repositories."example/second"]\nid=8\nactor_id=101\nimplement=true\n')
        def forge(path, **kwargs):
            if not path.startswith("repos/example/second"):
                return self.api(path, **kwargs)
            if path == "repos/example/second":
                return dict(id=8, default_branch="main", private=True)
            with patch.object(self, "labels", ["status:pick", "priority:p2"]):
                return self.api(path.replace("example/second", REPO), **kwargs)
        rows = tick(self.registry, self.path, False, forge)
        self.assertEqual([r["repo"] for r in rows], ["example/second"])
        self.assertFalse(self.registry.status())

    def test_operator_protection_during_recovery(self):
        from fleet.picker import recover_pending
        from fleet.actions import installation
        from contextlib import closing
        self.pick()
        with closing(self.registry.connect()) as db, db:
            db.execute("UPDATE pending SET created=created-900")
            db.execute("UPDATE sessions SET expires=expires-900")
        event = dict(event="labeled", label={"name": "status:claimed"}, actor={"id": 101}, id=1,
                     created_at=datetime.fromtimestamp(time.time()-890, timezone.utc).isoformat())
        def forge(path, *, pages=False, delete=False):
            self.assertFalse(delete)
            return [[event]] if pages else dict(self.item(), assignees=[{"login":"operator"}])
        recover_pending(self.registry, installation(self.path), forge)

    def test_public_noncollaborator_does_not_block_other_work(self):
        def forge(path, **kwargs):
            if path == "repos/example/app":
                return dict(id=7, default_branch="main", private=False)
            if path.endswith("/collaborators/visitor/permission"):
                raise RuntimeError("HTTP 404")
            if path.endswith("/collaborators/maintainer/permission"):
                return {"permission": "maintain"}
            writer = dict(self.item(), user={"login": "maintainer"})
            if "labels=status%3Apick" in path:
                return [[dict(self.item(), number=56, user={"login":"visitor"}), writer]]
            if path.endswith("issues/55"):
                return writer
            return self.api(path, **kwargs)
        rows = tick(self.registry, self.path, True, forge)
        self.assertEqual([r["issue"] for r in rows], [55])
        self.assertEqual(self.writes, ["repos/example/app/issues/55/labels"])

    def test_permission_service_error_propagates(self):
        from fleet.picker import trusted
        with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
            trusted(REPO, {"user":{"login":"visitor"}}, {}, Mock(side_effect=RuntimeError("HTTP 503")))

    def test_circuit_breaker_trips_in_fleet_picker_without_allocating(self):
        self.issue_events = [
            {"event": "labeled", "label": {"name": "status:pick"}, "created_at": f"2026-12-01T0{i}:00:00Z"}
            for i in range(5)
        ]
        dry = self.pick(apply=False)
        self.assertEqual(len(dry), 1)
        self.assertIn("circuit_breaker", dry[0])
        self.assertFalse(dry[0]["applied"])
        self.assertEqual(self.writes, [])
        self.assertEqual(self.label_writes, [])
        self.assertEqual(self.posted_comments, [])
        self.assertEqual(self.registry.status(), [])

        applied = self.pick(apply=True)
        self.assertEqual(len(applied), 1)
        self.assertIn("circuit_breaker", applied[0])
        self.assertTrue(applied[0]["applied"])
        self.assertEqual(self.writes, [])
        self.assertEqual(self.registry.status(), [])
        self.assertIn(("repos/example/app/issues/55/labels", {"labels": ["status:parked", "needs:human"]}), self.label_writes)
        self.assertIn("repos/example/app/issues/55/labels/status%3Apick", self.deleted)
        self.assertEqual(len(self.posted_comments), 1)
        self.assertTrue(self.posted_comments[0][1].startswith("<!-- circuit-breaker"))

class InstallationTests(unittest.TestCase):
    def test_listener_requires_tls_on_private_interface(self):
        from fleet.gateway import server
        for addr in ("192.168.1.5", "0.0.0.0", "8.8.8.8"):
            with self.assertRaises(ValueError):
                server(None, 0, listen=addr)
        with self.assertRaises(ValueError):
            server(None, 0, key="only-key")

    def test_installation_transport(self):
        from fleet.cli import transport
        from fleet.picker import github
        self.assertIs(transport(None), github)
        with patch("importlib.import_module") as load:
            self.assertIs(transport("installation_api"), load.return_value.github)
            load.assert_called_once_with("installation_api")
