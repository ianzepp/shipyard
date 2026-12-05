"""Shared org-agnostic configuration loader for Shipyard orchestration scripts.

Resolves runtime settings from environment variables and an optional repo-level
`.github/shipyard/config.toml` (or `.github/shipyard.toml`) so Shipyard stays completely
free of org-, host-, or language-specific hardcoding.
"""

from __future__ import annotations

import os
import subprocess
import tomllib
from pathlib import Path
from typing import Any

DEFAULT_TRUSTED_BOTS = frozenset({"github-actions[bot]"})
DEFAULT_SKIP_LABELS = frozenset({
    "epic",
    "other-repo",
    "status:releasing",
    "needs:ceo",
    "ceo-report",
    "needs:release",
    "release",
    "needs:compact",
})
DEFAULT_STRIP_PREFIXES = ("size:", "peer:", "verify:")

_CONFIG_CACHE: dict[str, dict[str, Any]] = {}


def clear_cache() -> None:
    _CONFIG_CACHE.clear()


def find_repo_root(start: str | Path | None = None) -> Path | None:
    if os.environ.get("REPO_DIR"):
        p = Path(os.environ["REPO_DIR"])
        if p.is_dir():
            return p
    cwd = Path(start) if start is not None else Path.cwd()
    for cand in (cwd, *cwd.parents):
        if (cand / ".git").exists():
            return cand
    return cwd if cwd.is_dir() else None


def load_repo_config(repo_root: str | Path | None = None) -> dict[str, Any]:
    """Load the first available configured, canonical, single-file, or legacy config."""
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    key = (str(root.resolve()) if root is not None else "") + "|" + os.environ.get("SHIPYARD_CONFIG", "")
    if key in _CONFIG_CACHE:
        return _CONFIG_CACHE[key]

    data: dict[str, Any] = {}
    candidates: list[Path] = []
    if os.environ.get("SHIPYARD_CONFIG"):
        candidates.append(Path(os.environ["SHIPYARD_CONFIG"]))
    if root is not None:
        candidates.extend([
            root / ".github" / "shipyard" / "config.toml",
            root / ".github" / "shipyard.toml",
            root / ".shipyard" / "config.toml",
        ])
    for cand in candidates:
        if cand.is_file():
            try:
                with open(cand, "rb") as f:
                    parsed = tomllib.load(f)
                if isinstance(parsed, dict):
                    data = parsed
                    break
            except Exception:
                pass
    _CONFIG_CACHE[key] = data
    return data


def resolve_models_toml() -> Path:
    """Resolve `models.toml` path from `MODELS_TOML`, lane root cache, or XDG/home config."""
    env_path = (os.environ.get("MODELS_TOML") or os.environ.get("SHIPYARD_MODELS_TOML") or "").strip()
    if env_path:
        return Path(env_path)
    lane_dir = (os.environ.get("LANE_DIR") or "").strip()
    if lane_dir:
        # Standard lane layout: <root>/trees/<lane> -> <root>/cache/models.toml
        cand = Path(lane_dir).parent.parent / "cache" / "models.toml"
        if cand.is_file():
            return cand
        cand2 = Path(lane_dir) / "cache" / "models.toml"
        if cand2.is_file():
            return cand2
    xdg = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    cand3 = xdg / "shipyard" / "models.toml"
    if cand3.is_file():
        return cand3
    return cand3


def resolve_usage_log() -> Path | None:
    """Resolve optional token usage JSONL log path from env or lane root cache."""
    env_path = (os.environ.get("TOKEN_USAGE_LOG") or os.environ.get("SHIPYARD_TOKEN_USAGE_LOG") or "").strip()
    if env_path:
        return Path(env_path)
    lane_dir = (os.environ.get("LANE_DIR") or "").strip()
    if lane_dir:
        cache_dir = Path(lane_dir).parent.parent / "cache"
        if cache_dir.is_dir():
            return cache_dir / "token-usage.jsonl"
    return None


