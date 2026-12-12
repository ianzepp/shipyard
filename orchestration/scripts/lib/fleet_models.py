"""Project Shipyard model settings into a scheduler view bounded by fleet capacity."""
import copy

if __package__:
    from . import config as _shipyard_config, models as _shipyard_models
else:
    import config as _shipyard_config
    import models as _shipyard_models


def normalize_legacy_view(cfg: dict | None, *, include_disabled: bool = True) -> dict:
    """Project a unified config into `{providers, models, roles, flows}` for Hub scripts."""
    if not isinstance(cfg, dict) or not cfg:
        return {}
    if _shipyard_models.is_unified_models_config(cfg):
        return _shipyard_models.materialize_legacy_view(cfg, include_disabled=include_disabled)
    return copy.deepcopy(cfg)


def _enforce_hub_provider_bounds(runner_provs: dict, merged_provs: dict) -> dict:
    """Apply Hub infrastructure bounds so repo files can never bypass Hub caps or kill-switches."""
    out = copy.deepcopy(merged_provs) if isinstance(merged_provs, dict) else {}
    if not isinstance(runner_provs, dict):
        return out
    for name, rcfg in runner_provs.items():
        if not isinstance(rcfg, dict):
            continue
        cur = out.get(name)
        if not isinstance(cur, dict):
            copied = copy.deepcopy(rcfg)
            if copied.get("slots") == 0:
                copied["enabled"] = False
            out[name] = copied
            continue
        merged_p = {**copy.deepcopy(rcfg), **copy.deepcopy(cur)}
        if rcfg.get("enabled", True) is False:
            merged_p["enabled"] = False
        r_slots = rcfg.get("slots")
        c_slots = cur.get("slots")
        if isinstance(r_slots, int) and not isinstance(r_slots, bool):
            if isinstance(c_slots, int) and not isinstance(c_slots, bool):
                merged_p["slots"] = min(r_slots, c_slots)
            else:
                merged_p["slots"] = r_slots
        if merged_p.get("slots") == 0:
            merged_p["enabled"] = False
        r_hold = rcfg.get("hold_min")
        c_hold = cur.get("hold_min")
        if isinstance(r_hold, (int, float)) and not isinstance(r_hold, bool):
            if isinstance(c_hold, (int, float)) and not isinstance(c_hold, bool):
                merged_p["hold_min"] = max(r_hold, c_hold)
            else:
                merged_p["hold_min"] = r_hold
        out[name] = merged_p
    for name, val in out.items():
        if isinstance(val, dict) and val.get("slots") == 0:
            val["enabled"] = False
    return out


def _enforce_hub_flow_bounds(runner_flows: dict, merged_flows: dict) -> dict:
    """AND Hub `[flows]` kill-switches with repo flow settings."""
    out = copy.deepcopy(merged_flows) if isinstance(merged_flows, dict) else {}
    if not isinstance(runner_flows, dict):
        return out
    for key, rval in runner_flows.items():
        if rval is False:
            out[key] = False
        elif key not in out:
            out[key] = copy.deepcopy(rval)
    return out


def _enforce_hub_model_slot_bounds(runner_models: list | None, merged_models: list | None) -> list:
    """Clamp per-(tier, provider, model) `max_slots` against Hub's upper bound."""
    out = copy.deepcopy(merged_models) if isinstance(merged_models, list) else []
    if not isinstance(runner_models, list):
        return out
    hub_caps: dict[tuple[str, str, str], int] = {}
    for row in runner_models:
        if not isinstance(row, dict):
            continue
        cap = row.get("max_slots")
        if _is_int(cap):
            key = (str(row.get("tier") or ""), str(row.get("provider") or ""), str(row.get("model") or ""))
            if all(key):
                hub_caps[key] = min(hub_caps[key], cap) if key in hub_caps else cap
    for row in out:
        if not isinstance(row, dict):
            continue
        key = (str(row.get("tier") or ""), str(row.get("provider") or ""), str(row.get("model") or ""))
        if key in hub_caps:
            rcap = row.get("max_slots")
            row["max_slots"] = min(hub_caps[key], rcap) if _is_int(rcap) else hub_caps[key]
    return out


