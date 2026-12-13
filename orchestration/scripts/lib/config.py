"""Layered organization and repository configuration for Shipyard scripts."""

from __future__ import annotations

import base64
import datetime
import json
import math
import os
import re
import subprocess
import tempfile
import urllib.request
import tomllib
from pathlib import Path
from typing import Any

DEFAULT_TRUSTED_BOTS = frozenset({"github-actions[bot]"})
DEFAULT_SKIP_LABELS = frozenset({
    "epic",
    "other-repo",
    "status:releasing",
    "status:ignore",
    "needs:ceo",
    "ceo-report",
    "cto-report",
    "needs:mentat",
    "mentat-report",
    "needs:release",
    "release",
    "needs:compact",
    "needs:auditor",
    "needs:close-check",
    "close-check-report",
})
DEFAULT_STRIP_PREFIXES = ("size:", "peer:", "verify:")
DEFAULT_TIERS = ("t0", "t1", "t2", "t3")

_CONFIG_CACHE: dict[str, dict[str, Any]] = {}
_MODELS_TEMP: tempfile.TemporaryDirectory | None = None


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


_ADDITIVE_KEYS = frozenset({"trusted_bots", "skip_labels", "strip_label_prefixes", "archetypes"})


def merge_org_config(org: dict, repo: dict) -> dict:
    """Merge named tables recursively; selected lists are ordered unions."""
    merged = {}
    for key, value in org.items():
        if isinstance(value, dict):
            merged[key] = merge_org_config(value, {})
        elif key in _ADDITIVE_KEYS and isinstance(value, list):
            unique = []
            for item in value:
                if item not in unique:
                    unique.append(item)
            merged[key] = unique
        else:
            merged[key] = value
    for key, value in repo.items():
        previous = merged.get(key)
        if isinstance(previous, dict) and isinstance(value, dict):
            merged[key] = merge_org_config(previous, value)
        elif key in _ADDITIVE_KEYS and isinstance(value, list) and (previous is None or isinstance(previous, list)):
            result = []
            for item in (previous or []) + value:
                if item not in result:
                    result.append(item)
            merged[key] = result
        else:
            merged[key] = value
    return merged


def _local_org_file(name: str) -> Path | None:
    directory = os.environ.get("SHIPYARD_ORG_CONFIG_DIR", "").strip()
    if not directory:
        return None
    root = Path(directory).resolve()
    path = root / ".github" / "shipyard" / name
    if not path.resolve().is_relative_to(root):
        raise ValueError("org configuration path escapes checkout")
    return path