def trusted_bots(repo_root: str | Path | None = None) -> set[str]:
    """Return trusted automation bot logins from defaults + env + repo config."""
    bots = set(DEFAULT_TRUSTED_BOTS)
    env_raw = os.environ.get("SHIPYARD_TRUSTED_BOTS") or ""
    for item in env_raw.split(","):
        s = item.strip()
        if s:
            bots.add(s)
    cfg = load_repo_config(repo_root).get("repo") or {}
    for item in cfg.get("trusted_bots") or []:
        if isinstance(item, str) and item.strip():
            bots.add(item.strip())
    return bots


def branch_prefix(repo_root: str | Path | None = None) -> str:
    """Return the configured namespace for new managed branches."""
    cfg = load_repo_config(repo_root).get("repo") or {}
    return str(cfg.get("branch_prefix") or os.environ.get("SHIPYARD_BRANCH_PREFIX") or "shipyard").strip() or "shipyard"


def managed_branch_prefixes(repo_root: str | Path | None = None) -> tuple[str, ...]:
    """Include the legacy namespace when recognizing existing branches."""
    return tuple(dict.fromkeys((branch_prefix(repo_root), "agent")))


def gate_labels(repo_root: str | Path | None = None) -> tuple[str, str]:
    """Optional `(gate_label, gate_ruled_label)` pair (e.g. `language` / `language:ruled`)."""
    cfg = load_repo_config(repo_root).get("repo") or {}
    gate = str(cfg.get("gate_label") or os.environ.get("SHIPYARD_GATE_LABEL") or "").strip()
    ruled = str(cfg.get("gate_ruled_label") or os.environ.get("SHIPYARD_GATE_RULED_LABEL") or "").strip()
    if gate and not ruled:
        ruled = f"{gate}:ruled"
    return gate, ruled


def skip_labels(repo_root: str | Path | None = None) -> set[str]:
    """Labels that mark an issue as never auto-worked (unless ruled via `gate_ruled_label`)."""
    out = set(DEFAULT_SKIP_LABELS)
    gate, _ = gate_labels(repo_root)
    if gate:
        out.add(gate)
    env_raw = os.environ.get("SHIPYARD_SKIP_LABELS") or ""
    for item in env_raw.split(","):
        s = item.strip()
        if s:
            out.add(s)
    cfg = load_repo_config(repo_root).get("repo") or {}
    for item in cfg.get("skip_labels") or []:
        if isinstance(item, str) and item.strip():
            out.add(item.strip())
    return out


def strip_label_prefixes(repo_root: str | Path | None = None) -> tuple[str, ...]:
    """Label prefixes stripped when compacting or splitting issues."""
    prefixes = list(DEFAULT_STRIP_PREFIXES)
    cfg = load_repo_config(repo_root).get("repo") or {}
    for item in cfg.get("strip_label_prefixes") or []:
        if isinstance(item, str) and item.strip() and item not in prefixes:
            prefixes.append(item)
    return tuple(prefixes)


def prompt_addendum(stage: str, repo_root: str | Path | None = None) -> str:
    """Return optional repo-specific prompt addendum markdown for `stage` (`triage`, `plan`, `agent`, `review`, `audit`)."""
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    prompts = load_repo_config(root).get("prompts") or {}
    val = prompts.get(stage)
    if isinstance(val, str) and val.strip():
        cand = (root / val.strip()) if root is not None and not os.path.isabs(val.strip()) else Path(val.strip())
        if len(val.strip()) < 260 and "\n" not in val and cand.is_file():
            try:
                return cand.read_text(encoding="utf-8").strip()
            except OSError:
                return ""
        return val.strip()
    if root is not None:
        default_file = root / ".shipyard" / "prompts" / f"{stage}.md"
        if default_file.is_file():
            try:
                return default_file.read_text(encoding="utf-8").strip()
            except OSError:
                return ""
    return ""


def low_priority_labels(repo_root: str | Path | None = None) -> set[str]:
    """Optional repo-specific low-priority labels (deprioritized during slot selection)."""
    cfg = load_repo_config(repo_root).get("repo") or {}
    return {str(x).strip() for x in (cfg.get("low_priority_labels") or []) if str(x).strip()}