def _is_int(val) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _is_num(val) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _validate_legacy_repo_cfg(cfg: dict) -> None:
    """Validate legacy repo models.toml structure so malformed files fall back cleanly."""
    if "providers" in cfg:
        provs = cfg["providers"]
        if not isinstance(provs, dict):
            raise ValueError("providers must be a table")
        for pname, pval in provs.items():
            if not isinstance(pval, dict):
                raise ValueError(f"provider {pname} must be a table")
            if "enabled" in pval and not isinstance(pval["enabled"], bool):
                raise ValueError(f"provider {pname}.enabled must be a boolean")
            if "slots" in pval and not _is_int(pval["slots"]):
                raise ValueError(f"provider {pname}.slots must be an integer")
            if "hold_min" in pval and not _is_num(pval["hold_min"]):
                raise ValueError(f"provider {pname}.hold_min must be a number")
    if "flows" in cfg:
        flows = cfg["flows"]
        if not isinstance(flows, dict):
            raise ValueError("flows must be a table")
        for fname, fval in flows.items():
            if not isinstance(fval, bool):
                raise ValueError(f"flows.{fname} must be a boolean")
    if "models" in cfg:
        models = cfg["models"]
        if not isinstance(models, list):
            raise ValueError("models must be a list of tables")
        for idx, row in enumerate(models):
            if not isinstance(row, dict):
                raise ValueError(f"models[{idx}] must be a table")
            prov = row.get("provider")
            mod = row.get("model")
            if not isinstance(prov, str) or not prov.strip():
                raise ValueError(f"models[{idx}].provider must be a non-empty string")
            if not isinstance(mod, str) or not mod.strip():
                raise ValueError(f"models[{idx}].model must be a non-empty string")
            if "enabled" in row and not isinstance(row["enabled"], bool):
                raise ValueError(f"models[{idx}].enabled must be a boolean")
            if "order" in row and not _is_int(row["order"]):
                raise ValueError(f"models[{idx}].order must be an integer")
            if "max_slots" in row and not _is_int(row["max_slots"]):
                raise ValueError(f"models[{idx}].max_slots must be an integer")
    if "roles" in cfg:
        roles = cfg["roles"]
        if not isinstance(roles, list):
            raise ValueError("roles must be a list of tables")
        for idx, row in enumerate(roles):
            if not isinstance(row, dict):
                raise ValueError(f"roles[{idx}] must be a table")
            name = row.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"roles[{idx}].name must be a non-empty string")
            if "enabled" in row and not isinstance(row["enabled"], bool):
                raise ValueError(f"roles[{idx}].enabled must be a boolean")
            if "order" in row and not _is_int(row["order"]):
                raise ValueError(f"roles[{idx}].order must be an integer")


def merge_repo_models(runner_cfg: dict, repo_cfg: dict | None) -> dict:
    """Merge a repo's `.github/shipyard/models.toml` with Hub's `models.toml`.

    Supports both legacy (`[[models]]`/`[[roles]]`) and unified (`[gateways]`/`[models]`/`extends`)
    configs, returning a legacy-compatible `{providers, models, roles, flows}` view while
    enforcing Hub `[gateways.*]`/`[providers.*]` caps, kill-switches, cooldowns, `[flows]`
    kill-switches, and `[models.overrides]`.
    """
    base = copy.deepcopy(runner_cfg) if isinstance(runner_cfg, dict) else {}
    base_unified = _shipyard_models.is_unified_models_config(base)
    repo_unified = isinstance(repo_cfg, dict) and _shipyard_models.is_unified_models_config(repo_cfg)

    if not isinstance(repo_cfg, dict) or not repo_cfg:
        return normalize_legacy_view(base, include_disabled=True)

    if base_unified or repo_unified:
        _shipyard_config._reject_downstream_key_files(repo_cfg)
        if "inherit_runner" in repo_cfg and not isinstance(repo_cfg["inherit_runner"], bool):
            raise ValueError("inherit_runner must be a boolean")
        default_inherit = _shipyard_config._default_inherit_runner(repo_cfg)
        inherit = repo_cfg.get("inherit_runner", default_inherit)
        if not repo_unified:
            _validate_legacy_repo_cfg(repo_cfg)
        if inherit:
            merged_unified = _shipyard_config._merge_models(base, repo_cfg)
        else:
            # Standalone repo config still inherits Hub safety bounds (gateways kill-switches/caps, flows, overrides).
            merged_unified = copy.deepcopy(repo_cfg)
            if not _shipyard_models.is_unified_models_config(merged_unified):
                merged_unified = _shipyard_models.legacy_to_unified(
                    merged_unified,
                    as_repo_overlay=False,
                    base_gateways=_shipyard_models._merged_raw_gateways(base),
                )
            base_gws = _shipyard_models._merged_raw_gateways(base)
            over_gws = _shipyard_models._merged_raw_gateways(merged_unified)
            merged_unified["gateways"] = _shipyard_config._merge_gateway_tables(base_gws, over_gws)
            merged_unified.pop("providers", None)
            merged_unified["flows"] = _enforce_hub_flow_bounds(
                base.get("flows") or {},
                merged_unified.get("flows") or {},
            )
            hub_overrides = (base.get("models") or {}).get("overrides") if isinstance(base.get("models"), dict) else None
            if hub_overrides:
                models_tbl = dict(merged_unified.get("models") or {})
                models_tbl["overrides"] = copy.deepcopy(hub_overrides)
                merged_unified["models"] = models_tbl
        _shipyard_models.validate_models_config(merged_unified)
        return _shipyard_models.materialize_legacy_view(merged_unified, include_disabled=True)

    # Pure legacy path (exact existing behavior)
    inherit = repo_cfg.get("inherit_runner", False)
    if not isinstance(inherit, bool):
        raise ValueError("inherit_runner must be a boolean")
    _validate_legacy_repo_cfg(repo_cfg)

    merged = _shipyard_config._merge_models(base, copy.deepcopy(repo_cfg)) if inherit else copy.deepcopy(repo_cfg)
    merged["providers"] = _enforce_hub_provider_bounds(
        base.get("providers") or {},
        merged.get("providers") or {},
    )
    merged["flows"] = _enforce_hub_flow_bounds(
        base.get("flows") or {},
        merged.get("flows") or {},
    )
    merged["models"] = _enforce_hub_model_slot_bounds(
        base.get("models") or [],
        merged.get("models") or [],
    )
    return merged