def _org_owner(repo: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("invalid repository name")
    return repo.split("/", 1)[0]


def _is_unauthenticated_gh_error(text: str) -> bool:
    if any(
        os.environ.get(k)
        for k in (
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "GH_READ_TOKEN",
            "SHIPYARD_API_TOKEN",
            "GH_ENTERPRISE_TOKEN",
            "GITHUB_ENTERPRISE_TOKEN",
        )
    ):
        return False
    low = (text or "").lower()
    return (
        "gh auth login" in low
        or "not logged into any github hosts" in low
        or "populate the gh_token environment variable" in low
        or "set the gh_token environment variable" in low
        or "to use github cli in a github actions workflow" in low
    )


def _org_contents(repo: str, path: str, api) -> bytes | None:
    owner = _org_owner(repo)
    try:
        content = api(f"repos/{owner}/.github/contents/{path}?ref=main")
    except RuntimeError as exc:
        text = str(exc)
        if re.search(r"\b(?:HTTP\s+)?404\b", text) or _is_unauthenticated_gh_error(text):
            return None
        raise RuntimeError("Unable to fetch organization configuration") from None
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("Unable to fetch organization configuration") from None
    if not isinstance(content, dict):
        raise ValueError("invalid organization content")
    if content.get("type", "file") != "file" or content.get("encoding", "base64") != "base64":
        raise ValueError("invalid organization content")
    try:
        data = base64.b64decode("".join(content["content"].split()), validate=True)
    except (KeyError, ValueError, TypeError):
        raise ValueError("invalid organization content") from None
    if len(data) > ORG_ASSET_MAX_BYTES:
        raise ValueError("organization content exceeds byte limit")
    return data


def _org_data(name: str) -> bytes | None:
    if os.environ.get("SHIPYARD_ORG_CONFIG_DIR", "").strip():
        path = _local_org_file(name)
        try:
            with path.open("rb") as f:
                data = f.read(ORG_ASSET_MAX_BYTES + 1)
        except FileNotFoundError:
            return None
        if len(data) > ORG_ASSET_MAX_BYTES:
            raise ValueError("organization content exceeds byte limit")
        return data
    repo = os.environ.get("REPO", "")
    if not repo:
        return None
    try:
        from . import gh_tokens
    except ImportError:
        import gh_tokens
    def api(path):
        return json.loads(gh_tokens.run_gh(["api", path], retry_not_found=True))
    return _org_contents(repo, ".github/shipyard/" + name, api)


def inherit_org_config(repo_cfg: dict, org_cfg: dict) -> dict:
    settings = repo_cfg.get("repo", {})
    if not isinstance(settings, dict):
        raise ValueError("repo must be a table")
    inherit = settings.get("inherit_org", True)
    if not isinstance(inherit, bool):
        raise ValueError("inherit_org must be a boolean")
    if not inherit:
        return repo_cfg
    baseline = dict(org_cfg)
    if isinstance(baseline.get("repo"), dict):
        baseline["repo"] = {k: v for k, v in baseline["repo"].items() if k != "inherit_org"}
    return merge_org_config(baseline, repo_cfg)


def layer_org_config(repo_cfg: dict) -> dict:
    settings = inherit_org_config(repo_cfg, {}).get("repo", {})
    if not settings.get("inherit_org", True):
        return repo_cfg
    org_data = _org_data("config.toml")
    return inherit_org_config(repo_cfg, tomllib.loads(org_data.decode("utf-8")) if org_data is not None else {})


def explicit_repo_config() -> dict | None:
    path = os.environ.get("SHIPYARD_CONFIG", "").strip()
    if path and Path(path).is_file():
        with open(path, "rb") as f:
            return tomllib.load(f)
    return None


def remote_org_config(repo: str, repo_cfg: dict, api) -> dict:
    """Merge a zero-clone caller's config with the trusted org main branch."""
    if not inherit_org_config(repo_cfg, {}).get("repo", {}).get("inherit_org", True):
        return repo_cfg
    data = (_org_data("config.toml") if os.environ.get("SHIPYARD_ORG_CONFIG_DIR", "").strip()
            else _org_contents(repo, ".github/shipyard/config.toml", api))
    return inherit_org_config(repo_cfg, tomllib.loads(data.decode("utf-8")) if data is not None else {})


def _read_repo_config(root: Path | None) -> dict[str, Any]:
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
            with open(cand, "rb") as f:
                data = tomllib.load(f)
            break
    return data


def load_repo_config(repo_root: str | Path | None = None) -> dict[str, Any]:
    """Load the first available configured, canonical, single-file, or legacy config."""
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    key = "|".join((str(root.resolve()) if root is not None else "",
                    os.environ.get("SHIPYARD_CONFIG", ""),
                    os.environ.get("SHIPYARD_ORG_CONFIG_DIR", ""),
                    os.environ.get("REPO", "")))
    if key not in _CONFIG_CACHE:
        _CONFIG_CACHE[key] = layer_org_config(_read_repo_config(root))
    return _CONFIG_CACHE[key]


def parse_interval_seconds(spec: str) -> int:
    """Parse a positive compact cadence or named interval."""
    if not isinstance(spec, str):
        raise ValueError("interval must be a string")
    aliases = {"hourly": 3600, "daily": 86400, "weekly": 604800}
    if spec in aliases:
        return aliases[spec]
    match = re.fullmatch(r"([0-9]+)([mhdw])", spec)
    if not match or int(match.group(1)) <= 0:
        raise ValueError(f"invalid interval: {spec!r}")
    return int(match.group(1)) * {"m": 60, "h": 3600, "d": 86400, "w": 604800}[match.group(2)]


def scheduled_workflows(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> list[dict]:
    """Return enabled, validated workflow schedules from repository config."""
    workflows = (load_repo_config(repo_root) if cfg is None else cfg).get("workflows", {})
    if not isinstance(workflows, dict):
        raise ValueError("workflows must be a table")
    result = []
    for name, settings in workflows.items():
        if not isinstance(settings, dict):
            raise ValueError("workflow settings must be a table")
        if "every" not in settings:
            continue
        workflow = settings.get("workflow", name)
        if not isinstance(workflow, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*\.ya?ml", workflow) or ".." in workflow:
            raise ValueError(f"unsafe workflow filename: {workflow!r}")
        enabled = settings.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError("workflow enabled must be a boolean")
        every = settings["every"]
        if isinstance(every, str):
            every = every.strip().lower()
        if not enabled or (isinstance(every, str) and every.strip().lower() == "off"):
            continue
        interval = parse_interval_seconds(every)
        ref = settings.get("ref", "main")
        inputs = settings.get("inputs", {})
        if (not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9._/-]+", ref)
                or ".." in ref or ref.startswith(("refs/pull/", "/")) or not isinstance(inputs, dict)):
            raise ValueError("invalid workflow ref or inputs")
        if any(not isinstance(v, (str, int, float, bool)) for v in inputs.values()):
            raise ValueError("workflow inputs must be scalar values")
        if "workflow" in settings:
            if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,79}", name):
                raise ValueError("invalid schedule name")
            if "shipyard_job" in inputs:
                raise ValueError("shipyard_job is reserved for the schedule name")
            inputs = {**inputs, "shipyard_job": name}
        result.append({"workflow": workflow, "every": every, "interval_s": interval,
                       "enabled": enabled, "ref": ref,
                       "inputs": {str(k): str(v).lower() if isinstance(v, bool) else str(v) for k, v in inputs.items()}})
    return result


def _repo_models(root: Path | None, trusted_ref: str | None) -> Path | None:
    if root is None:
        return None
    if trusted_ref is None:
        path = root / ".github/shipyard/models.toml"
        return path if path.is_file() else None
    result = subprocess.run(
        ["git", "show", "--no-ext-diff", "--no-textconv", "--end-of-options",
         f"{trusted_ref}:.github/shipyard/models.toml"],
        cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False,
    )
    if result.returncode:
        return None
    fd, name = tempfile.mkstemp(prefix="shipyard-trusted-models-", suffix=".toml",
                                dir=os.environ.get("RUNNER_TEMP") or None)
    with os.fdopen(fd, "wb") as f:
        f.write(result.stdout)
    return Path(name)


class _HTTPSRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            fp.close()
            raise ValueError("insecure redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fallback_models() -> Path:
    for key in ("MODELS_TOML", "SHIPYARD_MODELS_TOML"):
        value = os.environ.get(key, "").strip()
        if value and Path(value).is_file():
            return Path(value)
    url = os.environ.get("MODELS_TOML_URL", "").strip()
    if url:
        if not url.startswith("https://"):
            raise ValueError("MODELS_TOML_URL must use HTTPS")
        global _MODELS_TEMP
        if os.environ.get("RUNNER_TEMP"):
            cache_dir = Path(os.environ["RUNNER_TEMP"])
        else:
            if _MODELS_TEMP is None:
                _MODELS_TEMP = tempfile.TemporaryDirectory(prefix="shipyard-models-")
            cache_dir = Path(_MODELS_TEMP.name)
        cache = cache_dir / "shipyard-models.toml"
        if cache.is_file():
            return cache
        try:
            request = urllib.request.Request(url)
            if os.environ.get("MODELS_TOML_TOKEN"):
                request.add_unredirected_header("Authorization", "Bearer " + os.environ["MODELS_TOML_TOKEN"])
            with urllib.request.build_opener(_HTTPSRedirectHandler()).open(request, timeout=15) as response:
                if not response.geturl().startswith("https://"):
                    raise ValueError("insecure redirect")
                data = response.read()
            fd, tmp = tempfile.mkstemp(prefix=".shipyard-models-", dir=cache_dir)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(data)
                os.replace(tmp, cache)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        except Exception:
            raise RuntimeError("Unable to fetch MODELS_TOML_URL") from None
        return cache
    lane_dir = os.environ.get("LANE_DIR", "").strip()
    if lane_dir:
        for cand in (Path(lane_dir).parent.parent / "cache/models.toml",
                     Path(lane_dir) / "cache/models.toml"):
            if cand.is_file():
                return cand
    xdg = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return xdg / "shipyard/models.toml"


def _models_mod():
    try:
        from . import models as mod
    except ImportError:
        import models as mod
    return mod


def _validate_models(cfg: dict) -> dict:
    return _models_mod().validate_models_config(cfg)


def _merge_gateway_tables(base_raw: dict, override_raw: dict) -> dict:
    """Merge gateway/provider tables while enforcing monotonic hub bounds and credential isolation."""
    if not isinstance(base_raw, dict) or not isinstance(override_raw, dict):
        raise ValueError("providers must be a table")
    merged: dict[str, dict] = {}
    for name, val in base_raw.items():
        if not isinstance(val, dict):
            raise ValueError(f"provider {name} must be a table")
        if "slots" in val and (type(val["slots"]) is not int or val["slots"] < 0):
            raise ValueError(f"provider {name}: slots must be a non-negative integer")
        entry = dict(val)
        if entry.get("slots") == 0:
            entry["enabled"] = False
        merged[name] = entry
    for name, prov in override_raw.items():
        if not isinstance(prov, dict):
            raise ValueError(f"provider {name} must be a table")
        if "api_key_file" in prov:
            raise ValueError(f"provider {name}: downstream config cannot set api_key_file")
        if "slots" in prov and (type(prov["slots"]) is not int or prov["slots"] < 0):
            raise ValueError(f"provider {name}: slots must be a non-negative integer")
        if "hold_min" in prov and (
            isinstance(prov["hold_min"], bool)
            or not isinstance(prov["hold_min"], (int, float))
            or not math.isfinite(prov["hold_min"])
            or prov["hold_min"] < 0
        ):
            raise ValueError(f"provider {name}: hold_min must be a non-negative finite number")
        base_prov = merged.get(name, {})
        combined = {**base_prov, **prov}
        # If the runner/hub gateway holds credentials (api_key_file/api_key_env), downstream
        # repo/org configs cannot redirect base_url/driver/command/credentials.
        if base_prov.get("api_key_file") or base_prov.get("api_key_env"):
            for locked in ("base_url", "base_url_env", "api_key_file", "api_key_env", "driver", "command"):
                if locked in base_prov:
                    combined[locked] = base_prov[locked]
                else:
                    combined.pop(locked, None)
        if base_prov.get("enabled") is False:
            combined["enabled"] = False
        if base_prov.get("shared_quota") is True:
            combined["shared_quota"] = True
        b_slots, o_slots = base_prov.get("slots"), prov.get("slots")
        if type(b_slots) is int and b_slots >= 0:
            combined["slots"] = min(b_slots, o_slots) if (type(o_slots) is int and o_slots >= 0) else b_slots
        if combined.get("slots") == 0:
            combined["enabled"] = False
        b_hold, o_hold = base_prov.get("hold_min"), prov.get("hold_min")
        if isinstance(b_hold, (int, float)) and not isinstance(b_hold, bool):
            if isinstance(o_hold, (int, float)) and not isinstance(o_hold, bool):
                combined["hold_min"] = max(b_hold, o_hold)
            else:
                combined["hold_min"] = b_hold
        merged[name] = combined
    return merged


def _merge_models(merged: dict, cfg: dict) -> dict:
    mod = _models_mod()
    base_unified = mod.is_unified_models_config(merged)
    over_unified = mod.is_unified_models_config(cfg)

    if not base_unified and not over_unified:
        # Pure legacy merge path (preserved verbatim for backwards compatibility).
        merged = dict(merged)
        for key, value in cfg.items():
            if key == "providers":
                if not isinstance(value, dict) or not isinstance(merged.get(key, {}), dict):
                    raise ValueError("providers must be a table")
                merged[key] = _merge_gateway_tables(merged.get(key, {}), value)
            elif key == "flows":
                if not isinstance(value, dict) or not isinstance(merged.get(key, {}), dict):
                    raise ValueError("flows must be a table")
                base_flows = merged.get(key, {})
                merged_flows = {**base_flows, **value}
                for fk, fv in base_flows.items():
                    if fv is False:
                        merged_flows[fk] = False
                merged[key] = merged_flows
            elif key in ("models", "roles"):
                identity = "tier" if key == "models" else "name"
                replaced = {row.get(identity) for row in value}
                merged[key] = [row for row in merged.get(key, []) if row.get(identity) not in replaced] + value
            else:
                merged[key] = value
        return merged

    # Unified merge path (auto-normalizing either side if legacy/unified are mixed).
    base = dict(merged) if base_unified else mod.legacy_to_unified(merged, as_repo_overlay=False)
    base_gws = mod._merged_raw_gateways(base)
    over = dict(cfg) if over_unified else mod.legacy_to_unified(cfg, as_repo_overlay=True, base_gateways=base_gws)

    result = dict(base)

    # Combine providers & gateways enforcing hub kill-switches and slot/hold bounds across both.
    over_gws = mod._merged_raw_gateways(over)
    if base_gws or over_gws:
        result["gateways"] = _merge_gateway_tables(base_gws, over_gws)
        result.pop("providers", None)

    # Monotonic flows (any False in base stays False).
    if "flows" in over:
        if not isinstance(over["flows"], dict) or not isinstance(result.get("flows", {}), dict):
            raise ValueError("flows must be a table")
        base_flows = result.get("flows", {})
        merged_flows = {**base_flows, **over["flows"]}
        for fk, fv in base_flows.items():
            if fv is False:
                merged_flows[fk] = False
        result["flows"] = merged_flows

    # Merge unified [models] table while keeping hub [models.overrides] immutable downstream.
    base_models = dict(result.get("models") or {}) if isinstance(result.get("models"), dict) else {}
    over_models = over.get("models")
    if over_models is not None:
        if not isinstance(over_models, dict):
            raise ValueError("models must be a table")
        hub_overrides = base_models.get("overrides")
        for mk, mv in over_models.items():
            if mk == "overrides":
                # Downstream org/repo files cannot override or clear hub [models.overrides].
                continue
            base_models[mk] = mv
        if hub_overrides is not None:
            base_models["overrides"] = hub_overrides
    if base_models:
        result["models"] = base_models

    # Merge extends and active slot overrides (validate before modifying).
    base_slots = mod._extract_slot_overrides(result)
    over_slots = mod._extract_slot_overrides(over)
    prev_extends = result.get("extends") or (
        "shipyard/default" if isinstance(base_models.get("shipyard/default"), dict) else None
    )
    new_extends = over.get("extends")
    if new_extends is not None:
        result["extends"] = new_extends

    # Strip raw top-level slot lists / tiers / roles from result and consolidate into `slots`.
    for k in list(result.keys()):
        if k in ("slots", "tiers", "roles") or (
            k not in mod._RESERVED_TOP_KEYS and isinstance(result[k], list) and all(isinstance(x, str) for x in result[k])
        ):
            result.pop(k, None)
    # If downstream switches `extends` to a genuinely different preset, drop earlier layer's
    # slot overrides so an org's legacy/different-preset slots cannot shadow the repo's preset.
    switched_preset = new_extends is not None and new_extends != prev_extends
    merged_slots = dict(over_slots) if switched_preset else {**base_slots, **over_slots}
    if merged_slots:
        result["slots"] = merged_slots

    # Merge budgets, limits (hub upper bound), and aliases.
    if "budgets" in over:
        if not isinstance(over["budgets"], dict):
            raise ValueError("budgets must be a table")
        result["budgets"] = {**(result.get("budgets") or {}), **over["budgets"]}
    if "limits" in over:
        if not isinstance(over["limits"], dict):
            raise ValueError("limits must be a table")
        base_limits = dict(result.get("limits") or {})
        for lk, lv in over["limits"].items():
            if type(lv) is not int or lv <= 0:
                raise ValueError(f"limits.{lk} must be a positive integer")
            prev = base_limits.get(lk)
            base_limits[lk] = min(prev, lv) if type(prev) is int else lv
        result["limits"] = base_limits
    if "aliases" in over:
        if not isinstance(over["aliases"], dict):
            raise ValueError("aliases must be a table")
        result["aliases"] = {**(result.get("aliases") or {}), **over["aliases"]}

    # Preserve non-slot scalar metadata keys (e.g. inherit_runner).
    for key, value in over.items():
        if key in ("providers", "gateways", "flows", "models", "extends", "slots", "tiers", "roles", "budgets", "limits", "aliases"):
            continue
        if isinstance(value, list) and all(isinstance(x, str) for x in value):
            continue
        result[key] = value
    return result


def _default_inherit_runner(cfg: dict) -> bool:
    """Unified repo configs without their own gateways inherit runner config by default."""
    if "extends" in cfg:
        return True
    mod = _models_mod()
    return mod.is_unified_models_config(cfg) and not cfg.get("gateways") and not cfg.get("providers")


def _reject_downstream_key_files(cfg: dict) -> None:
    for section in ("providers", "gateways"):
        table = cfg.get(section)
        if isinstance(table, dict):
            for name, prov in table.items():
                if isinstance(prov, dict) and "api_key_file" in prov:
                    raise ValueError(f"provider {name}: downstream config cannot set api_key_file")


def _load_repo_models(repo: Path, *, runner: Path | None = None) -> tuple[dict, bool]:
    with repo.open("rb") as f:
        cfg = tomllib.load(f)
    _reject_downstream_key_files(cfg)
    if "inherit_runner" in cfg and not isinstance(cfg["inherit_runner"], bool):
        raise ValueError("inherit_runner must be a boolean")
    if not cfg.get("inherit_runner", _default_inherit_runner(cfg)):
        return _validate_models(cfg), False
    fallback = runner if runner is not None else _fallback_models()
    if not fallback.is_file():
        return _validate_models(cfg), False
    with fallback.open("rb") as f:
        merged = tomllib.load(f)
    return _validate_models(_merge_models(merged, cfg)), True


def _org_models(root: Path | None, trusted_ref: str | None) -> Path | None:
    explicit = explicit_repo_config()
    if explicit is not None:
        settings = inherit_org_config(explicit, {}).get("repo", {})
    elif trusted_ref is not None and root is not None:
        repo_cfg = {}
        for path in (".github/shipyard/config.toml", ".github/shipyard.toml", ".shipyard/config.toml"):
            result = subprocess.run(
                ["git", "show", "--no-ext-diff", "--no-textconv", "--end-of-options",
                 f"{trusted_ref}:{path}"], cwd=root,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
            if result.returncode == 0:
                repo_cfg = tomllib.loads(result.stdout.decode("utf-8"))
                break
        settings = inherit_org_config(repo_cfg, {}).get("repo", {})
    else:
        settings = inherit_org_config(_read_repo_config(root), {}).get("repo", {})
    data = _org_data("models.toml") if settings.get("inherit_org", True) else None
    if data is None:
        return None
    fd, name = tempfile.mkstemp(prefix="shipyard-org-models-", suffix=".toml",
                                dir=os.environ.get("RUNNER_TEMP") or None)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return Path(name)


def _merged_org_models(org: Path, repo: Path | None, *, runner: Path | None = None) -> dict:
    with org.open("rb") as f:
        org_cfg = tomllib.load(f)
    _reject_downstream_key_files(org_cfg)
    if "inherit_runner" in org_cfg and not isinstance(org_cfg["inherit_runner"], bool):
        raise ValueError("inherit_runner must be a boolean")
    cfg = org_cfg
    if org_cfg.get("inherit_runner", True):
        fallback = runner if runner is not None else _fallback_models()
        if fallback.is_file():
            with fallback.open("rb") as f:
                cfg = _merge_models(tomllib.load(f), org_cfg)
    if repo is not None:
        with repo.open("rb") as f:
            override = tomllib.load(f)
        _reject_downstream_key_files(override)
        if "inherit_runner" in override and not isinstance(override["inherit_runner"], bool):
            raise ValueError("inherit_runner must be a boolean")
        cfg = _merge_models(cfg, override)
    return _validate_models(cfg)


def load_remote_models_config(repo: str, repo_cfg: dict, api, *, runner: Path | None = None) -> dict:
    """Resolve model tiers for REST-only callers from the target's main branch."""
    _org_owner(repo)
    try:
        content = api(f"repos/{repo}/contents/.github/shipyard/models.toml?ref=main")
    except RuntimeError as exc:
        if not re.search(r"\b(?:HTTP\s+)?404\b", str(exc)):
            raise RuntimeError("Unable to fetch repository models") from None
        content = None
    else:
        if content is None:
            raise ValueError("invalid repository models content")
    repo_data = None
    if content is not None:
        if content.get("type", "file") != "file" or content.get("encoding", "base64") != "base64":
            raise ValueError("invalid repository models content")
        try:
            repo_data = base64.b64decode("".join(content["content"].split()), validate=True)
        except (KeyError, ValueError, TypeError):
            raise ValueError("invalid repository models content") from None
        if len(repo_data) > ORG_ASSET_MAX_BYTES:
            raise ValueError("repository models exceed byte limit")
    settings = inherit_org_config(repo_cfg, {}).get("repo", {})
    org_data = None
    if settings.get("inherit_org", True):
        org_data = (_org_data("models.toml") if os.environ.get("SHIPYARD_ORG_CONFIG_DIR", "").strip()
                    else _org_contents(repo, ".github/shipyard/models.toml", api))
    with tempfile.TemporaryDirectory(prefix="shipyard-remote-models-") as td:
        repo_path = Path(td) / "repo.toml" if repo_data is not None else None
        org_path = Path(td) / "org.toml" if org_data is not None else None
        if repo_path is not None:
            repo_path.write_bytes(repo_data)
        if org_path is not None:
            org_path.write_bytes(org_data)
            return _merged_org_models(org_path, repo_path, runner=runner)
        if repo_path is not None:
            return _load_repo_models(repo_path, runner=runner)[0]
    path = runner if runner is not None else _fallback_models()
    if not path.is_file():
        return {}
    with path.open("rb") as f:
        return _validate_models(tomllib.load(f))


def _toml_string(value: str) -> str:
    # JSON leaves DEL literal when emitting Unicode; TOML requires it escaped.
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def _toml_value(value: Any) -> str:
    # Inline tables let a resolved file represent arbitrary TOML tables without
    # depending on a third-party TOML writer. Values came from tomllib.
    if isinstance(value, str):
        return _toml_string(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
        return value.isoformat()
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, dict):
        return "{ " + ", ".join(_toml_string(k) + " = " + _toml_value(v) for k, v in value.items()) + " }"
    raise ValueError("unsupported TOML value")


def resolve_models_toml(repo_root: str | Path | None = None, *, trusted_ref: str | None = None) -> Path:
    """Resolve a path, materializing inherited configurations for file-based callers."""
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    repo = _repo_models(root, trusted_ref)
    org = _org_models(root, trusted_ref)
    keep_repo_path = False
    try:
        if org is not None:
            cfg = _merged_org_models(org, repo)
        else:
            if repo is None:
                return _fallback_models()
            cfg, inherited = _load_repo_models(repo)
            if not inherited:
                keep_repo_path = True
                return repo
    finally:
        if org is not None:
            org.unlink(missing_ok=True)
        if trusted_ref is not None and repo is not None and not keep_repo_path:
            repo.unlink(missing_ok=True)
    fd, name = tempfile.mkstemp(prefix="shipyard-merged-models-", suffix=".toml",
                                dir=os.environ.get("RUNNER_TEMP") or None)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        for key, value in cfg.items():
            f.write(_toml_string(key) + " = " + _toml_value(value) + "\n")
    return Path(name)


def load_models_config(repo_root: str | Path | None = None, *, trusted_ref: str | None = None) -> dict:
    """Load model configuration, optionally inheriting the first runner fallback."""
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    repo = _repo_models(root, trusted_ref)
    org = _org_models(root, trusted_ref)
    try:
        if org is not None:
            return _merged_org_models(org, repo)
        if repo is not None:
            return _load_repo_models(repo)[0]
    finally:
        if org is not None:
            org.unlink(missing_ok=True)
        if trusted_ref is not None and repo is not None:
            repo.unlink(missing_ok=True)
    path = _fallback_models()
    if not path.is_file():
        return {}
    with path.open("rb") as f:
        return _validate_models(tomllib.load(f))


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


def resolve_cooldown_dir() -> Path | None:
    """Resolve shared per-runner cooldown stamp directory (never inside a repo checkout)."""
    repo_root = find_repo_root()

    def _safe_dir(candidate: Path) -> Path | None:
        if not candidate.is_absolute():
            return None
        try:
            resolved = candidate.resolve()
        except OSError:
            return None
        if repo_root is not None:
            try:
                if resolved.is_relative_to(repo_root.resolve()):
                    return None
            except OSError:
                pass
        return candidate

    env_dir = (os.environ.get("SHIPYARD_COOLDOWN_DIR") or "").strip()
    if env_dir:
        if env_dir.lower() in ("off", "none", "0", "false"):
            return None
        return _safe_dir(Path(env_dir).expanduser())
    lane_dir = (os.environ.get("LANE_DIR") or "").strip()
    if lane_dir:
        cache_dir = Path(lane_dir).parent.parent / "cache"
        if cache_dir.is_dir():
            return _safe_dir(cache_dir / "cooldowns")
    xdg_raw = (os.environ.get("XDG_CACHE_HOME") or "").strip()
    xdg_cache = Path(xdg_raw).expanduser() if xdg_raw else (Path.home() / ".cache")
    return _safe_dir(xdg_cache / "shipyard/cooldowns")


def _reconcile_repo(repo_root, cfg):
    data = load_repo_config(repo_root) if cfg is None else cfg
    repo = data.get("repo", {})
    if not isinstance(repo, dict):
        raise ValueError("repo must be a table")
    return repo


def required_checks(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> list[str]:
    checks = _reconcile_repo(repo_root, cfg).get("required_checks", ["pr-review"])
    if not isinstance(checks, list) or not checks or any(not isinstance(x, str) or not x.strip() for x in checks):
        raise ValueError("required_checks must be a non-empty list of non-empty strings")
    return list(checks)


def reconcile_limits(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> dict:
    repo = _reconcile_repo(repo_root, cfg)
    limits = {key: repo.get(key, 3) for key in ("max_rounds", "max_merge_rounds")}
    if any(type(value) is not int or value <= 0 for value in limits.values()):
        raise ValueError("reconcile limits must be positive integers")
    return limits


DEFAULT_CIRCUIT_BREAKER_LIMITS = {
    "max_pick_cycles": 4,
    "max_bounces": 3,
    "max_agent_runs": 12,
    "max_stage_runs": 8,
}

DEFAULT_AGENT_DIFF_LIMITS = {
    "max_changed_files": 100,
    "max_diff_lines": 5000,
}


def circuit_breaker_limits(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> dict[str, int]:
    """Return per-issue automation loop caps from [repo] with built-in defaults."""
    repo = _reconcile_repo(repo_root, cfg)
    limits = {key: repo.get(key, default) for key, default in DEFAULT_CIRCUIT_BREAKER_LIMITS.items()}
    if any(type(value) is not int or value <= 0 for value in limits.values()):
        raise ValueError("circuit breaker limits must be positive integers")
    return limits


def _read_trusted_repo_config(root: Path | None, trusted_ref: str) -> dict[str, Any]:
    if root is None:
        return {}
    for rel in (".github/shipyard/config.toml", ".github/shipyard.toml", ".shipyard/config.toml"):
        result = subprocess.run(
            ["git", "show", "--no-ext-diff", "--no-textconv", "--end-of-options", f"{trusted_ref}:{rel}"],
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if result.returncode == 0:
            return tomllib.loads(result.stdout.decode("utf-8"))
    return {}


def agent_diff_limits(
    repo_root: str | Path | None = None,
    *,
    cfg: dict | None = None,
    trusted_ref: str | None = None,
    allow_network: bool = True,
) -> dict[str, int]:
    """Return PR diff size caps from [agent] (0 disables a cap)."""
    if cfg is not None:
        data = cfg
    elif trusted_ref is not None:
        root = Path(repo_root) if repo_root is not None else find_repo_root()
        repo_cfg = _read_trusted_repo_config(root, trusted_ref)
        if allow_network or os.environ.get("SHIPYARD_ORG_CONFIG_DIR", "").strip():
            data = layer_org_config(repo_cfg)
        else:
            data = repo_cfg
    else:
        data = load_repo_config(repo_root)
    agent = data.get("agent", {})
    if not isinstance(agent, dict):
        raise ValueError("agent must be a table")
    limits = {key: agent.get(key, default) for key, default in DEFAULT_AGENT_DIFF_LIMITS.items()}
    if any(type(value) is not int or value < 0 for value in limits.values()):
        raise ValueError("agent diff limits must be non-negative integers")
    return limits


def trusted_bots(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> set[str]:
    """Return trusted automation bot logins from defaults + env + repo config."""
    bots = set(DEFAULT_TRUSTED_BOTS)
    env_raw = os.environ.get("SHIPYARD_TRUSTED_BOTS") or ""
    for item in env_raw.split(","):
        s = item.strip()
        if s:
            bots.add(s)
    repo = _reconcile_repo(repo_root, cfg)
    for item in repo.get("trusted_bots") or []:
        if isinstance(item, str) and item.strip():
            bots.add(item.strip())
    return bots


def branch_prefix(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> str:
    """Return the configured namespace for new managed branches."""
    repo = _reconcile_repo(repo_root, cfg)
    return str(repo.get("branch_prefix") or os.environ.get("SHIPYARD_BRANCH_PREFIX") or "shipyard").strip() or "shipyard"


def managed_branch_prefixes(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> tuple[str, ...]:
    """Include the legacy namespace when recognizing existing branches."""
    return tuple(dict.fromkeys((branch_prefix(repo_root, cfg=cfg), "agent")))


def managed_branch_issue(head: str, prefixes: tuple[str, ...]) -> int | None:
    """Parse an issue number from any supported managed branch form."""
    for prefix in prefixes:
        match = re.fullmatch(re.escape(prefix) + r"/issue-([1-9][0-9]*)(?:[-/][A-Za-z0-9._/-]+)?", head)
        if match:
            return int(match.group(1))
    return None


def gate_labels(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> tuple[str, str]:
    """Optional `(gate_label, gate_ruled_label)` pair (e.g. `language` / `language:ruled`)."""
    repo = _reconcile_repo(repo_root, cfg)
    gate = str(repo.get("gate_label") or os.environ.get("SHIPYARD_GATE_LABEL") or "").strip()
    ruled = str(repo.get("gate_ruled_label") or os.environ.get("SHIPYARD_GATE_RULED_LABEL") or "").strip()
    if "status:ignore" in (gate, ruled):
        raise ValueError("status:ignore is operator-only")
    if gate and not ruled:
        ruled = f"{gate}:ruled"
    return gate, ruled


def _pass_path(value: str, field: str) -> None:
    # Treat both separator styles as paths even on POSIX runners.
    path = value.replace("\\", "/")
    if value.startswith("org:"):
        path = value[4:].replace("\\", "/")
        if not path:
            raise ValueError(f"{field} must be a safe org-relative path")
    if "\x00" in value or path.startswith("/") or re.match(r"^[A-Za-z]:", path) or ".." in path.split("/"):
        raise ValueError(f"{field} must be a safe repo-relative path")


def passes_config(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> dict[str, dict]:
    """Return validated, normalized label-triggered pass configurations."""
    passes = (load_repo_config(repo_root) if cfg is None else cfg).get("passes", {})
    if not isinstance(passes, dict):
        raise ValueError("passes must be a table")
    defaults = {"role": "auditor", "prompt": None, "skills": [],
                "child_labels": ["status:ready", "status:auto"], "default_priority": None,
                "max_children": 10, "max_rounds": 2, "verify_commands": [],
                "on_complete_labels": []}
    result = {}
    for label, settings in passes.items():
        if not isinstance(label, str) or not label or label != label.strip():
            raise ValueError("pass label must be a non-empty string without surrounding whitespace")
        if label == "status:ignore":
            raise ValueError("status:ignore is operator-only")
        if not isinstance(settings, dict):
            raise ValueError(f"pass {label!r} must be a table")
        enabled = settings.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError(f"pass {label!r} enabled must be a boolean")
        unknown = settings.keys() - defaults.keys() - {"enabled"}
        if unknown:
            raise ValueError(f"pass {label!r} has unknown keys: {sorted(map(str, unknown))}")
        if not enabled:
            continue
        normalized = {key: list(value) if isinstance(value, list) else value for key, value in defaults.items()}
        normalized.update({key: value for key, value in settings.items() if key != "enabled"})
        for key in ("role", "default_priority"):
            value = normalized[key]
            if (key in settings or value is not None) and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"pass {label!r} {key} must be a non-empty string")
        for key in ("max_children", "max_rounds"):
            if type(normalized[key]) is not int or normalized[key] <= 0:
                raise ValueError(f"pass {label!r} {key} must be a positive integer")
        for key in ("skills", "child_labels", "verify_commands", "on_complete_labels"):
            value = normalized[key]
            if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
                raise ValueError(f"pass {label!r} {key} must be a list of non-empty strings")
            normalized[key] = list(value)
        if any("status:ignore" in normalized[key] for key in ("child_labels", "on_complete_labels")):
            raise ValueError("status:ignore is operator-only")
        for path in normalized["skills"]:
            _pass_path(path, "skills")
        prompt = normalized["prompt"]
        if "prompt" in settings:
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError(f"pass {label!r} prompt must be a non-empty string")
            # Paths can contain spaces; multi-line prose remains inline text.
            if "\x00" in prompt:
                raise ValueError("prompt must not contain NUL bytes")
            pathlike = prompt.startswith(("org:", "/", "\\", "./", "../")) or re.match(r"^[A-Za-z]:[\\/]", prompt)
            if pathlike or ("\n" not in prompt and "\r" not in prompt and ("/" in prompt or "\\" in prompt or prompt.endswith(".md"))):
                _pass_path(prompt, "prompt")
        result[label] = normalized
    return result


def pass_config(label: str, repo_root: str | Path | None = None, *, cfg: dict | None = None) -> dict | None:
    return passes_config(repo_root, cfg=cfg).get(label)


def pass_labels(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> set[str]:
    return set(passes_config(repo_root, cfg=cfg))


def skip_labels(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> set[str]:
    """Labels that mark an issue as never auto-worked (unless ruled via `gate_ruled_label`)."""
    out = set(DEFAULT_SKIP_LABELS)
    out.update(pass_labels(repo_root, cfg=cfg))
    gate, _ = gate_labels(repo_root, cfg=cfg)
    if gate:
        out.add(gate)
    env_raw = os.environ.get("SHIPYARD_SKIP_LABELS") or ""
    for item in env_raw.split(","):
        s = item.strip()
        if s:
            out.add(s)
    repo = _reconcile_repo(repo_root, cfg)
    for item in repo.get("skip_labels") or []:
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


ORG_ASSET_MAX_BYTES = 65536


def _org_asset_files(value: str, *, directory_ok: bool = False) -> dict[str, bytes]:
    """Read an org file or bundle, bounded in total, without following symlinks."""
    if not value.startswith("org:"):
        raise ValueError("org asset must start with org:")
    _pass_path(value, "org asset")
    relative = value[4:]
    if "\\" in relative or relative in (".", ""):
        raise ValueError("unsafe org asset path")
    checkout = os.environ.get("SHIPYARD_ORG_CONFIG_DIR", "").strip()
    files: dict[str, bytes] = {}
    total = 0

    def add(name: str, data: bytes) -> None:
        nonlocal total
        _pass_path(name, "org asset")
        if not name or "\\" in name:
            raise ValueError("unsafe org asset path")
        total += len(data)
        if total > ORG_ASSET_MAX_BYTES:
            raise ValueError("org asset exceeds byte limit")
        files[name] = data

    if checkout:
        root = Path(checkout).resolve()
        path = root / relative
        # Never follow a symlink, even one that happens to point inside the checkout.
        current = root
        for part in Path(relative).parts:
            current = current / part
            if current.is_symlink():
                raise ValueError("org asset path contains symlink")
        if path.is_dir():
            if not directory_ok:
                raise ValueError("organization asset is not a file")
            def walk_error(error: OSError) -> None:
                raise error
            for base, dirs, names in os.walk(path, followlinks=False, onerror=walk_error):
                dirs.sort()
                for name in dirs:
                    if (Path(base) / name).is_symlink():
                        raise ValueError("org asset path contains symlink")
                for name in sorted(names):
                    child = Path(base) / name
                    if child.is_symlink() or not child.is_file():
                        raise ValueError("invalid org asset file")
                    with child.open("rb") as f:
                        add(child.relative_to(path).as_posix(), f.read(ORG_ASSET_MAX_BYTES - total + 1))
        else:
            if not path.is_file():
                raise ValueError("organization asset not found or not a regular file")
            with path.open("rb") as f:
                add(path.name, f.read(ORG_ASSET_MAX_BYTES + 1))
    else:
        repo = os.environ.get("REPO", "")
        if not repo:
            raise ValueError("org asset requires a repository")
        owner = _org_owner(repo)
        try:
            from . import gh_tokens
        except ImportError:
            import gh_tokens

        def api(endpoint: str) -> dict:
            try:
                return json.loads(gh_tokens.run_gh(["api", endpoint], retry_not_found=True))
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                raise RuntimeError("Unable to fetch organization asset") from None

        # Inspect the trusted tree rather than Contents API's symlink-dereferenced
        # response. Blob reads use immutable SHAs from that single tree snapshot.
        tree = api(f"repos/{owner}/.github/git/trees/main?recursive=1")
        if not isinstance(tree, dict) or tree.get("truncated") or not isinstance(tree.get("tree"), list):
            raise ValueError("invalid or truncated organization tree")
        entries = tree["tree"]
        entry = next((e for e in entries if isinstance(e, dict) and e.get("path") == relative), None)
        if entry is None:
            raise ValueError("organization asset not found")
        if entry.get("type") == "tree" and entry.get("mode") == "040000" and directory_ok:
            selected = [e for e in entries if isinstance(e, dict) and isinstance(e.get("path"), str)
                        and e["path"].startswith(relative + "/")]
            prefix = relative + "/"
        else:
            selected = [entry]
            prefix = relative.rpartition("/")[0]
            prefix = prefix + "/" if prefix else ""
        for item in sorted(selected, key=lambda e: e["path"]):
            name = item["path"][len(prefix):]
            _pass_path(name, "org asset")
            if item.get("type") == "tree" and item.get("mode") == "040000":
                continue
            if item.get("type") != "blob" or item.get("mode") not in ("100644", "100755"):
                raise ValueError("invalid org asset file")
            size = item.get("size")
            if type(size) is not int or size < 0 or total + size > ORG_ASSET_MAX_BYTES:
                raise ValueError("org asset exceeds byte limit")
            sha = item.get("sha")
            if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
                raise ValueError("invalid org asset blob")
            blob = api(f"repos/{owner}/.github/git/blobs/{sha}")
            try:
                if blob.get("encoding") != "base64":
                    raise ValueError
                encoded = "".join(blob["content"].split())
                if len(encoded) > 4 * ((size + 2) // 3):
                    raise ValueError
                data = base64.b64decode(encoded, validate=True)
            except (AttributeError, KeyError, TypeError, ValueError):
                raise ValueError("invalid org asset blob") from None
            if len(data) != size:
                raise ValueError("invalid org asset blob size")
            add(name, data)
    if not files:
        raise ValueError("organization asset is empty")
    return files


def read_org_asset(value: str) -> str:
    """Read an explicitly org-scoped UTF-8 file from the trusted source."""
    return next(iter(_org_asset_files(value).values())).decode("utf-8")


def resolve_pass(label: str, repo_root: str | Path | None = None, *, cfg: dict | None = None) -> dict | None:
    """Resolve org pass assets; bundle files are base64-encoded, keyed by relative path."""
    settings = pass_config(label, repo_root, cfg=cfg)
    if settings is None:
        return None
    prompt = settings["prompt"]
    if prompt and prompt.startswith("org:"):
        settings["prompt"] = read_org_asset(prompt)
    settings["skills"] = [
        {"source": skill, "files": {name: base64.b64encode(data).decode("ascii")
                                     for name, data in _org_asset_files(skill, directory_ok=True).items()}}
        if skill.startswith("org:") else {"source": skill}
        for skill in settings["skills"]
    ]
    return settings


def prompt_addendum(stage: str, repo_root: str | Path | None = None) -> str:
    """Return optional repo-specific prompt addendum markdown for `stage` (`triage`, `plan`, `agent`, `review`, `audit`)."""
    root = Path(repo_root) if repo_root is not None else find_repo_root()
    prompts = load_repo_config(root).get("prompts") or {}
    val = prompts.get(stage)
    if isinstance(val, str) and val.strip():
        if val.strip().startswith("org:"):
            return read_org_asset(val.strip()).strip()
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


def low_priority_labels(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> set[str]:
    """Optional repo-specific low-priority labels (deprioritized during slot selection)."""
    repo = _reconcile_repo(repo_root, cfg)
    return {str(x).strip() for x in (repo.get("low_priority_labels") or []) if str(x).strip()}


def max_concurrent_prs(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> int:
    """Maximum number of concurrently active managed PRs (default 4)."""
    value = _reconcile_repo(repo_root, cfg).get("max_concurrent_prs", 4)
    if type(value) is not int or value <= 0:
        raise ValueError("max_concurrent_prs must be a positive integer")
    return value


def default_pick_tier(repo_root: str | Path | None = None, *, cfg: dict | None = None,
                      models_cfg: dict | None = None) -> str:
    """Agent tier applied to newly claimed issues (default t2)."""
    value = _reconcile_repo(repo_root, cfg).get("default_tier", "t2")
    try:
        from .models import configured_tiers
    except ImportError:
        from models import configured_tiers
    valid = list(DEFAULT_TIERS)
    for tier in configured_tiers(load_models_config(repo_root) if models_cfg is None else models_cfg):
        if tier not in valid:
            valid.append(tier)
    if value not in valid:
        raise ValueError("default_tier must be one of " + ", ".join(valid))
    return value


def implement_enabled(repo_root: str | Path | None = None, *, cfg: dict | None = None) -> bool:
    """Whether new implementation picks may be claimed (default True; set False to drain)."""
    value = _reconcile_repo(repo_root, cfg).get("implement", True)
    if not isinstance(value, bool):
        raise ValueError("implement must be a boolean")
    return value
