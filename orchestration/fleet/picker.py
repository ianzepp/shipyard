"""One fleet pass. Installation policy controls whether GitHub writes are allowed."""
from contextlib import closing
from datetime import datetime
import fcntl
import json
import re
import tempfile
import time
from urllib.parse import quote

import allocation
import config
import gh_tokens
import lifecycle
import runner_session
from .actions import installation
from .registry import Registry


def github(path, *, data=None, pages=False, delete=False):
    args = ["api", path]
    if delete:
        args += ["-X", "DELETE"]
    if pages:
        args += ["--paginate", "--slurp"]
    if data is not None:
        args += ["-X", "POST", "--input", "-"]
    result = gh_tokens.run_gh(args, inp=json.dumps(data) if data is not None else None)
    return None if delete else json.loads(result)


def role_for(labels):
    if "agent:t0" in labels:
        return "round:1:t0"
    return "round:1:heavy" if lifecycle.heavy_round_one(labels) else "round:1"


def eligible(repo, item, cfg, read, *, claimed=False):
    labels = lifecycle.names(item)
    gate, ruled = config.gate_labels(cfg=cfg)
    gate, ruled = gate or "language", ruled or "language:ruled"
    skip = config.skip_labels(cfg=cfg)
    if ruled in labels:
        skip.discard(gate)
    if (not lifecycle.stage_open(item, "status:pick") or not config.implement_enabled(cfg=cfg)
            or not lifecycle.selectable(labels, gate, ruled) or labels & skip
            or ("status:claimed" in labels) != claimed
            or any(label.startswith("agent:") and label not in {"agent:t0", "agent:t1", "agent:t2", "agent:t3"}
                   for label in labels)):
        return False
    count = (item.get("issue_dependencies_summary") or {}).get("blocked_by")
    return (type(count) is int and count == 0
            and not lifecycle.blocked(item, repo, lambda n: read(f"repos/{repo}/issues/{n}")))


def trusted(repo, item, cfg, read):
    login = (item.get("user") or {}).get("login")
    if not login:
        return False
    if login in config.trusted_bots(cfg=cfg):
        return True
    try:
        perm = read(f"repos/{repo}/collaborators/{quote(login, safe='')}/permission")
    except RuntimeError as error:
        if not re.search(r"\b404\b", str(error)):
            raise
        return False
    return perm.get("permission") in {"admin", "maintain", "write"}


def trusted_comment(repo, item, cfg, read):
    if item.get("author_association") in {"OWNER", "MEMBER", "COLLABORATOR"}:
        return True
    return trusted(repo, item, cfg, read)


def trip_circuit_breaker(api, repo, num, names, trip):
    base = f"repos/{repo}/issues/{num}"
    add = [lb for lb in ("status:parked", "needs:human") if lb not in names]
    if add:
        api(base + "/labels", data={"labels": add})
    for lb in lifecycle.AUTOMATION_LABELS:
        if lb in names:
            try:
                api(f"{base}/labels/{quote(lb, safe='')}", delete=True)
            except RuntimeError as error:
                if "404" not in str(error):
                    raise
    api(base + "/comments", data={"body": lifecycle.circuit_breaker_comment(trip, context="fleet-pick")})


def all_items(api, path):
    return [item for page in api(path, pages=True) for item in page]


def pull_state(api, repo, cfg):
    prs = all_items(api, f"repos/{repo}/pulls?state=open&per_page=100")
    return allocation.busy_issues(prs, config.managed_branch_prefixes(cfg=cfg))


def capacity(api, repo, cfg):
    busy, count = pull_state(api, repo, cfg)
    claimed = all_items(api, f"repos/{repo}/issues?state=open&labels=status%3Aclaimed&per_page=100")
    count += sum(1 for item in claimed if item["number"] not in busy
                 and "pull_request" not in item and not lifecycle.protected(item))
    free = max(0, config.max_concurrent_prs(cfg=cfg) - count)
    return busy, free


def snapshot(api, repo, entry, settings):
    info = api(f"repos/{repo}")
    if info["id"] != entry["id"] or info["default_branch"] != "main":
        raise ValueError("repository identity mismatch")
    cfg = lifecycle.repository_settings(repo, api)
    if not runner_session.gateway_matches(cfg.get("repo", {}).get("fleet_gateway"), settings["gateway"]):
        raise ValueError(f"{repo} has not opted into this gateway")
    busy, free = capacity(api, repo, cfg)
    candidates = []
    if free and config.implement_enabled(cfg=cfg):
        low = config.low_priority_labels(cfg=cfg)
        picks = all_items(api, f"repos/{repo}/issues?state=open&labels=status%3Apick&per_page=100")
        for item in picks:
            num = item["number"]
            if num in busy or not eligible(repo, item, cfg, api):
                continue
            if not info["private"] and not trusted(repo, item, cfg, api):
                continue
            labels = lifecycle.names(item)
            if low & labels:
                labels.add("priority:p3")
            blocking = (item.get("issue_dependencies_summary") or {}).get("blocking", 0)
            candidates.append((repo, num, item, labels, blocking, None, item["created_at"]))
    return candidates, free, info["private"]


