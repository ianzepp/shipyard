"""Opt-in GitHub intake. Only add status:triage to untouched, eligible issues."""
from datetime import datetime
import fcntl
import re
import time

import config
import lifecycle
import models
import runner_session
from .actions import installation
from .picker import all_items, github, pull_state, trusted


def eligible(item, author, cutoff):
    if (item.get("state") != "open" or "pull_request" in item or item.get("locked") is not False
            or item.get("labels") != [] or item.get("assignees") != [] or item.get("assignee")
            or (item.get("user") or {}).get("id") != author
            or (item.get("issue_dependencies_summary") or {}).get("blocked_by") != 0
            or (item.get("sub_issues_summary") or {}).get("total") != 0):
        return False
    created = datetime.fromisoformat(item["created_at"])
    return created.tzinfo is not None and created.timestamp() < cutoff


def enabled(registry, repo, entry):
    return (entry["implement"] and registry.enabled(repo)
            and models.flow_enabled(registry.policy(), "triage"))


def settings_for(repo, settings, api):
    cfg = lifecycle.repository_settings(repo, api)
    if (config.implement_enabled(cfg=cfg)
            and runner_session.gateway_matches(cfg.get("repo", {}).get("fleet_gateway"), settings["gateway"])):
        return cfg
    return None


def read_issue(api, path):
    """A missing issue or dependency holds this candidate only."""
    try:
        return api(path)
    except RuntimeError as exc:
        if not re.search(r"\bHTTP\s+404\b", str(exc)):
            raise
        return None


def tick(registry, path, apply, api=github):
    with registry.path.with_suffix(".intake.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        settings = installation(path)
        if "intake" not in settings:
            return []
        author = settings["intake"]["author_id"]
        minutes = settings["intake"].get("grace_minutes", 15)
        if type(author) is not int or author <= 0 or type(minutes) is not int or minutes < 1:
            raise ValueError("invalid intake author or grace period")
        cutoff = time.time() - minutes * 60
        candidates = []
        for repo, entry in settings["repositories"].items():
            if not enabled(registry, repo, entry):
                continue
            info = api(f"repos/{repo}")
            if info["id"] != entry["id"] or info["default_branch"] != "main":
                raise ValueError("repository identity mismatch")
            cfg = settings_for(repo, settings, api)
            if cfg is None:
                continue
            items = all_items(api, f"repos/{repo}/issues?state=open&sort=created&direction=asc&per_page=100")
            for item in items:
                if eligible(item, author, cutoff):
                    candidates.append((item["created_at"], repo, item["number"], info["private"]))

        decisions = []
        seen = set()
        for _, repo, num, private in sorted(candidates):
            if (repo, num) in seen:
                continue
            seen.add((repo, num))
            entry = settings["repositories"][repo]
            if not enabled(registry, repo, entry):
                continue
            cfg = settings_for(repo, settings, api)
            if cfg is None or num in pull_state(api, repo, cfg)[0]:
                continue
            base = f"repos/{repo}/issues/{num}"
            current = read_issue(api, base)
            if (not current or current["number"] != num or not eligible(current, author, cutoff)
                    or lifecycle.blocked(current, repo, lambda n: read_issue(api, f"repos/{repo}/issues/{n}"))
                    or not private and not trusted(repo, current, cfg, api)):
                continue
            if apply:
                api(base + "/labels", data={"labels": ["status:triage"]})
            decisions.append(dict(repo=repo, issue=num, applied=apply))
            if len(decisions) >= settings["batch"]:
                break
        return decisions
