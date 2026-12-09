"""Model routing and secret-safe provider environment construction."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass
class ProviderConfig:
    name: str
    driver: str = "pi"
    enabled: bool = True
    api: str | None = None
    base_url: str | None = None
    base_url_env: str | None = None
    api_key_env: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    env_from: dict[str, str] = field(default_factory=dict)
    command: list[str] = field(default_factory=list)
    usage_limit: list[str] = field(default_factory=list)
    extra_args: list[str] = field(default_factory=list)

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("provider name must be a nonempty string")
        if self.driver not in ("pi", "claude", "codex", "command"):
            raise ValueError(f"invalid driver for provider {self.name}")
        if not isinstance(self.enabled, bool):
            raise ValueError(f"provider {self.name}: enabled must be a boolean")
        for key in ("api", "base_url", "base_url_env", "api_key_env"):
            value = getattr(self, key)
            if value is not None and (not isinstance(value, str) or not value):
                raise ValueError(f"provider {self.name}: {key} must be a nonempty string")
        for key in ("env", "env_from"):
            value = getattr(self, key)
            if not isinstance(value, dict) or any(not isinstance(k, str) or not k or not isinstance(v, str) for k, v in value.items()):
                raise ValueError(f"provider {self.name}: {key} must be a string mapping")
        for key in ("base_url_env", "api_key_env"):
            value = getattr(self, key)
            if value and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
                raise ValueError(f"provider {self.name}: invalid {key}")
        for key in ("env", "env_from"):
            for target, value in getattr(self, key).items():
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", target) or (key == "env_from" and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value)):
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


def _providers(cfg: dict) -> dict[str, ProviderConfig]:
    raw = cfg.get("providers", {})
    if not isinstance(raw, dict):
        raise ValueError("providers must be a table")
    fields = set(ProviderConfig.__dataclass_fields__) - {"name"}
    result = {}
    for name, value in raw.items():
        if not isinstance(value, dict):
            raise ValueError(f"provider {name} must be a table")
        result[name] = ProviderConfig(name=name, **{k: v for k, v in value.items() if k in fields})
    return result


def configured_tiers(cfg: dict) -> list[str]:
    """Return every tier named by a model row, ordered highest to lowest."""
    return sorted({row["tier"] for row in cfg.get("models", [])
                   if isinstance(row, dict) and isinstance(row.get("tier"), str) and row["tier"]})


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
        provs_for_mod = {
            str(r.get("provider") or "").strip()
            for r in cfg.get("models", [])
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
    """Resolve a concrete model selector (`provider/model`, `alias`, or `model`) from `cfg["models"]`.

    Enabled rows (and enabled providers) are checked in deterministic `(tier_match, order, tier)`
    order so a repository's `models.toml` is the single source of truth with zero hardcoded model names.
    """
    sel = str(selector or "").strip()
    if not sel:
        return None
    provs = cfg.get("providers") if isinstance(cfg.get("providers"), dict) else {}
    rows = []
    for r in cfg.get("models", []):
        if not isinstance(r, dict) or not r.get("provider") or not r.get("model"):
            continue
        if not include_disabled:
            if not r.get("enabled", True):
                continue
            pcfg = provs.get(r["provider"])
            if isinstance(pcfg, dict) and not pcfg.get("enabled", True):
                continue
        rows.append(r)
    rows.sort(key=lambda r: (0 if (tier and r.get("tier") == tier) else 1, r.get("order", 99), str(r.get("tier") or "")))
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
    out: dict[str, tuple[str, str]] = {}
    provs = cfg.get("providers") if isinstance(cfg.get("providers"), dict) else {}

    def _row_enabled(r: Mapping[str, Any]) -> bool:
        if not r.get("enabled", True):
            return False
        pcfg = provs.get(r["provider"])
        return not (isinstance(pcfg, dict) and not pcfg.get("enabled", True))

    rows = [r for r in cfg.get("models", []) if isinstance(r, dict) and r.get("provider") and r.get("model")]
    rows.sort(key=lambda r: (not _row_enabled(r), r.get("order", 99), str(r.get("tier") or "")))
    for r in rows:
        pm = (str(r["provider"]), str(r["model"]))
        out.setdefault(f"{pm[0]}/{pm[1]}", pm)
        out.setdefault(pm[1], pm)
        alias = str(r.get("alias") or "").strip()
        if alias:
            out.setdefault(alias, pm)
    return out


def llm_enabled(cfg: dict) -> bool:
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


def resolve_candidates(cfg: dict, *, role: str | None = None, tier: str | None = None,
                       model_name: str | None = None, legacy_name: str | None = None) -> list[ModelCandidate]:
    if not llm_enabled(cfg):
        raise ValueError("LLM execution disabled (flows.llm_enabled = false)")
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
        return ModelCandidate(name, row.get("route") or name, row["model"],
                              row.get("reasoning", ""), int(row.get("budget_min", default_budget)) * 60,
                              provider.driver, provider)

    if role:
        selected = rows("roles", "name", role)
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


_SCRUB = {"SHIPYARD_API_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "GH_READ_TOKEN", "APP_TOKEN", "GH_ENTERPRISE_TOKEN",
          "GITHUB_ENTERPRISE_TOKEN", "DISPATCH_TOKEN", "MODELS_TOML_TOKEN", "SHIPYARD_LLM_ENV",
          "GIT_CONFIG_COUNT"}


def build_provider_env(provider_cfg: ProviderConfig, base_env: Mapping[str, str] | None = None,
                       llm_env_raw: str | None = None) -> dict[str, str]:
    base = dict(os.environ if base_env is None else base_env)
    sources = {**base, **parse_llm_env(base.get("SHIPYARD_LLM_ENV", "") if llm_env_raw is None else llm_env_raw)}
    env = {k: v for k, v in base.items() if k not in _SCRUB and not k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))}
    mappings = dict(provider_cfg.env_from)
    for source in (provider_cfg.api_key_env, provider_cfg.base_url_env):
        if source:
            mappings[source] = source
    for target, source in mappings.items():
        if not sources.get(source):
            raise ValueError(f"missing provider environment variable {source}")
        env[target] = sources[source]
    env.update(provider_cfg.env)
    return {k: v for k, v in env.items() if k not in _SCRUB and not k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))}
