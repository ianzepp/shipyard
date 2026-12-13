"""Installation-local reservations. Only the orchestrator can issue a grant."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time
import tomllib
from urllib.parse import urlsplit

import models
from .adapters import adapt


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def incompatibility(candidate):
    cfg = candidate.provider_cfg
    if candidate.driver != "pi":
        return "native driver requires an adapter"
    if cfg.api not in ("openai-completions", "openai-responses", "anthropic-messages"):
        return "unsupported API"
    if cfg.api == "anthropic-messages" and not cfg.max_tokens:
        return "Messages requires max_tokens"
    url = urlsplit(cfg.base_url or os.getenv(cfg.base_url_env or "", ""))
    if url.port == 0 or url.scheme not in ("http", "https") or not url.hostname or url.query or url.fragment or url.username:
        return "invalid gateway endpoint"
    if cfg.thinking_level_map:
        return "custom thinking map requires an adapter"
    return None


def preflight(config, roles):
    for role in roles or sorted(r for r in models.configured_roles(config) if r.startswith("round:")):
        for candidate in models.resolve_candidates(config, role=role):
            try:
                route = adapt(config, candidate)
                reason = incompatibility(route)
            except ValueError as error:
                route, reason = candidate, str(error)
            yield dict(role=role, provider=candidate.provider, model=candidate.model, driver=candidate.driver,
                       upstream_model=route.model, protocol=route.provider_cfg.api, unsupported=reason)


class Registry:
    def __init__(self, directory, config):
        root = Path(directory)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if root.stat().st_mode & 0o077 or root.stat().st_uid != os.getuid():
            raise ValueError("use a private state directory owned by this account")
        self.path = root / "sessions.db"
        self.source = config
        self.controls = None
        with closing(self.connect()) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, grant_hash TEXT UNIQUE, job TEXT, role TEXT,
                provider TEXT, model TEXT, effort TEXT, expires INTEGER,
                revoked INTEGER DEFAULT 0, busy_until INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS attempts (
                session TEXT, started INTEGER, outcome TEXT, usage TEXT);
            CREATE TABLE IF NOT EXISTS api_routes (
                session TEXT PRIMARY KEY, upstream_model TEXT, protocol TEXT, endpoint TEXT);
            CREATE TABLE IF NOT EXISTS pending (session TEXT PRIMARY KEY, created INTEGER);
            CREATE TABLE IF NOT EXISTS holds (provider TEXT PRIMARY KEY, until INTEGER);
            CREATE INDEX IF NOT EXISTS capacity ON sessions(revoked, expires);
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def enabled(self, repo):
        check = getattr(self.controls, "enabled", None)
        return check is None or check(repo)

    def held(self, candidate, policy):
        check = getattr(self.controls, "held", None)
        return check is not None and check(candidate.provider, candidate.model, policy)

    def policy(self):
        if isinstance(self.source, Path):
            return tomllib.loads(self.source.read_text())
        return self.source

    def candidates(self, role, config=None):
        if config is None:
            config = self.policy()
        if not models.flow_enabled(config, "status_pick"):
            raise ValueError("allocation paused")
        return models.resolve_candidates(config, role=role)

    def routes(self, role, config, overlay=None):
        chain = self.candidates(role, config)
        if overlay is None:
            return chain
        # If the installation configures an optional role (e.g. `round:1:t0`) that a standalone
        # repo overlay omits, fall back to the installation's approved chain rather than rejecting
        # the overlay's alias fallback (`round:1:heavy`) as outside installation policy.
        if role in models.configured_roles(config) and role not in models.configured_roles(overlay):
            return chain
        # Repository policy can reorder or narrow the installation's approved
        # candidates. Never copy upstream settings or credentials from GitHub.
        approved = {(c.provider, c.model, c.reasoning): c for c in chain}
        result = []
        for requested in self.candidates(role, overlay):
            key = requested.provider, requested.model, requested.reasoning
            if key not in approved:
                raise ValueError("repository route outside installation policy")
            result.append(approved[key])
        return result

    def allocate(self, job, role, *, lanes=None, reserve=False, overlay=None, repo_limit=None,
                 external=0, repo_external=0):
        config = self.policy()
        chain = self.routes(role, config, overlay)
        providers = models.materialize_legacy_view(config)["providers"]
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            active = db.execute("""SELECT job,provider,model,role FROM sessions WHERE
                (revoked=0 AND expires>?) OR busy_until>?""", (now, now)).fetchall()
            if repo_limit is not None:
                prefix = job.split("#")[0] + "#"
                if repo_external + sum(row["job"].startswith(prefix) for row in active) >= repo_limit:
                    raise ValueError("capacity exhausted")
            if lanes is not None and len(active) + external >= lanes:
                raise ValueError("capacity exhausted")
            if any(row["job"].split("@")[0].lower() == job.split("@")[0].lower() for row in active):
                raise ValueError("job already reserved")
            held = {r[0] for r in db.execute("SELECT provider FROM holds WHERE until>?", (now,))}
            for candidate in chain:
                provider = candidate.provider
                if provider in held or self.held(candidate, config):
                    continue
                cap = int(providers[provider].get("slots", 4))
                # A legacy agent can occupy any one candidate. Leave headroom
                # under every applicable cap without trusting its model hint.
                if external + sum(r["provider"] == provider for r in active) >= cap:
                    continue
                used = [r for r in active if r["provider"] == provider and r["model"] == candidate.model]
                global_cap = models.candidate_max_slots(config, "", provider, candidate.model)
                role_cap = models.candidate_max_slots(config, role, provider, candidate.model)
                if global_cap is not None and external + len(used) >= global_cap:
                    continue
                if role_cap is not None and external + sum(r["role"] == role for r in used) >= role_cap:
                    continue
                route = adapt(config, candidate)
                reason = incompatibility(route)
                if reason:
                    raise ValueError(reason)
                token = secrets.token_urlsafe(32)
                sid = secrets.token_hex(16)
                db.execute("""INSERT INTO sessions
                    (id,grant_hash,job,role,provider,model,effort,expires)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (sid, digest(token), job, role, provider, candidate.model,
                     candidate.reasoning, now + (600 if reserve else candidate.budget_s)))
                if candidate.driver != "pi":
                    db.execute("INSERT INTO api_routes VALUES (?,?,?,?)",
                               (sid, route.model, route.provider_cfg.api, route.provider_cfg.base_url))
                if reserve:
                    db.execute("INSERT INTO pending VALUES (?,?)", (sid, now))
                return sid, token, candidate.budget_s
            raise ValueError("capacity exhausted")

    @staticmethod
    def pinned(db, sid, policy, candidate):
        route = adapt(policy, candidate)
        saved = db.execute("SELECT upstream_model,protocol,endpoint FROM api_routes WHERE session=?", (sid,)).fetchone()
        current = (route.model, route.provider_cfg.api, route.provider_cfg.base_url)
        if ((saved is None) != (candidate.driver == "pi")
                or saved is not None and tuple(saved) != current or incompatibility(route)):
            raise PermissionError
        return route

    def begin(self, token):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            row = db.execute("""SELECT * FROM sessions WHERE grant_hash=? AND
                revoked=0 AND expires>? AND busy_until<=?""", (digest(token), now, now)).fetchone()
            if not row:
                raise PermissionError
            policy = self.policy()
            for c in self.candidates(row["role"], policy):
                if (c.provider, c.model, c.reasoning) == (row["provider"], row["model"], row["effort"]):
                    c = self.pinned(db, row["id"], policy, c)
                    db.execute("UPDATE sessions SET busy_until=expires WHERE id=?", (row["id"],))
                    attempt = db.execute("INSERT INTO attempts VALUES (?,?,'started',NULL)",
                                         (row["id"], now)).lastrowid
                    return attempt, c, row["expires"]
            raise PermissionError

    def finish(self, attempt, outcome, usage, hold_min=None):
        with closing(self.connect()) as db, db:
            if outcome == "http_429":
                until = int(time.time() + 60 * (hold_min if hold_min is not None else 5))
                db.execute("""INSERT INTO holds SELECT provider, ? FROM sessions WHERE
                    id=(SELECT session FROM attempts WHERE rowid=?)
                    ON CONFLICT(provider) DO UPDATE SET until=max(until,excluded.until)""", (until, attempt))
                db.execute("UPDATE sessions SET revoked=1 WHERE id=(SELECT session FROM attempts WHERE rowid=?)",
                           (attempt,))
            db.execute("UPDATE sessions SET busy_until=0 WHERE id=(SELECT session FROM attempts WHERE rowid=?)",
                       (attempt,))
            db.execute("UPDATE attempts SET outcome=?,usage=? WHERE rowid=?",
                       (outcome, json.dumps(usage), attempt))

    def revoke(self, sid):
        with closing(self.connect()) as db, db:
            if not db.execute("UPDATE sessions SET revoked=1 WHERE id=?", (sid,)).rowcount:
                raise ValueError("unknown session")

    def status(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("""SELECT id,job,role,provider,model,effort,
                expires,revoked,busy_until,started,outcome,usage,
                coalesce((SELECT upstream_model FROM api_routes WHERE session=sessions.id),model) AS upstream_model,
                (SELECT until FROM holds WHERE provider=sessions.provider) AS held_until FROM sessions
                LEFT JOIN attempts ON sessions.id=attempts.session ORDER BY sessions.rowid DESC,
                attempts.rowid DESC LIMIT 100""")]