def occupancy(registry, settings, api, stalled, external):
    """Do not infer another writer's model from a generic workflow title."""
    with closing(registry.connect()) as db:
        jobs = {r[0] for r in db.execute("SELECT job FROM sessions WHERE expires>? AND revoked=0",
                                        (int(time.time()),))}
    for repo in settings["repositories"]:
        for name in ("agent", "status-claimed"):
            for state in ("queued", "pending", "requested", "waiting", "in_progress"):
                path = f"repos/{repo}/actions/workflows/{name}.yml/runs?status={state}&per_page=100"
                for page in api(path, pages=True):
                    for run in page["workflow_runs"]:
                        agent = re.match(r"Agent #([1-9]\d*)\b", run.get("display_title", ""))
                        if name == "agent" and agent:
                            # A run may move from queued to running during this scan.
                            external[repo, run["id"]] = int(agent[1])
                        if state != "in_progress" and run.get("created_at"):
                            age = time.time() - datetime.fromisoformat(run["created_at"]).timestamp()
                            if age >= 600:
                                stalled.add(repo)
                                continue
                        if name == "agent" and agent:
                            continue
                        match = re.match(r"Status Claimed #([1-9]\d*)\b", run["display_title"])
                        if match and name == "status-claimed":
                            key = f"{repo}#{match[1]}@"
                            if key + str(run["id"]) in jobs or key + "pending" in jobs:
                                continue
                        return False
    return True


def recover_pending(registry, settings, api):
    """Release only expired, unredeemed labels still owned by this installation."""
    with closing(registry.connect()) as db, db:
        rows = db.execute("""SELECT id,job,created,expires FROM sessions JOIN pending ON id=session
                            WHERE expires<=? ORDER BY created LIMIT 50""", (int(time.time()),)).fetchall()
        for row in rows:
            repo, issue = row["job"].split("@")[0].split("#")
            entry = settings["repositories"].get(repo)
            if entry and entry["implement"] and registry.enabled(repo):
                base = f"repos/{repo}/issues/{issue}"
                events = all_items(api, base + "/events?per_page=100")
                changes = [e for e in events if e["event"] in ("labeled", "unlabeled")
                           and (e.get("label") or {}).get("name") == "status:claimed"]
                latest = max(changes, key=lambda e: e["id"], default=None)
                if (latest and latest["event"] == "labeled" and latest["actor"]["id"] == entry["actor_id"]
                        and row["created"] <= datetime.fromisoformat(latest["created_at"]).timestamp() < row["expires"]):
                    item = api(base)
                    if lifecycle.stage_open(item, "status:claimed"):
                        api(base + "/labels/status%3Aclaimed", delete=True)
            db.execute("DELETE FROM pending WHERE session=?", (row["id"],))
            db.commit()


def tick(registry, path, apply, api=github):
    settings = installation(path)
    with registry.path.with_suffix(".lock").open("a") as lock, tempfile.TemporaryDirectory() as tmp:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not apply:
            shadow = Registry(tmp, registry.source)
            with closing(registry.connect()) as src, closing(shadow.connect()) as dst:
                src.backup(dst)
            shadow.controls = registry.controls
            registry = shadow
        stalled = set()
        external = {}
        if not occupancy(registry, settings, api, stalled, external):
            return [{"deferred": "unaccounted active workflow"}]
        if apply:
            recover_pending(registry, settings, api)
        candidates, free, private = [], {}, {}
        for repo, entry in settings["repositories"].items():
            if entry["implement"] and repo not in stalled and registry.enabled(repo):
                rows, free[repo], private[repo] = snapshot(api, repo, entry, settings)
                candidates.extend(rows)
        decisions = []
        claimed_count = 0
        for priority, bucket in allocation.order_candidates(candidates, set()):
            for repo, num, original, *_ in bucket:
                if claimed_count >= settings["batch"]:
                    return decisions
                if not free[repo] or any(owner == repo and issue == num
                                         for (owner, _), issue in external.items()):
                    continue
                cfg = lifecycle.repository_settings(repo, api)
                if not runner_session.gateway_matches(cfg.get("repo", {}).get("fleet_gateway"), settings["gateway"]):
                    continue
                busy, available = capacity(api, repo, cfg)
                if not available:
                    continue
                item = api(f"repos/{repo}/issues/{num}")
                if (num in busy or not eligible(repo, item, cfg, api)
                        or item["updated_at"] != original["updated_at"]
                        or lifecycle.names(item) != lifecycle.names(original)
                        or not private[repo] and not trusted(repo, item, cfg, api)):
                    continue
                limits = config.circuit_breaker_limits(cfg=cfg)
                comments = all_items(api, f"repos/{repo}/issues/{num}/comments?per_page=100")
                events = all_items(api, f"repos/{repo}/issues/{num}/events?per_page=100")
                counts = lifecycle.circuit_breaker_counts(
                    comments, events, trusted=lambda c: trusted_comment(repo, c, cfg, api))
                trip = lifecycle.circuit_breaker_trip(counts, limits, action="claim")
                if trip:
                    if apply:
                        trip_circuit_breaker(api, repo, num, lifecycle.names(item), trip)
                    decisions.append(dict(repo=repo, issue=num, circuit_breaker=trip["reasons"], applied=apply))
                    continue
                role = role_for(lifecycle.names(item))
                overlay = config.load_remote_models_config(repo, cfg, api, runner=registry.source)
                try:
                    sid, _, _ = registry.allocate(f"{repo}#{num}@pending", role,
                                                  external=len(external),
                                                  repo_external=sum(owner == repo for owner, _ in external),
                                                  repo_limit=settings["repositories"][repo].get("lanes"),
                                                  lanes=settings["lanes"], reserve=True, overlay=overlay)
                except ValueError as error:
                    if str(error) in ("capacity exhausted", "job already reserved"):
                        continue
                    raise
                if apply:
                    try:
                        api(f"repos/{repo}/issues/{num}/labels", data={"labels": ["status:claimed"]})
                    except Exception:
                        registry.revoke(sid)
                        raise
                with closing(registry.connect()) as db:
                    provider, model = db.execute("SELECT provider,model FROM sessions WHERE id=?", (sid,)).fetchone()
                decisions.append(dict(repo=repo, issue=num, role=role, provider=provider, model=model,
                                      priority=priority, applied=apply))
                claimed_count += 1
                free[repo] -= 1
        return decisions
