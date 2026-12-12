"""Authenticate a claimed Actions run and redeem exactly one existing allocation."""
from contextlib import closing
from datetime import datetime
import json
import re
import secrets
import time
import tomllib

import config
import lifecycle
import models
import runner_session
from .registry import digest

ISSUER = "https://token.actions.githubusercontent.com"


def installation(path):
    data = tomllib.loads(path.read_text())
    runner_session.validate_url(data["gateway"])
    if not data["gateway"].startswith("https://") or not data["repositories"]:
        raise ValueError("expected an HTTPS gateway and managed repositories")
    if not data["workflow_ref"].endswith("/shipyard-status-claimed.yml@refs/heads/main"):
        raise ValueError("expected a trusted reusable workflow on main")
    for repo, entry in data["repositories"].items():
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or type(entry["id"]) is not int or entry["id"] < 1:
            raise ValueError("invalid repository registration")
        if "lanes" in entry and (type(entry["lanes"]) is not int or entry["lanes"] < 1):
            raise ValueError("invalid repository lane limit")
        if type(entry["actor_id"]) is not int or entry["actor_id"] < 1 or type(entry["implement"]) is not bool:
            raise ValueError("invalid allocation owner")
    for key in ("lanes", "batch"):
        if type(data[key]) is not int or data[key] < 1:
            raise ValueError("invalid installation capacity")
    return data


class Identity:
    def __init__(self):
        import jwt
        self.keys = jwt.PyJWKClient(ISSUER + "/.well-known/jwks", timeout=8)

    def __call__(self, token, audience):
        import jwt
        try:
            key = self.keys.get_signing_key_from_jwt(token)
            return jwt.decode(token, key.key, algorithms=["RS256"], issuer=ISSUER,
                              audience=audience, options={"require": ["exp", "iat", "nbf", "sub"]})
        except jwt.PyJWTError:
            raise PermissionError from None


class Broker:
    def __init__(self, registry, path, read, verify):
        self.registry, self.path = registry, path
        self.read, self.verify = read, verify

    def exchange(self, token):
        settings = installation(self.path)
        gateway = settings["gateway"]
        claims = self.verify(token, gateway)
        repo = claims["repository"]
        entry = settings["repositories"][repo]
        expected = dict(repository_id=str(entry["id"]), actor_id=str(entry["actor_id"]),
                        job_workflow_ref=settings["workflow_ref"], ref="refs/heads/main",
                        workflow_ref=f"{repo}/.github/workflows/status-claimed.yml@refs/heads/main",
                        event_name="issues", run_attempt="1", runner_environment="self-hosted")
        run = claims["run_id"]
        if (not entry["implement"] or not self.registry.enabled(repo) or not re.fullmatch("[1-9][0-9]*", run)
                or any(claims.get(k) != v for k, v in expected.items())):
            raise PermissionError
        # Derive the issue from the forge's run record. The runner cannot name
        # its own issue, provider, role, budget, or model.
        meta = self.read(f"repos/{repo}/actions/runs/{run}")
        match = re.fullmatch(r"Status Claimed #([1-9][0-9]*)(?: \([^\n]*\))?", meta["display_title"])
        if (not match or meta["status"] != "in_progress" or meta["run_attempt"] != 1
                or meta["event"] != "issues" or str(meta["actor"]["id"]) != expected["actor_id"]
                or str(meta["repository"]["id"]) != expected["repository_id"]):
            raise PermissionError
        issue = int(match[1])
        created = datetime.fromisoformat(meta["created_at"]).timestamp()
        from .picker import eligible, role_for
        cfg = lifecycle.repository_settings(repo, self.read)
        item = self.read(f"repos/{repo}/issues/{issue}")
        if (not runner_session.gateway_matches(cfg.get("repo", {}).get("fleet_gateway"), gateway) or
                not eligible(repo, item, cfg, self.read, claimed=True)):
            raise PermissionError
        role = role_for(lifecycle.names(item))
        overlay = config.load_remote_models_config(repo, cfg, self.read, runner=self.registry.source)
        return self.bind(f"{repo}#{issue}", run, created, gateway, role, overlay)

    def bind(self, key, run, created, gateway, role, overlay):
        job = f"{key}@{run}"
        with closing(self.registry.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            row = db.execute("""SELECT s.*,p.created FROM sessions s JOIN pending p ON s.id=p.session
                WHERE job=? AND revoked=0 AND expires>?""", (key + "@pending", now)).fetchone()
            if (not row or created < row["created"] or row["role"] != role
                    or db.execute("SELECT 1 FROM sessions WHERE job=?", (job,)).fetchone()):
                raise PermissionError
            if db.execute("SELECT 1 FROM holds WHERE provider=? AND until>?", (row["provider"], now)).fetchone():
                raise PermissionError
            policy = self.registry.policy()
            for candidate in self.registry.routes(role, policy, overlay):
                if (candidate.provider, candidate.model, candidate.reasoning) != (
                        row["provider"], row["model"], row["effort"]):
                    continue
                if not self.registry.enabled(key.split("#")[0]) or self.registry.held(candidate, policy):
                    raise PermissionError
                self.registry.pinned(db, row["id"], policy, candidate)
                token = secrets.token_urlsafe(32)
                expires = now + candidate.budget_s
                db.execute("UPDATE sessions SET job=?,grant_hash=?,expires=? WHERE id=?",
                           (job, digest(token), expires, row["id"]))
                db.execute("DELETE FROM pending WHERE session=?", (row["id"],))
                return dict(job=job, token=token, gateway=gateway, budget_s=candidate.budget_s,
                            expires=expires, status_reject=models.flow_enabled(policy, "status_reject"))
            raise PermissionError

    def close(self, token):
        with closing(self.registry.connect()) as db, db:
            db.execute("UPDATE sessions SET revoked=1 WHERE grant_hash=?", (digest(token),))

    def post(self, handler):
        auth = handler.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return handler.send_error(401)
        try:
            if handler.path == "/v1/actions/claim":
                payload = self.exchange(auth[7:])
            else:
                self.close(auth[7:])
                payload = {}
        except (KeyError, PermissionError, TypeError, ValueError, RuntimeError, OSError):
            return handler.send_error(403)
        body = json.dumps(payload).encode()
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(body)))
        handler.send_header("Cache-Control", "no-store")
        handler.end_headers()
        handler.wfile.write(body)
