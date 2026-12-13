"""Model routing, unified preset/override resolution, and secret-safe provider environments."""
from __future__ import annotations

import fnmatch
import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import Any, Mapping

REASONING_LEVELS = frozenset({"minimal", "low", "medium", "high", "xhigh", "max", "none"})
_TIER_RE = re.compile(r"^t\d+$")
_RESERVED_TOP_KEYS = frozenset({
    "inherit_runner",
    "extends",
    "flows",
    "providers",
    "gateways",
    "models",
    "roles",
    "tiers",
    "slots",
    "budgets",
    "limits",
    "aliases",
    "enabled_roles",
})


@dataclass
class ProviderConfig:
    name: str
    driver: str = "pi"
    enabled: bool = True
    api: str | None = None
    base_url: str | None = None
    base_url_env: str | None = None
    api_key_env: str | None = None
    api_key_file: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    env_from: dict[str, str] = field(default_factory=dict)
    command: list[str] = field(default_factory=list)
    usage_limit: list[str] = field(default_factory=list)
    extra_args: list[str] = field(default_factory=list)
    compat: dict[str, Any] = field(default_factory=dict)
    context_window: int | None = None
    max_tokens: int | None = None
    reasoning: bool = False
    thinking_level_map: dict[str, str | None] = field(default_factory=dict)
    hold_min: float | None = None
    shared_quota: bool = False

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("provider name must be a nonempty string")
        if self.driver not in ("pi", "claude", "codex", "grok", "command"):
            raise ValueError(f"invalid driver for provider {self.name}")
        if not isinstance(self.enabled, bool):
            raise ValueError(f"provider {self.name}: enabled must be a boolean")
        if not isinstance(self.reasoning, bool):
            raise ValueError(f"provider {self.name}: reasoning must be a boolean")
        if not isinstance(self.shared_quota, bool):
            raise ValueError(f"provider {self.name}: shared_quota must be a boolean")
        if self.hold_min is not None and (
            isinstance(self.hold_min, bool)
            or not isinstance(self.hold_min, (int, float))
            or not math.isfinite(self.hold_min)
            or self.hold_min < 0
        ):
            raise ValueError(f"provider {self.name}: hold_min must be a non-negative finite number")
        for key in ("api", "base_url", "base_url_env", "api_key_env", "api_key_file"):
            value = getattr(self, key)
            if value is not None and (not isinstance(value, str) or not value):
                raise ValueError(f"provider {self.name}: {key} must be a nonempty string")
        for key in ("context_window", "max_tokens"):
            value = getattr(self, key)
            if value is not None and (type(value) is not int or value <= 0):
                raise ValueError(f"provider {self.name}: {key} must be a positive integer")
        if not isinstance(self.compat, dict):
            raise ValueError(f"provider {self.name}: compat must be a table")
        if not isinstance(self.thinking_level_map, dict) or any(
            not isinstance(k, str) or not k or (v is not None and not isinstance(v, str))
            for k, v in self.thinking_level_map.items()
        ):
            raise ValueError(f"provider {self.name}: thinking_level_map must map strings to strings or null")
        for key in ("env", "env_from"):
            value = getattr(self, key)
            if not isinstance(value, dict) or any(
                not isinstance(k, str) or not k or not isinstance(v, str)
                for k, v in value.items()
            ):
                raise ValueError(f"provider {self.name}: {key} must be a string mapping")
        for key in ("base_url_env", "api_key_env"):
            value = getattr(self, key)
            if value and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
                raise ValueError(f"provider {self.name}: invalid {key}")
        for key in ("env", "env_from"):
            for target, value in getattr(self, key).items():
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", target) or (
                    key == "env_from" and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value)
                ):
                    raise ValueError(f"provider {self.name}: invalid {key} environment name")
        for key in ("command", "usage_limit", "extra_args"):
            value = getattr(self, key)
            if not isinstance(value, list) or any(not isinstance(v, str) for v in value):
                raise ValueError(f"provider {self.name}: {key} must be a list of strings")
        if self.driver == "command" and (not self.command or not self.command[0]):
            raise ValueError(f"provider {self.name}: command driver requires command")


@dataclass
class ModelCandidate:
    provider: str
    route: str
    model: str
    reasoning: str
    budget_s: int
    driver: str
    provider_cfg: ProviderConfig


