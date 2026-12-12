"""Resolve explicit installation-owned inference APIs for native CLI routes."""
from dataclasses import replace
import re
from urllib.parse import urlsplit

import models


def adapt(config, candidate):
    if candidate.driver == "pi":
        return candidate
    if candidate.provider_cfg.thinking_level_map:
        raise ValueError("custom thinking map requires an adapter")
    gateway = models._merged_raw_gateways(config)[candidate.provider]
    settings = gateway.get("session_api")
    if not isinstance(settings, dict) or candidate.driver not in {"claude", "grok", "codex"}:
        raise ValueError("native driver requires an adapter")
    protocol = settings.get("api")
    if candidate.driver == "claude":
        if protocol != "anthropic-messages":
            raise ValueError("Claude requires a Messages endpoint")
    elif protocol not in ("openai-responses", "openai-completions"):
        raise ValueError("expected Responses or Chat Completions")
    base = settings.get("base_url")
    if not isinstance(base, str):
        raise ValueError("missing session API endpoint")
    url = urlsplit(base)
    if url.scheme != "https" and not (url.scheme == "http" and url.hostname == "127.0.0.1"):
        raise ValueError("remote session APIs require HTTPS")
    if url.port == 0 or not url.hostname or url.username is not None or url.query or url.fragment:
        raise ValueError("invalid session API endpoint")
    table = settings.get("models")
    model = table.get(candidate.model) if isinstance(table, dict) else None
    if not isinstance(model, str) or not model.strip():
        raise ValueError("missing explicit API model mapping")
    key = settings.get("api_key_env")
    if (not isinstance(key, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", key)
            or models._is_scrubbed_env(key) or key == "SHIPYARD_SESSION_TOKEN"):
        raise ValueError("expected dedicated session API key variable")
    limit = settings.get("max_tokens")
    if type(limit) is not int or limit < 1:
        raise ValueError("expected positive session API max_tokens")
    if candidate.provider_cfg.max_tokens:
        limit = min(limit, candidate.provider_cfg.max_tokens)
    # Build a fresh configuration. CLI OAuth, files, command arguments and
    # provider env mappings are deliberately unavailable to the HTTP client.
    cfg = models.ProviderConfig(candidate.provider, api=protocol, base_url=base,
                                api_key_env=key, max_tokens=limit,
                                hold_min=candidate.provider_cfg.hold_min)
    return replace(candidate, model=model, driver="pi", provider_cfg=cfg)
