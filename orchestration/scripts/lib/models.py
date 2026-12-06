"""Model routing and secret-safe provider environment construction."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Mapping


@dataclass
class ProviderConfig:
    name: str
    driver: str = "pi"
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


_LEGACY = {
    "default": ("opencode-go", "opencode-go", "deepseek-v4.1-flash", "", 30, "t2"),
    "deepseek-flash": ("deepseek", "deepseek", "deepseek-flash", "high", 30, "t2"),
    "glm-5.4": ("zai", "zai", "glm-5.4", "high", 45, "t1"),
    "glm-5.3": ("zai", "zai", "glm-5.3", "high", 45, "t1"),
    "glm-5.3-flash": ("zai", "zai", "glm-5.3-flash", "max", 30, "t2"),
    "qwen4-35b-a3b": ("pepper", "pepper", "qwen4-35b-a3b", "low", 30, "t3"),
    "sol": ("codex", "codex", "gpt-6.2-sol", "medium", 40, "t0"),
    "terra": ("codex", "codex", "gpt-6.1-terra", "medium", 30, "t1"),
    "luna": ("codex", "codex", "gpt-6-luna", "xhigh", 30, "t2"),
    "luna-go": ("opencode-go", "opencode-go-luna", "gpt-6-luna", "xhigh", 30, "t2"),
}


def configured_tiers(cfg: dict) -> list[str]:
    """Return every tier named by a model row, ordered highest to lowest."""
    return sorted({row["tier"] for row in cfg.get("models", [])
                   if isinstance(row, dict) and isinstance(row.get("tier"), str) and row["tier"]})


def legacy_model(name: str) -> tuple[str, str]:
    if name not in _LEGACY:
        raise ValueError(f"unknown legacy lane {name!r}")
    return _LEGACY[name][0], _LEGACY[name][2]


def legacy_tier(name: str) -> str:
    if name not in _LEGACY:
        raise ValueError(f"unknown legacy lane {name!r}")
    return _LEGACY[name][5]


def resolve_candidates(cfg: dict, *, role: str | None = None, tier: str | None = None,
                       legacy_name: str | None = None) -> list[ModelCandidate]:
    providers = _providers(cfg)

    def rows(kind, key, value):
        return sorted((r for r in cfg.get(kind, []) if r.get(key) == value and r.get("enabled", True)),
                      key=lambda r: r.get("order", 99))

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
        for row in selected:
            if row.get("tier") and not row.get("model"):
                matches = rows("models", "tier", row["tier"])
                if not matches:
                    raise ValueError(f"no enabled model for tier {row['tier']!r}")
                for match in matches:
                    merged = dict(match)
                    if row.get("budget_min"):
                        merged["budget_min"] = row["budget_min"]
                    result.append(candidate(merged))
            else:
                result.append(candidate(row, 25))
        return result
    if tier:
        selected = rows("models", "tier", tier)
        if not selected:
            raise ValueError(f"no enabled model for tier {tier!r}")
        return [candidate(row) for row in selected]
    if legacy_name:
        if legacy_name not in _LEGACY:
            raise ValueError(f"unknown legacy lane {legacy_name!r}")
        name, route, model, reasoning, budget, _ = _LEGACY[legacy_name]
        matches = [r for r in rows("models", "provider", name)
                   if r.get("model") == model]
        row = {"provider": name, "route": route, "model": model,
               "reasoning": reasoning, "budget_min": budget}
        if matches:
            row.update(matches[0])
            row["route"] = matches[0].get("route") or route
        return [candidate(row)]
    raise ValueError("pass role, tier, or legacy_name")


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