def _merged_raw_gateways(cfg: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Combine `[providers.*]` and `[gateways.*]` tables, enforcing monotonic disable (`enabled = false` or `slots = 0`)."""
    out: dict[str, dict[str, Any]] = {}
    for section in ("providers", "gateways"):
        raw = cfg.get(section)
        if raw is None:
            continue
        if not isinstance(raw, dict):
            raise ValueError(f"{section} must be a table")
        for name, value in raw.items():
            if not isinstance(value, dict):
                raise ValueError(f"provider {name} must be a table")
            if "slots" in value and (type(value["slots"]) is not int or value["slots"] < 0):
                raise ValueError(f"provider {name}: slots must be a non-negative integer")
            if "hold_min" in value and (
                isinstance(value["hold_min"], bool)
                or not isinstance(value["hold_min"], (int, float))
                or not math.isfinite(value["hold_min"])
                or value["hold_min"] < 0
            ):
                raise ValueError(f"provider {name}: hold_min must be a non-negative finite number")
            prev = out.get(name, {})
            merged = {**prev, **value}
            p_slots, v_slots = prev.get("slots"), value.get("slots")
            if type(p_slots) is int and p_slots >= 0:
                merged["slots"] = min(p_slots, v_slots) if (type(v_slots) is int and v_slots >= 0) else p_slots
            if prev.get("enabled") is False or value.get("enabled") is False or merged.get("slots") == 0:
                merged["enabled"] = False
            out[name] = merged
    return out


def _providers(cfg: Mapping[str, Any]) -> dict[str, ProviderConfig]:
    raw = _merged_raw_gateways(cfg)
    fields = set(ProviderConfig.__dataclass_fields__) - {"name"}
    result = {}
    for name, value in raw.items():
        result[name] = ProviderConfig(name=name, **{k: v for k, v in value.items() if k in fields})
    return result


def is_unified_models_config(cfg: Mapping[str, Any]) -> bool:
    """Return True when `cfg` uses the unified `[gateways]` / `[models]` / `extends` schema."""
    if not isinstance(cfg, Mapping):
        return False
    if isinstance(cfg.get("models"), dict):
        return True
    if any(k in cfg for k in ("extends", "gateways", "slots", "tiers", "budgets", "limits", "aliases")):
        return True
    if isinstance(cfg.get("roles"), dict):
        return True
    for k, v in cfg.items():
        if k not in _RESERVED_TOP_KEYS and isinstance(v, list) and v and all(isinstance(x, str) for x in v):
            return True
    return False


def _as_spec_list(value: Any, context: str, *, allow_empty: bool = False) -> list[str]:
    if isinstance(value, str):
        s = value.strip()
        if not s:
            raise ValueError(f"{context} must not be empty")
        return [s]
    if isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value):
        if not value and not allow_empty:
            raise ValueError(f"{context} must not be empty")
        return [x.strip() for x in value]
    raise ValueError(f"{context} must be a non-empty string or list of strings")


def parse_model_spec(
    spec: str,
    models_table: Mapping[str, Any] | None = None,
) -> tuple[str, str | None]:
    """Split `<name>[:<reasoning>]` into `(name, reasoning_or_None)`.

    Only strips a trailing `:<level>` when `<level>` is in `REASONING_LEVELS` and
    the full string is not itself a verbatim key in `models_table`, so suffixes
    like `:free` or `:balanced` stay intact. `:none` returns `""` (explicitly clear).
    """
    raw = str(spec or "").strip()
    if not raw:
        raise ValueError("model spec must be a non-empty string")
    if models_table and raw in models_table and raw != "overrides":
        return raw, None
    base, sep, tail = raw.rpartition(":")
    if sep and base and tail.lower() in REASONING_LEVELS:
        level = tail.lower()
        return base, ("" if level == "none" else level)
    return raw, None


def _extract_slot_overrides(cfg: Mapping[str, Any]) -> dict[str, list[str]]:
    """Collect active top-level / `[slots]` / dict `[tiers]` / dict `[roles]` slot overrides."""
    slots: dict[str, list[str]] = {}
    for section in ("slots", "tiers"):
        if section in cfg:
            val = cfg[section]
            if not isinstance(val, dict):
                raise ValueError(f"{section} must be a table")
            for k, v in val.items():
                if not isinstance(k, str) or not k.strip():
                    raise ValueError(f"{section} keys must be non-empty strings")
                slots[k.strip()] = _as_spec_list(v, f"{section}.{k}", allow_empty=(section == "slots"))
    if "roles" in cfg and isinstance(cfg["roles"], dict):
        for k, v in cfg["roles"].items():
            if not isinstance(k, str) or not k.strip():
                raise ValueError("roles keys must be non-empty strings")
            slots[k.strip()] = _as_spec_list(v, f"roles.{k}")
    for k, v in cfg.items():
        if k in _RESERVED_TOP_KEYS:
            continue
        if isinstance(v, list) and all(isinstance(x, str) for x in v):
            slots[k] = _as_spec_list(v, k)
    return slots


def _models_table(cfg: Mapping[str, Any]) -> dict[str, Any]:
    raw = cfg.get("models")
    if raw is None or not isinstance(raw, dict):
        return {}
    return raw


def _overrides_table(cfg: Mapping[str, Any]) -> dict[str, list[str]]:
    models = _models_table(cfg)
    raw = models.get("overrides")
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("models.overrides must be a table")
    out: dict[str, list[str]] = {}
    for pat, val in raw.items():
        if not isinstance(pat, str) or not pat.strip():
            raise ValueError("models.overrides patterns must be non-empty strings")
        if isinstance(val, dict):
            if "to" not in val:
                raise ValueError(f"models.overrides.{pat} table must define 'to'")
            out[pat.strip()] = _as_spec_list(val["to"], f"models.overrides.{pat}.to")
        else:
            out[pat.strip()] = _as_spec_list(val, f"models.overrides.{pat}")
    return out


def _resolve_preset_slots(
    models_table: Mapping[str, Any],
    preset_name: str,
    _seen: frozenset[str] = frozenset(),
) -> dict[str, list[str]]:
    """Flatten a `[models.<preset_name>]` table and its `extends` ancestry."""
    if preset_name in _seen:
        raise ValueError(f"cyclic preset extends involving {preset_name!r}")
    entry = models_table.get(preset_name)
    if entry is None:
        raise ValueError(f"unknown model preset {preset_name!r}")
    if not isinstance(entry, dict) or preset_name == "overrides":
        raise ValueError(f"model preset {preset_name!r} must be a table")
    result: dict[str, list[str]] = {}
    parent = entry.get("extends")
    if parent is not None:
        if not isinstance(parent, str) or not parent.strip():
            raise ValueError(f"preset {preset_name!r}: extends must be a non-empty string")
        result.update(_resolve_preset_slots(models_table, parent.strip(), _seen | {preset_name}))
    for k, v in entry.items():
        if k == "extends":
            continue
        result[k] = _as_spec_list(v, f"models.{preset_name}.{k}")
    return result


def _active_slots(cfg: Mapping[str, Any]) -> dict[str, list[str]]:
    """Return the effective `{slot_name: [specs...]}` map for a unified config."""
    models_table = _models_table(cfg)
    result: dict[str, list[str]] = {}
    extends = cfg.get("extends")
    if extends is not None:
        if not isinstance(extends, str) or not extends.strip():
            raise ValueError("extends must be a non-empty string")
        result.update(_resolve_preset_slots(models_table, extends.strip()))
    elif isinstance(models_table.get("shipyard/default"), dict):
        result.update(_resolve_preset_slots(models_table, "shipyard/default"))
    result.update(_extract_slot_overrides(cfg))
    return result


def _match_override(
    overrides: Mapping[str, list[str]],
    candidates: tuple[str, ...],
    applied: frozenset[str],
    *,
    slot_mode: bool = False,
) -> tuple[str, list[str]] | None:
    """Match the first unapplied override rule (exact match first, then glob)."""
    for key in candidates:
        if key in overrides and key not in applied:
            is_slot_pat = key.startswith(("role:", "tier:"))
            if is_slot_pat == slot_mode:
                return key, overrides[key]
    for pat, target in overrides.items():
        if pat in applied:
            continue
        is_slot_pat = pat.startswith(("role:", "tier:"))
        if is_slot_pat != slot_mode:
            continue
        if any(c in pat for c in "*?["):
            for key in candidates:
                if fnmatch.fnmatchcase(key, pat):
                    return pat, target
    return None


def _slot_budget_s(cfg: Mapping[str, Any], slot: str, fallback_slots: list[str], default_min: int) -> int:
    budgets = cfg.get("budgets")
    if budgets is not None:
        if not isinstance(budgets, dict):
            raise ValueError("budgets must be a table")
        for key in (slot, *fallback_slots, "default"):
            val = budgets.get(key)
            if val is not None:
                if type(val) is not int or val <= 0:
                    raise ValueError(f"budgets.{key} must be a positive integer")
                return val * 60
    return default_min * 60


def candidate_max_slots(
    cfg: Mapping[str, Any],
    tier: str,
    gateway: str,
    model_id: str,
) -> int | None:
    """Return effective max_slots for `(tier, gateway, model_id)` from `[limits]` or gateway `slots`."""
    limits = cfg.get("limits")
    cap: int | None = None
    if isinstance(limits, dict):
        for key in (f"{tier}:{gateway}/{model_id}", f"{gateway}/{model_id}"):
            val = limits.get(key)
            if isinstance(val, int) and not isinstance(val, bool) and val > 0:
                cap = val if cap is None else min(cap, val)
    raw_gw = _merged_raw_gateways(cfg).get(gateway) or {}
    gw_slots = raw_gw.get("slots")
    if isinstance(gw_slots, int) and not isinstance(gw_slots, bool) and gw_slots >= 0:
        cap = gw_slots if cap is None else min(cap, gw_slots)
    return cap


def legacy_to_unified(
    cfg: Mapping[str, Any],
    *,
    as_repo_overlay: bool = False,
    base_gateways: Mapping[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Convert a legacy `[[models]]` / `[[roles]]` config dict into the unified schema."""
    out: dict[str, Any] = {}
    if "inherit_runner" in cfg:
        out["inherit_runner"] = cfg["inherit_runner"]
    if "flows" in cfg:
        out["flows"] = dict(cfg["flows"])
    raw_gws = _merged_raw_gateways(cfg)
    known_base = dict(base_gateways or {})
    if raw_gws:
        out["gateways"] = {k: dict(v) for k, v in raw_gws.items()}

    def _register_route_gateway(prov: str, route: str) -> None:
        gws = out.setdefault("gateways", {})
        if not as_repo_overlay:
            # Preserve implicit legacy providers so they aren't rejected as unknown gateways.
            if prov and prov not in gws and prov not in known_base:
                gws[prov] = {}
        if route and route != prov and route not in gws:
            # Combine hub base provider settings with any repo provider settings while
            # enforcing hub enabled=false, slots cap, hold_min floor, and credential lock.
            base_src = known_base.get(prov) or {}
            repo_src = gws.get(prov) or {}
            combined = {**base_src, **repo_src}
            if base_src.get("enabled") is False:
                combined["enabled"] = False
            if base_src.get("shared_quota") is True:
                combined["shared_quota"] = True
            b_slots, r_slots = base_src.get("slots"), repo_src.get("slots")
            if type(b_slots) is int and b_slots >= 0:
                combined["slots"] = min(b_slots, r_slots) if (type(r_slots) is int and r_slots >= 0) else b_slots
            if combined.get("slots") == 0:
                combined["enabled"] = False
            b_hold, r_hold = base_src.get("hold_min"), repo_src.get("hold_min")
            if isinstance(b_hold, (int, float)) and not isinstance(b_hold, bool):
                if isinstance(r_hold, (int, float)) and not isinstance(r_hold, bool):
                    combined["hold_min"] = max(b_hold, r_hold)
                else:
                    combined["hold_min"] = b_hold
            if base_src.get("api_key_file") or base_src.get("api_key_env"):
                for locked in ("base_url", "base_url_env", "api_key_file", "api_key_env", "driver", "command"):
                    if locked in base_src:
                        combined[locked] = base_src[locked]
                    else:
                        combined.pop(locked, None)
            if as_repo_overlay:
                # Downstream overlay cannot propagate hub api_key_file as a downstream key;
                # keep route disabled/bounded if hub disabled it, or inherit via non-file fields.
                combined.pop("api_key_file", None)
            gws[route] = combined

    slots: dict[str, list[str]] = {}
    budgets: dict[str, int] = {}
    limits: dict[str, int] = {}
    aliases: dict[str, str] = {}

    legacy_models = cfg.get("models")
    if isinstance(legacy_models, list):
        by_tier: dict[str, list[dict[str, Any]]] = {}
        all_tiers: set[str] = set()
        for row in legacy_models:
            if not isinstance(row, dict) or not row.get("tier") or not row.get("model"):
                continue
            tier_key = str(row["tier"])
            all_tiers.add(tier_key)
            if not row.get("enabled", True):
                continue
            by_tier.setdefault(tier_key, []).append(row)
        for tier in sorted(all_tiers):
            rows = by_tier.get(tier, [])
            rows.sort(key=lambda r: r.get("order", 99))
            specs: list[str] = []
            for r in rows:
                prov = str(r.get("provider") or r.get("route") or "").strip()
                route = str(r.get("route") or prov).strip()
                mod = str(r["model"]).strip()
                if not route or not mod:
                    continue
                _register_route_gateway(prov, route)
                reasoning = str(r.get("reasoning") or "").strip()
                spec = f"{route}/{mod}" + (f":{reasoning}" if reasoning else "")
                specs.append(spec)
                if r.get("budget_min") and tier not in budgets:
                    budgets[tier] = int(r["budget_min"])
                if type(r.get("max_slots")) is int and r["max_slots"] > 0:
                    limits[f"{tier}:{route}/{mod}"] = r["max_slots"]
                alias = str(r.get("alias") or "").strip()
                if alias and alias not in aliases:
                    aliases[alias] = f"{route}/{mod}"
            # Preserve empty list when all repo rows for a tier were disabled so hub's tier isn't resurrected.
            slots[tier] = specs

    legacy_roles = cfg.get("roles")
    if isinstance(legacy_roles, list):
        by_role: dict[str, list[dict[str, Any]]] = {}
        all_roles: set[str] = set()
        for row in legacy_roles:
            if not isinstance(row, dict) or not row.get("name"):
                continue
            rname = str(row["name"])
            all_roles.add(rname)
            if not row.get("enabled", True):
                continue
            by_role.setdefault(rname, []).append(row)
        for rname in sorted(all_roles):
            rows = by_role.get(rname, [])
            rows.sort(key=lambda r: r.get("order", 99))
            specs = []
            for r in rows:
                if r.get("tier") and not r.get("model"):
                    specs.append(str(r["tier"]))
                elif r.get("model"):
                    prov = str(r.get("provider") or r.get("route") or "").strip()
                    route = str(r.get("route") or prov).strip()
                    mod = str(r["model"]).strip()
                    if route and mod:
                        _register_route_gateway(prov, route)
                        reasoning = str(r.get("reasoning") or "").strip()
                        specs.append(f"{route}/{mod}" + (f":{reasoning}" if reasoning else ""))
                if r.get("budget_min") and rname not in budgets:
                    budgets[rname] = int(r["budget_min"])
            slots[rname] = specs

    if as_repo_overlay:
        if slots:
            out["slots"] = slots
    else:
        default_slots = {k: v for k, v in slots.items() if v}
        # Track legacy role names that had enabled=true even without model/tier (e.g. unit-test stubs).
        enabled_role_names = sorted({
            str(r["name"])
            for r in (legacy_roles if isinstance(legacy_roles, list) else [])
            if isinstance(r, dict) and r.get("name") and r.get("enabled", True)
        })
        if default_slots or enabled_role_names:
            out["models"] = {
                "shipyard/default": default_slots,
                "shipyard/default:balanced": {"extends": "shipyard/default"},
                "shipyard/default:light": {"extends": "shipyard/default"},
                "shipyard/default:heavy": {"extends": "shipyard/default"},
            }
        if enabled_role_names:
            out["enabled_roles"] = enabled_role_names
    if budgets:
        out["budgets"] = budgets
    if limits:
        out["limits"] = limits
    if aliases:
        out["aliases"] = aliases
    return out


def validate_models_config(cfg: Mapping[str, Any]) -> dict[str, Any]:
    """Validate gateways/providers, flows, and unified/legacy model definitions."""
    _providers(cfg)
    llm_enabled(cfg)
    if is_unified_models_config(cfg):
        models_table = _models_table(cfg)
        for key, val in models_table.items():
            if key == "overrides":
                _overrides_table(cfg)
            elif "/" not in key:
                raise ValueError(f"models key {key!r} must be namespaced (e.g. 'shipyard/default' or 'vendor/model')")
            elif isinstance(val, dict):
                _resolve_preset_slots(models_table, key)
            else:
                _as_spec_list(val, f"models.{key}")
        extends = cfg.get("extends")
        if extends is not None and (not isinstance(extends, str) or not extends.strip()):
            raise ValueError("extends must be a non-empty string")
        # Validate preset resolution when presets are present (e.g. merged with runner/hub config);
        # allow a standalone repo file with `extends = "shipyard/..."` to load for flow checks on
        # hosts without a runner models.toml (resolve_candidates still requires the preset to exist).
        if models_table or extends is None:
            _active_slots(cfg)
        else:
            _extract_slot_overrides(cfg)
        budgets = cfg.get("budgets")
        if budgets is not None:
            if not isinstance(budgets, dict):
                raise ValueError("budgets must be a table")
            for bk, bv in budgets.items():
                if type(bv) is not int or bv <= 0:
                    raise ValueError(f"budgets.{bk} must be a positive integer")
        limits = cfg.get("limits")
        if limits is not None:
            if not isinstance(limits, dict):
                raise ValueError("limits must be a table")
            for lk, lv in limits.items():
                if type(lv) is not int or lv <= 0:
                    raise ValueError(f"limits.{lk} must be a positive integer")
        aliases = cfg.get("aliases")
        if aliases is not None:
            if not isinstance(aliases, dict) or any(
                not isinstance(k, str) or not k or not isinstance(v, str) or not v
                for k, v in aliases.items()
            ):
                raise ValueError("aliases must map non-empty strings to non-empty strings")
    return dict(cfg)


_ROLE_LABEL_ALIASES: dict[str, tuple[str, ...]] = {
    # Short role name -> label-aligned key(s)
    "triage": ("status:triage",),
    "plan": ("status:plan",),
    "reject": ("status:reject", "needs:cto", "cto"),
    "cto": ("needs:cto",),
    "ceo": ("needs:ceo",),
    "judge": ("needs:judge",),
    "mentat": ("needs:mentat",),
    "compact": ("needs:compact",),
    "corpus": ("needs:corpus",),
    "cso": ("needs:cso",),
    "auditor": ("needs:auditor",),
    "close-check": ("needs:close-check",),
    "stuck": ("status:stuck",),
    "implement-r1": ("round:1",),
    "implement-r1-heavy": ("round:1:heavy", "round:1"),
    "implement-r1-t0": ("round:1:t0", "round:1:heavy", "round:1"),
    "implement-r2": ("round:2",),
    "implement-r3": ("round:3",),
    # Reverse (label-aligned key -> legacy short name) for repos still using short names
    "status:triage": ("triage",),
    "status:plan": ("plan",),
    "status:reject": ("reject", "needs:cto", "cto"),
    "needs:cto": ("cto",),
    "needs:ceo": ("ceo",),
    "needs:judge": ("judge",),
    "needs:mentat": ("mentat",),
    "needs:compact": ("compact",),
    "needs:corpus": ("corpus",),
    "needs:cso": ("cso",),
    "needs:auditor": ("auditor",),
    "needs:close-check": ("close-check",),
    "status:stuck": ("stuck",),
    "round:1": ("implement-r1",),
    "round:1:heavy": ("implement-r1-heavy", "round:1", "implement-r1"),
    "round:1:t0": ("implement-r1-t0", "round:1:heavy", "implement-r1-heavy", "round:1", "implement-r1"),
    "round:2": ("implement-r2",),
    "round:3": ("implement-r3",),
}


def _role_lookup_names(name: str) -> tuple[str, ...]:
    """Return `(name, *label_or_short_aliases)` in deterministic lookup order."""
    seen: list[str] = [name]
    for al in _ROLE_LABEL_ALIASES.get(name, ()):
        if al not in seen:
            seen.append(al)
    return tuple(seen)


def _expand_unified(
    cfg: Mapping[str, Any],
    *,
    role: str | None = None,
    tier: str | None = None,
    include_disabled: bool = False,
) -> tuple[list[ModelCandidate], list[str]]:
    providers = _providers(cfg)
    models_table = _models_table(cfg)
    overrides = _overrides_table(cfg)
    active_slots = _active_slots(cfg)
    slot_name = role or tier
    assert slot_name is not None
    kind = "role" if role else "tier"
    trace: list[str] = []

    lookup_names = _role_lookup_names(slot_name) if role else (slot_name,)
    override_keys = tuple(f"{kind}:{n}" for n in lookup_names)
    matched_slot = _match_override(overrides, override_keys, frozenset(), slot_mode=True)
    effective_slot = slot_name
    if matched_slot is not None:
        pat, initial_specs = matched_slot
        if pat in override_keys:
            effective_slot = pat.split(":", 1)[1]
        trace.append(f"override {override_keys[0]} matched {pat!r} -> {initial_specs}")
        init_applied = frozenset({pat})
        # Start with empty slot stack so `"role:pr-review" = ["openrouter/free", "pr-review"]`
        # can prepend to the underlying slot cleanly without triggering a false cycle.
        init_stack: frozenset[tuple[str, str]] = frozenset()
    else:
        resolved_key = next((n for n in lookup_names if n in active_slots), None)
        if resolved_key is None:
            if role:
                raise ValueError(f"no enabled role {role!r}")
            raise ValueError(f"no enabled model for tier {tier!r}")
        effective_slot = resolved_key
        initial_specs = active_slots[effective_slot]
        trace.append(f"slot {kind}:{effective_slot} -> {initial_specs}")
        init_applied = frozenset()
        init_stack = frozenset({("slot", effective_slot)})

    referenced_slots: list[str] = []
    emitted: list[ModelCandidate] = []
    seen_candidates: set[tuple[str, str, str]] = set()

    def expand(
        specs: list[str],
        *,
        current_slot: str,
        inherited_reasoning: str | None,
        stack: frozenset[tuple[str, str]],
        applied: frozenset[str],
        from_override: bool = False,
    ) -> None:
        for raw_spec in specs:
            name, spec_reasoning = parse_model_spec(raw_spec, models_table)
            # Also parse without consulting models_table so downstream cannot define a verbatim
            # "<alias>:<reasoning>" key to dodge a hub override on "<alias>".
            stripped_name, stripped_reasoning = parse_model_spec(raw_spec, None)
            if from_override:
                # An explicit override target's reasoning wins over the overridden caller's reasoning.
                eff_reasoning = spec_reasoning if spec_reasoning is not None else inherited_reasoning
            else:
                # Caller reasoning suffix (e.g. `t1:low`) wins over inner default (`:medium`).
                eff_reasoning = inherited_reasoning if inherited_reasoning is not None else spec_reasoning

            override_probes: list[str] = []
            for probe in (
                f"{name}:{eff_reasoning}" if eff_reasoning else name,
                name,
                stripped_name,
            ):
                if probe and probe not in override_probes:
                    override_probes.append(probe)

            matched = _match_override(overrides, tuple(override_probes), applied, slot_mode=False)
            if matched is not None:
                pat, repl = matched
                trace.append(f"override {raw_spec!r} matched {pat!r} -> {repl}")
                next_inherited = eff_reasoning if eff_reasoning is not None else stripped_reasoning
                expand(
                    repl,
                    current_slot=current_slot,
                    inherited_reasoning=next_inherited,
                    stack=stack,
                    applied=applied | {pat},
                    from_override=True,
                )
                continue

            # 1. Preset reference (table in [models]) -> look up current_slot (or its label/short alias) in that preset
            entry = models_table.get(name) if name != "overrides" else None
            if isinstance(entry, dict):
                preset_slots = _resolve_preset_slots(models_table, name)
                preset_slot = next((n for n in _role_lookup_names(current_slot) if n in preset_slots), None)
                if preset_slot is None:
                    trace.append(f"preset {name!r} has no slot {current_slot!r}; skipping")
                    continue
                marker = ("preset", f"{name}#{preset_slot}")
                if marker in stack:
                    raise ValueError(f"cyclic preset reference {name!r} for slot {preset_slot!r}")
                target_specs = preset_slots[preset_slot]
                trace.append(f"preset {name!r}[{preset_slot}] -> {target_specs}")
                expand(
                    target_specs,
                    current_slot=preset_slot,
                    inherited_reasoning=eff_reasoning,
                    stack=stack | {marker},
                    applied=applied,
                )
                continue

            # 2. Pool / Alias reference (list or string in [models])
            if entry is not None:
                marker = ("alias", name)
                if marker in stack:
                    raise ValueError(f"cyclic model alias reference {name!r}")
                target_specs = _as_spec_list(entry, f"models.{name}")
                trace.append(f"alias {name!r} -> {target_specs}")
                expand(
                    target_specs,
                    current_slot=current_slot,
                    inherited_reasoning=eff_reasoning,
                    stack=stack | {marker},
                    applied=applied,
                )
                continue

            # 3. Slot reference (e.g. "t1" inside pr-review = ["t1"])
            if "/" not in name and name in active_slots:
                marker = ("slot", name)
                if marker in stack:
                    raise ValueError(f"cyclic slot reference {name!r}")
                if name not in referenced_slots:
                    referenced_slots.append(name)
                ref_kind = "tier" if _TIER_RE.match(name) else "role"
                ref_override = _match_override(overrides, (f"{ref_kind}:{name}",), applied, slot_mode=True)
                if ref_override is not None:
                    pat, repl = ref_override
                    trace.append(f"override {ref_kind}:{name} matched {pat!r} -> {repl}")
                    expand(
                        repl,
                        current_slot=name,
                        inherited_reasoning=eff_reasoning,
                        stack=stack,
                        applied=applied | {pat},
                        from_override=True,
                    )
                    continue
                target_specs = active_slots[name]
                trace.append(f"slot ref {name!r} -> {target_specs}")
                expand(
                    target_specs,
                    current_slot=name,
                    inherited_reasoning=eff_reasoning,
                    stack=stack | {marker},
                    applied=applied,
                )
                continue

            # 4. Concrete gateway/model target
            if "/" in name:
                gw, model_id = name.split("/", 1)
                if not gw or not model_id:
                    raise ValueError(f"invalid model spec {raw_spec!r}")
                provider = providers.get(gw)
                if provider is None:
                    if providers:
                        trace.append(f"skip {raw_spec!r}: unknown gateway {gw!r}")
                        continue
                    provider = ProviderConfig(gw)
                if not provider.enabled and not include_disabled:
                    trace.append(f"skip {gw}/{model_id}: gateway {gw!r} disabled")
                    continue
                final_reasoning = eff_reasoning or ""
                dedupe_key = (gw, model_id, final_reasoning)
                if dedupe_key in seen_candidates:
                    trace.append(f"dedupe {gw}/{model_id}" + (f":{final_reasoning}" if final_reasoning else ""))
                    continue
                seen_candidates.add(dedupe_key)
                trace.append(f"emit {gw}/{model_id}" + (f":{final_reasoning}" if final_reasoning else ""))
                emitted.append(ModelCandidate(
                    provider=gw,
                    route=gw,
                    model=model_id,
                    reasoning=final_reasoning,
                    budget_s=0,
                    driver=provider.driver,
                    provider_cfg=provider,
                ))
                continue

            trace.append(f"skip unknown spec {raw_spec!r}")

    expand(
        initial_specs,
        current_slot=effective_slot,
        inherited_reasoning=None,
        stack=init_stack,
        applied=init_applied,
        from_override=(matched_slot is not None),
    )

    if not emitted:
        if role:
            raise ValueError(f"no enabled role {role!r}")
        raise ValueError(f"no enabled model for tier {tier!r}")

    budget_fallbacks = ([effective_slot] if effective_slot != slot_name else []) + list(lookup_names[1:]) + referenced_slots
    budget_s = _slot_budget_s(cfg, slot_name, budget_fallbacks, 25 if role else 30)
    for cand in emitted:
        cand.budget_s = budget_s
    return emitted, trace


def has_enabled_role(cfg: Mapping[str, Any], name: str) -> bool:
    """Return True when `name` (or its label/short alias) is configured as an enabled role."""
    if not isinstance(cfg, Mapping) or not name:
        return False
    names = _role_lookup_names(name)
    if is_unified_models_config(cfg):
        ov = _overrides_table(cfg)
        if any(f"role:{n}" in ov for n in names):
            return True
        if cfg.get("extends") is not None and not _models_table(cfg):
            slots = _extract_slot_overrides(cfg)
        else:
            slots = _active_slots(cfg)
        if any(n in slots and bool(slots[n]) for n in names):
            return True
        enabled_roles = cfg.get("enabled_roles")
        return isinstance(enabled_roles, list) and any(n in enabled_roles for n in names)
    roles = cfg.get("roles")
    if not isinstance(roles, list):
        return False
    name_set = set(names)
    return any(isinstance(r, dict) and r.get("name") in name_set and r.get("enabled", True) for r in roles)


def configured_tiers(cfg: Mapping[str, Any]) -> list[str]:
    """Return every tier named by config, ordered highest to lowest (`t0`, `t1`, ...)."""
    if is_unified_models_config(cfg):
        if cfg.get("extends") is not None and not _models_table(cfg):
            slots = _extract_slot_overrides(cfg)
        else:
            slots = _active_slots(cfg)
        return sorted(k for k in slots if _TIER_RE.match(k))
    return sorted({
        row["tier"]
        for row in cfg.get("models", [])
        if isinstance(row, dict) and isinstance(row.get("tier"), str) and row["tier"]
    })


def configured_roles(cfg: Mapping[str, Any]) -> list[str]:
    """Return every non-tier role with non-empty candidates (works for unified and legacy views)."""
    if is_unified_models_config(cfg):
        if cfg.get("extends") is not None and not _models_table(cfg):
            slots = _extract_slot_overrides(cfg)
        else:
            slots = _active_slots(cfg)
        found = {k for k, v in slots.items() if v and not _TIER_RE.match(k)}
        for pat, val in _overrides_table(cfg).items():
            if val and pat.startswith("role:") and not any(c in pat for c in "*?["):
                rname = pat.split(":", 1)[1].strip()
                if rname and not _TIER_RE.match(rname):
                    found.add(rname)
        return sorted(found)
    return sorted({
        row["name"]
        for row in cfg.get("roles", [])
        if isinstance(row, dict) and isinstance(row.get("name"), str) and row["name"] and not _TIER_RE.match(row["name"])
    })


def implement_round_role(
    cfg: Mapping[str, Any],
    tier: str | None = None,
    *,
    round_num: int = 1,
    mode: str = "implement",
    heavy: bool = False,
) -> str | None:
    """Return the configured per-round implementer role for `(tier/heavy, round_num, mode)`, or `None`.

    Prefers label-aligned `round:*` keys (`round:1`, `round:1:heavy`, `round:2`, `round:3`,
    `round:merge`) with backwards-compatible fallback to `implement-r*` keys.
    Returns `None` when no matching per-round implementer role is defined so existing
    tier-based configs remain 100% backwards-compatible.
    """
    roles = set(configured_roles(cfg))
    if not roles:
        return None
    t = str(tier or "").strip()
    candidates: list[str] = []
    if mode == "merge":
        candidates.extend(["round:merge", "round:2", "implement-merge", "implement-r2"])
    elif round_num >= 3:
        if t:
            candidates.extend([f"round:3:{t}", f"implement-r3-{t}"])
        candidates.extend(["round:3", "implement-r3"])
    elif round_num == 2:
        if t:
            candidates.extend([f"round:2:{t}", f"implement-r2-{t}"])
        candidates.extend(["round:2", "implement-r2"])
    else:
        if t:
            candidates.extend([f"round:1:{t}", f"implement-r1-{t}"])
        if heavy or t in ("t0", "t1"):
            candidates.extend(["round:1:heavy", "implement-r1-heavy"])
        candidates.extend(["round:1", "implement-r1"])
    for name in candidates:
        if name in roles:
            return name
    return None


def materialize_legacy_view(cfg: Mapping[str, Any], *, include_disabled: bool = False) -> dict[str, Any]:
    """Project a unified config into the legacy `{providers, models, roles, flows}` view.

    Useful for Hub schedulers (`status-pick`, `reconciler`, `lane-top`) and selector
    lookups so they automatically see expanded presets, hub `[models.overrides]`,
    disabled gateways, `[limits]`, and `[budgets]` without duplicating resolver logic.
    """
    if not is_unified_models_config(cfg):
        return dict(cfg)

    raw_gws = _merged_raw_gateways(cfg)
    if cfg.get("extends") is not None and not _models_table(cfg):
        out_overlay: dict[str, Any] = {"providers": raw_gws, "models": [], "roles": []}
        if "flows" in cfg:
            out_overlay["flows"] = dict(cfg["flows"])
        return out_overlay
    active_slots = _active_slots(cfg)
    alias_cfg = cfg.get("aliases") if isinstance(cfg.get("aliases"), dict) else {}
    reverse_alias: dict[str, str] = {}
    for al, target in alias_cfg.items():
        if isinstance(al, str) and isinstance(target, str):
            reverse_alias.setdefault(target, al)

    tier_rows: list[dict[str, Any]] = []
    role_rows: list[dict[str, Any]] = []

    for tier in configured_tiers(cfg):
        try:
            cands, _ = _expand_unified(cfg, tier=tier, include_disabled=include_disabled)
        except ValueError:
            continue
        for idx, c in enumerate(cands, start=1):
            row: dict[str, Any] = {
                "tier": tier,
                "order": idx,
                "provider": c.provider,
                "route": c.route,
                "model": c.model,
                "reasoning": c.reasoning,
                "budget_min": max(1, c.budget_s // 60),
                "enabled": c.provider_cfg.enabled,
            }
            cap = candidate_max_slots(cfg, tier, c.provider, c.model)
            if cap is not None:
                row["max_slots"] = cap
            al = reverse_alias.get(f"{c.provider}/{c.model}")
            if al:
                row["alias"] = al
            tier_rows.append(row)

    for slot in sorted(active_slots):
        if _TIER_RE.match(slot):
            continue
        try:
            cands, _ = _expand_unified(cfg, role=slot, include_disabled=include_disabled)
        except ValueError:
            continue
        for idx, c in enumerate(cands, start=1):
            rrow: dict[str, Any] = {
                "name": slot,
                "order": idx,
                "provider": c.provider,
                "route": c.route,
                "model": c.model,
                "reasoning": c.reasoning,
                "budget_min": max(1, c.budget_s // 60),
                "enabled": c.provider_cfg.enabled,
            }
            al = reverse_alias.get(f"{c.provider}/{c.model}")
            if al:
                rrow["alias"] = al
            role_rows.append(rrow)

    out: dict[str, Any] = {
        "providers": raw_gws,
        "models": tier_rows,
        "roles": role_rows,
    }
    if "flows" in cfg:
        out["flows"] = dict(cfg["flows"])
    return out


def model_alias(row: Mapping[str, Any], cfg: dict | None = None) -> str:
    """Canonical concrete selector for a `[[models]]` row.

    Uses explicit `alias` if configured; otherwise `model` if unique across configured providers,
    or `provider/model` when multiple providers share the same model ID.
    """
    alias = str(row.get("alias") or "").strip()
    if alias:
        return alias
    mod = str(row.get("model") or "").strip()
    prov = str(row.get("provider") or "").strip()
    if cfg and prov and mod:
        rows = (
            materialize_legacy_view(cfg, include_disabled=True).get("models", [])
            if is_unified_models_config(cfg)
            else cfg.get("models", [])
        )
        provs_for_mod = {
            str(r.get("provider") or "").strip()
            for r in rows
            if isinstance(r, dict) and r.get("model") == mod and r.get("provider")
        }
        if len(provs_for_mod) > 1:
            return f"{prov}/{mod}"
    return mod


def resolve_model_selector(
    cfg: dict,
    selector: str,
    *,
    tier: str | None = None,
    include_disabled: bool = False,
) -> dict | None:
    """Resolve a concrete model selector (`provider/model`, `alias`, or `model`).

    Enabled rows (and enabled providers) are checked in deterministic `(tier_match, order, tier)`
    order so a repository's `models.toml` is the single source of truth with zero hardcoded model names.
    """
    sel = str(selector or "").strip()
    if not sel:
        return None
    if is_unified_models_config(cfg):
        view = materialize_legacy_view(cfg, include_disabled=include_disabled)
        matched = resolve_model_selector(view, sel, tier=tier, include_disabled=include_disabled)
        if matched is not None:
            return matched
        # Direct gateway/model selector: still enforce [models.overrides] and gateway enabled state.
        if "/" in sel:
            name, spec_r = parse_model_spec(sel, _models_table(cfg))
            gw, mod = name.split("/", 1)
            if not gw or not mod:
                return None
            # Run through unified expansion via a synthetic slot so hub overrides apply.
            synth = dict(cfg)
            synth_slots = dict(_extract_slot_overrides(cfg))
            synth_slots["__selector__"] = [sel]
            synth["slots"] = synth_slots
            try:
                cands, _ = _expand_unified(synth, role="__selector__", include_disabled=include_disabled)
            except ValueError:
                return None
            c = cands[0]
            return {
                "tier": tier or "",
                "order": 99,
                "provider": c.provider,
                "route": c.route,
                "model": c.model,
                "reasoning": c.reasoning or (spec_r or ""),
                "budget_min": _slot_budget_s(cfg, tier or "default", [], 30) // 60,
                "enabled": c.provider_cfg.enabled,
            }
        return None

    provs = _merged_raw_gateways(cfg)
    tier_rows = []
    for r in cfg.get("models", []):
        if not isinstance(r, dict) or not r.get("provider") or not r.get("model"):
            continue
        if not include_disabled:
            if not r.get("enabled", True):
                continue
            pcfg = provs.get(r["provider"])
            if isinstance(pcfg, dict) and not pcfg.get("enabled", True):
                continue
        tier_rows.append(r)
    tier_rows.sort(key=lambda r: (0 if (tier and r.get("tier") == tier) else 1, r.get("order", 99), str(r.get("tier") or "")))
    role_rows = []
    for r in cfg.get("roles", []):
        if not isinstance(r, dict) or not r.get("provider") or not r.get("model"):
            continue
        if not include_disabled:
            if not r.get("enabled", True):
                continue
            pcfg = provs.get(r["provider"])
            if isinstance(pcfg, dict) and not pcfg.get("enabled", True):
                continue
        role_rows.append(r)
    role_rows.sort(key=lambda r: (0 if str(r.get("name") or "").startswith(("round:", "implement-")) else 1, r.get("order", 99), str(r.get("name") or "")))
    rows = tier_rows + role_rows
    if "/" in sel:
        prov, mod = sel.split("/", 1)
        for r in rows:
            if r.get("provider") == prov and r.get("model") == mod:
                return r
    for r in rows:
        alias = str(r.get("alias") or "").strip()
        if alias and alias == sel:
            return r
    for r in rows:
        if r.get("model") == sel:
            return r
    return None


def model_selector_map(cfg: dict) -> dict[str, tuple[str, str]]:
    """Map every configured concrete selector (`model`, `provider/model`, optional `alias`) to `(provider, model)`."""
    if is_unified_models_config(cfg):
        return model_selector_map(materialize_legacy_view(cfg, include_disabled=True))

    out: dict[str, tuple[str, str]] = {}
    provs = _merged_raw_gateways(cfg)

    def _row_enabled(r: Mapping[str, Any]) -> bool:
        if not r.get("enabled", True):
            return False
        pcfg = provs.get(r["provider"])
        return not (isinstance(pcfg, dict) and not pcfg.get("enabled", True))

    rows = [r for r in cfg.get("models", []) if isinstance(r, dict) and r.get("provider") and r.get("model")]
    rows.sort(key=lambda r: (not _row_enabled(r), r.get("order", 99), str(r.get("tier") or "")))
    role_rows = [r for r in cfg.get("roles", []) if isinstance(r, dict) and r.get("provider") and r.get("model")]
    role_rows.sort(key=lambda r: (not _row_enabled(r), 0 if str(r.get("name") or "").startswith(("round:", "implement-")) else 1, r.get("order", 99), str(r.get("name") or "")))
    for r in rows + role_rows:
        pm = (str(r["provider"]), str(r["model"]))
        out.setdefault(f"{pm[0]}/{pm[1]}", pm)
        out.setdefault(pm[1], pm)
        alias = str(r.get("alias") or "").strip()
        if alias:
            out.setdefault(alias, pm)
    return out


def llm_enabled(cfg: Mapping[str, Any]) -> bool:
    """Return False when the master `[flows].llm_enabled` kill switch is explicitly false."""
    flows = cfg.get("flows")
    if flows is None:
        return True
    if not isinstance(flows, dict):
        raise ValueError("flows must be a table")
    val = flows.get("llm_enabled", True)
    if not isinstance(val, bool):
        raise ValueError("flows.llm_enabled must be a boolean")
    return val


def flow_enabled(cfg: Mapping[str, Any], name: str) -> bool:
    """Return False when `[flows].llm_enabled` or `[flows].<name>` is explicitly false."""
    if not llm_enabled(cfg):
        return False
    flows = cfg.get("flows")
    if not isinstance(flows, dict):
        return True
    val = flows.get(name, True)
    if not isinstance(val, bool):
        raise ValueError(f"flows.{name} must be a boolean")
    return val


def explain_candidates(
    cfg: dict,
    *,
    role: str | None = None,
    tier: str | None = None,
    model_name: str | None = None,
    legacy_name: str | None = None,
) -> tuple[list[ModelCandidate], list[str]]:
    """Resolve candidates and return `(candidates, trace_lines)` for inspection / debugging."""
    if not llm_enabled(cfg):
        raise ValueError("LLM execution disabled (flows.llm_enabled = false)")
    if is_unified_models_config(cfg):
        if role:
            return _expand_unified(cfg, role=role)
        if tier:
            return _expand_unified(cfg, tier=tier)
        selector = model_name or legacy_name
        if selector:
            matched = resolve_model_selector(cfg, selector)
            if not matched:
                raise ValueError(f"unknown or disabled model selector {selector!r}")
            providers = _providers(cfg)
            gw = matched["provider"]
            pcfg = providers.get(gw) or ProviderConfig(gw)
            cand = ModelCandidate(
                provider=gw,
                route=matched.get("route") or gw,
                model=matched["model"],
                reasoning=matched.get("reasoning", ""),
                budget_s=int(matched.get("budget_min", 30)) * 60,
                driver=pcfg.driver,
                provider_cfg=pcfg,
            )
            return [cand], [f"selector {selector!r} -> {cand.route}/{cand.model}"]
        raise ValueError("pass role, tier, or model_name")

    cands = _resolve_legacy_candidates(cfg, role=role, tier=tier, model_name=model_name, legacy_name=legacy_name)
    trace = [f"legacy -> {c.route}/{c.model}" + (f":{c.reasoning}" if c.reasoning else "") for c in cands]
    return cands, trace


def _resolve_legacy_candidates(
    cfg: dict,
    *,
    role: str | None = None,
    tier: str | None = None,
    model_name: str | None = None,
    legacy_name: str | None = None,
) -> list[ModelCandidate]:
    providers = _providers(cfg)

    def provider_enabled(row):
        name = row.get("provider")
        if not name:
            return True
        provider = providers.get(name)
        return True if provider is None else provider.enabled

    def rows(kind, key, value):
        return sorted(
            (r for r in cfg.get(kind, []) if r.get(key) == value and r.get("enabled", True) and provider_enabled(r)),
            key=lambda r: r.get("order", 99),
        )

    def candidate(row, default_budget=30):
        name = row["provider"]
        provider = providers.get(name) or ProviderConfig(name)
        return ModelCandidate(
            name,
            row.get("route") or name,
            row["model"],
            row.get("reasoning", ""),
            int(row.get("budget_min", default_budget)) * 60,
            provider.driver,
            provider,
        )

    if role:
        selected = []
        for candidate_role in _role_lookup_names(role):
            selected = rows("roles", "name", candidate_role)
            if selected:
                break
        if not selected:
            raise ValueError(f"no enabled role {role!r}")
        result = []
        missing_tier = None
        for row in selected:
            if row.get("tier") and not row.get("model"):
                matches = rows("models", "tier", row["tier"])
                if not matches:
                    if missing_tier is None:
                        missing_tier = row["tier"]
                    continue
                for match in matches:
                    merged = dict(match)
                    if row.get("budget_min"):
                        merged["budget_min"] = row["budget_min"]
                    result.append(candidate(merged))
            else:
                result.append(candidate(row, 25))
        if not result:
            if missing_tier is not None:
                raise ValueError(f"no enabled model for tier {missing_tier!r}")
            raise ValueError(f"no enabled role {role!r}")
        return result
    if tier:
        selected = rows("models", "tier", tier)
        if not selected:
            raise ValueError(f"no enabled model for tier {tier!r}")
        return [candidate(row) for row in selected]
    selector = model_name or legacy_name
    if selector:
        matched = resolve_model_selector(cfg, selector)
        if not matched:
            raise ValueError(f"unknown or disabled model selector {selector!r}")
        return [candidate(matched)]
    raise ValueError("pass role, tier, or model_name")


def resolve_candidates(
    cfg: dict,
    *,
    role: str | None = None,
    tier: str | None = None,
    model_name: str | None = None,
    legacy_name: str | None = None,
) -> list[ModelCandidate]:
    cands, _ = explain_candidates(cfg, role=role, tier=tier, model_name=model_name, legacy_name=legacy_name)
    return cands


def parse_llm_env(raw: str) -> dict[str, str]:
    if not raw or not raw.strip():
        return {}
    if raw.lstrip().startswith("{"):
        try:
            data = json.loads(raw)
        except ValueError:
            raise ValueError("invalid SHIPYARD_LLM_ENV JSON") from None
        if not isinstance(data, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in data.items()):
            raise ValueError("SHIPYARD_LLM_ENV must be a string mapping")
        return data
    result = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            raise ValueError("invalid SHIPYARD_LLM_ENV line")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        result[key] = value
    return result


_SCRUB = {
    "SHIPYARD_API_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "GH_READ_TOKEN", "APP_TOKEN", "GH_ENTERPRISE_TOKEN",
    "GITHUB_ENTERPRISE_TOKEN", "DISPATCH_TOKEN", "MODELS_TOML_TOKEN", "SHIPYARD_LLM_ENV",
    "GIT_CONFIG_COUNT",
}


def _is_scrubbed_env(name: str) -> bool:
    return name in _SCRUB or name.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))


def build_provider_env(
    provider_cfg: ProviderConfig,
    base_env: Mapping[str, str] | None = None,
    llm_env_raw: str | None = None,
) -> dict[str, str]:
    base = dict(os.environ if base_env is None else base_env)
    llm_env = parse_llm_env(base.get("SHIPYARD_LLM_ENV", "") if llm_env_raw is None else llm_env_raw)
    sources = {**base, **llm_env}
    env = {k: v for k, v in base.items() if not _is_scrubbed_env(k)}
    mappings = dict(provider_cfg.env_from)
    if provider_cfg.api_key_env:
        if not provider_cfg.api_key_file or sources.get(provider_cfg.api_key_env):
            mappings[provider_cfg.api_key_env] = provider_cfg.api_key_env
        elif provider_cfg.api_key_env in llm_env:
            env.pop(provider_cfg.api_key_env, None)
    if provider_cfg.base_url_env:
        mappings[provider_cfg.base_url_env] = provider_cfg.base_url_env
    for target, source in mappings.items():
        if not sources.get(source):
            raise ValueError(f"missing provider environment variable {source}")
        env[target] = sources[source]
    env.update(provider_cfg.env)
    return {k: v for k, v in env.items() if not _is_scrubbed_env(k)}
