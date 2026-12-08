#!/usr/bin/env python3
"""Deterministic ground-truth hardware, toolchain, repeat-count, and error dumper for benchmark JSON receipts.

Used by the `paper` skill (`audit-forensic` and `research-baselines` subdomains) to inspect
recorded vs. <UNRECORDED> provenance before auditing manuscript prose or companion artifacts.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass, field
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from typing import Any


UNRECORDED = "<UNRECORDED>"
MIB_BYTES = 1024 * 1024
GIB_BYTES = 1024**3
TIB_BYTES = 1024**4
GB_BYTES = 10**9
TB_BYTES = 10**12


@dataclass
class GpuGroupSummary:
    source_key: str
    count: int
    name: str
    per_gpu_mib: int | None
    per_gpu_gib: float | None
    per_gpu_gb: float | None
    total_tib: float | None
    total_tb: float | None
    driver_version: str
    compute_cap: str
    max_sm_clock: str
    max_mem_clock: str
    power_limit: str


@dataclass
class HostHardwareSummary:
    source_key: str
    cpu_brand: str
    os_name: str
    mem_bytes: int | None
    mem_gib: float | None
    mem_gb: float | None
    logical_cpus: str
    gpu_cores: str
    graphics_api: str


@dataclass
class ToolchainEntry:
    tool: str
    path: str
    value: str


@dataclass
class RepeatAnomaly:
    path: str
    label: str
    field: str
    observed: int
    expected: int


@dataclass
class StatusAnomaly:
    path: str
    label: str
    status: str
    detail: str


@dataclass
class MirrorComparison:
    receipt: str
    mirror: str | None
    status: str  # "exact_match", "json_diff", "missing"
    receipt_sha256: str
    mirror_sha256: str | None = None
    added_paths: list[str] = field(default_factory=list)
    removed_paths: list[str] = field(default_factory=list)
    changed_paths: list[str] = field(default_factory=list)


@dataclass
class ReceiptProvenance:
    path: str
    sha256: str
    schema: str
    date: str
    tool_release: str
    tool_version: str
    source_commit: str
    gpu_groups: list[GpuGroupSummary] = field(default_factory=list)
    host_hardware: list[HostHardwareSummary] = field(default_factory=list)
    hardware_notes: list[str] = field(default_factory=list)
    toolchain_entries: list[ToolchainEntry] = field(default_factory=list)
    nvcc_arches: list[str] = field(default_factory=list)
    forcing_modes: list[str] = field(default_factory=list)
    repeat_anomalies: list[RepeatAnomaly] = field(default_factory=list)
    status_anomalies: list[StatusAnomaly] = field(default_factory=list)
    verbatim_error_notes: list[str] = field(default_factory=list)

    def entries_for(self, tool: str) -> list[ToolchainEntry]:
        return [e for e in self.toolchain_entries if e.tool == tool]

    def summary_for(self, tool: str) -> str:
        items = self.entries_for(tool)
        if not items:
            return UNRECORDED
        if len(items) == 1 and "." not in items[0].path and "[" not in items[0].path:
            return items[0].value
        if len(items) == 1 and items[0].path in ("hardware.nvcc_version", "exllamav3.version"):
            return items[0].value
        return "; ".join(f"{e.value} @{e.path}" for e in items)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_mib(raw: str) -> int | None:
    m = re.search(r"(\d+)\s*MiB", raw, re.IGNORECASE)
    if m:
        return int(m.group(1))
    m2 = re.fullmatch(r"\s*(\d+)\s*", raw)
    return int(m2.group(1)) if m2 else None


def parse_gpus_csv(source_key: str, text: str) -> list[GpuGroupSummary]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return []
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    if not reader.fieldnames:
        return []
    rows = []
    for raw_row in reader:
        row = {k.strip(): (v.strip() if isinstance(v, str) else "") for k, v in raw_row.items() if k}
        rows.append(row)
    if not rows:
        return []

    grouped: dict[tuple[str, ...], list[dict[str, str]]] = {}
    for row in rows:
        sig = (
            row.get("name", ""),
            row.get("memory.total [MiB]", ""),
            row.get("driver_version", ""),
            row.get("compute_cap", ""),
            row.get("clocks.max.sm [MHz]", ""),
            row.get("clocks.max.memory [MHz]", ""),
            row.get("power.limit [W]", ""),
        )
        grouped.setdefault(sig, []).append(row)

    out: list[GpuGroupSummary] = []
    for sig, items in grouped.items():
        name, mem_raw, driver, cc, max_sm, max_mem, power = sig
        count = len(items)
        per_mib = parse_mib(mem_raw)
        if per_mib is not None:
            per_bytes = per_mib * MIB_BYTES
            tot_bytes = per_bytes * count
            per_gib = round(per_bytes / GIB_BYTES, 2)
            per_gb = round(per_bytes / GB_BYTES, 2)
            tot_tib = round(tot_bytes / TIB_BYTES, 3)
            tot_tb = round(tot_bytes / TB_BYTES, 3)
        else:
            per_gib = per_gb = tot_tib = tot_tb = None
        out.append(
            GpuGroupSummary(
                source_key=source_key,
                count=count,
                name=name or UNRECORDED,
                per_gpu_mib=per_mib,
                per_gpu_gib=per_gib,
                per_gpu_gb=per_gb,
                total_tib=tot_tib,
                total_tb=tot_tb,
                driver_version=driver or UNRECORDED,
                compute_cap=cc or UNRECORDED,
                max_sm_clock=max_sm or UNRECORDED,
                max_mem_clock=max_mem or UNRECORDED,
                power_limit=power or UNRECORDED,
            )
        )
    return out


def parse_host_hardware(source_key: str, hw: dict[str, Any]) -> HostHardwareSummary | None:
    if not any(k in hw for k in ("cpu_brand", "chipset_model", "memsize_bytes")):
        return None
    mem_raw = hw.get("memsize_bytes")
    mem_bytes: int | None = None
    if isinstance(mem_raw, int):
        mem_bytes = mem_raw
    elif isinstance(mem_raw, str) and mem_raw.strip().isdigit():
        mem_bytes = int(mem_raw.strip())
    mem_gib = round(mem_bytes / GIB_BYTES, 2) if mem_bytes is not None else None
    mem_gb = round(mem_bytes / GB_BYTES, 2) if mem_bytes is not None else None
    return HostHardwareSummary(
        source_key=source_key,
        cpu_brand=str(hw.get("cpu_brand") or hw.get("chipset_model") or UNRECORDED),
        os_name=str(hw.get("os") or UNRECORDED),
        mem_bytes=mem_bytes,
        mem_gib=mem_gib,
        mem_gb=mem_gb,
        logical_cpus=str(hw.get("logical_cpus") or UNRECORDED),
        gpu_cores=str(hw.get("total_number_of_cores") or UNRECORDED),
        graphics_api=str(hw.get("metal_support") or UNRECORDED),
    )


def extract_nvcc_line(raw: str) -> str:
    for line in raw.splitlines():
        if "release" in line.lower() and "cuda" in line.lower():
            return line.strip()
    non_empty = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    return non_empty[-1] if non_empty else UNRECORDED


def row_label(obj: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("label", "rung", "n", "rows", "layers", "partitions", "compiled", "shape", "variant"):
        if key in obj and obj[key] is not None:
            parts.append(f"{key}={obj[key]}")
    return ", ".join(parts) if parts else "<unnamed>"


def _extract_direct_tool_map(obj: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """Extract toolchain fields declared directly on `obj` (not recursively).

    Returns {tool_name: (field_key, extracted_value)}.
    """
    found: dict[str, tuple[str, str]] = {}
    for k, v in obj.items():
        kl = k.lower()
        if isinstance(v, str) and v.strip():
            val = v.strip()
            if kl in ("torch_env", "pytorch_version", "torch"):
                found["pytorch"] = (k, val)
            elif kl == "triton_version" or (kl == "triton" and re.search(r"\d+\.\d+", val)):
                found["triton"] = (k, val)
            elif kl in ("image", "imagename", "container_image", "docker_image"):
                found["container_image"] = (k, val)
            elif kl == "nvcc_version":
                found["nvcc"] = (k, extract_nvcc_line(val))
            elif kl == "nvcc_flags" and "nvcc" not in found:
                found["nvcc"] = (k, f"flags only ({val})")
            elif kl == "exllamav3_version":
                found["exllamav3"] = (k, val)
        elif isinstance(v, dict) and kl in ("pytorch", "triton", "exllamav3"):
            ver = v.get("version")
            if isinstance(ver, str) and ver.strip():
                found[kl] = (f"{k}.version", ver.strip())
    return found


def _collect_subtree_tools(obj: Any) -> set[str]:
    """Return every toolchain name recorded anywhere within `obj`'s subtree."""
    tools: set[str] = set()
    if isinstance(obj, dict):
        tools |= set(_extract_direct_tool_map(obj).keys())
        for v in obj.values():
            if isinstance(v, (dict, list)):
                tools |= _collect_subtree_tools(v)
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                tools |= _collect_subtree_tools(item)
    return tools


def audit_receipt(path: Path, *, default_reps: int = 3, base_dir: Path | None = None) -> ReceiptProvenance:
    raw_bytes = path.read_bytes()
    digest = hashlib.sha256(raw_bytes).hexdigest()
    try:
        doc = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(doc, dict):
        raise ValueError(f"expected JSON object at root of {path}, got {type(doc).__name__}")

    display_path = str(path.relative_to(base_dir)) if base_dir and path.is_relative_to(base_dir) else str(path)

    # Top-level tool identity (supports both structured nested tool blocks and flat fields)
    tool_release = UNRECORDED
    tool_version = UNRECORDED
    source_commit = UNRECORDED
    faber_blk = doc.get("faber")
    if isinstance(faber_blk, dict):
        tool_release = str(faber_blk.get("release_tag") or tool_release)
        tool_version = str(faber_blk.get("version_output") or faber_blk.get("version") or tool_version)
        ident = faber_blk.get("identity")
        if isinstance(ident, dict) and ident.get("sourceCommit"):
            source_commit = str(ident["sourceCommit"])
        elif faber_blk.get("edge_sha"):
            source_commit = str(faber_blk["edge_sha"])
    if tool_version == UNRECORDED and doc.get("faber_version"):
        tool_version = str(doc["faber_version"])
    if tool_release == UNRECORDED and doc.get("release_tag"):
        tool_release = str(doc["release_tag"])
    if source_commit == UNRECORDED and doc.get("faber_commit"):
        source_commit = str(doc["faber_commit"])

    rec = ReceiptProvenance(
        path=display_path,
        sha256=digest,
        schema=str(doc.get("schema") or doc.get("schema_version") or UNRECORDED),
        date=str(doc.get("date") or doc.get("timestamp_utc") or UNRECORDED),
        tool_release=tool_release,
        tool_version=tool_version,
        source_commit=source_commit,
    )

    nvcc_arches_set: set[str] = set()
    forcing_seen: set[str] = set()
    rep_seen: set[tuple[str, str, str, int]] = set()
    status_seen: set[tuple[str, str, str, str]] = set()
    err_notes_seen: set[str] = set()
    toolchain_seen: set[tuple[str, str, str]] = set()

    def add_toolchain(tool: str, scope_path: str, value: str) -> None:
        key = (tool, scope_path, value)
        if key not in toolchain_seen:
            toolchain_seen.add(key)
            rec.toolchain_entries.append(ToolchainEntry(tool=tool, path=scope_path, value=value))

    def walk(obj: Any, prefix: str = "", inherited_tools: frozenset[str] = frozenset()) -> None:
        if isinstance(obj, dict):
            # Hardware blocks
            if prefix.endswith(".hardware") or prefix == "hardware":
                for k, v in obj.items():
                    if isinstance(v, str) and "gpus_csv" in k:
                        rec.gpu_groups.extend(parse_gpus_csv(f"{prefix}.{k}", v))
                host = parse_host_hardware(prefix, obj)
                if host is not None:
                    rec.host_hardware.append(host)

            if "hardware" in obj and isinstance(obj["hardware"], str) and obj["hardware"].strip():
                rec.hardware_notes.append(obj["hardware"].strip())

            # Direct toolchain keys on this object (preserving exact scope path)
            direct_tools = _extract_direct_tool_map(obj)
            for tool, (fkey, val) in direct_tools.items():
                add_toolchain(tool, f"{prefix}.{fkey}" if prefix else fkey, val)

            # Hardware nested nvcc_version counts as inherited for this object's scope
            hw_blk = obj.get("hardware")
            hw_tools = _extract_direct_tool_map(hw_blk) if isinstance(hw_blk, dict) else {}
            current_inherited = inherited_tools | frozenset(direct_tools.keys()) | frozenset(hw_tools.keys())

            for k, v in obj.items():
                kl = k.lower()
                child = f"{prefix}.{k}" if prefix else k
                if isinstance(v, str) and v.strip():
                    val = v.strip()
                    if kl == "nvcc_flags":
                        for m in re.finditer(r"-arch=(sm_[0-9a-zA-Z_]+)", val):
                            nvcc_arches_set.add(m.group(1))
                    elif kl == "arch" and prefix.endswith(".compile"):
                        nvcc_arches_set.add(val)
                    elif kl == "forcing_mode":
                        extra = ""
                        fst = obj.get("forcing_self_test")
                        if isinstance(fst, dict) and "max_rel_err" in fst:
                            extra = f" (self_test max_rel_err={fst['max_rel_err']})"
                        entry = f"{prefix or 'root'}: {val}{extra}"
                        if entry not in forcing_seen:
                            forcing_seen.add(entry)
                            rec.forcing_modes.append(entry)
                    elif kl in ("notes", "note", "forcing_note") and any(
                        tok in val.lower() for tok in ("fatal", "fail", "crash", "oom", "pre_fix", "not defined", "exceeds cfl")
                    ):
                        note_entry = f"{child}: {val}"
                        if note_entry not in err_notes_seen:
                            err_notes_seen.add(note_entry)
                            rec.verbatim_error_notes.append(note_entry)

                # Explicit per-block domain library version check (recorded vs. <UNRECORDED>)
                if kl == "exllamav3" and isinstance(v, dict):
                    ver = v.get("version")
                    if not (isinstance(ver, str) and ver.strip()):
                        add_toolchain("exllamav3", child, UNRECORDED)

                # Detect PyTorch or Triton blocks present without any recorded version in scope
                if kl in ("pytorch", "triton") and isinstance(v, (list, dict)) and kl not in current_inherited:
                    if kl not in _collect_subtree_tools(v):
                        add_toolchain(kl, child, UNRECORDED)

            # Repeat count checks
            if default_reps > 0:
                if "reps" in obj and isinstance(obj["reps"], int) and obj["reps"] != default_reps:
                    key = (prefix or "root", row_label(obj), "reps", obj["reps"])
                    if key not in rep_seen:
                        rep_seen.add(key)
                        rec.repeat_anomalies.append(
                            RepeatAnomaly(
                                path=prefix or "root",
                                label=row_label(obj),
                                field="reps",
                                observed=obj["reps"],
                                expected=default_reps,
                            )
                        )
                for sk in ("gpu_ms_samples", "wall_ms_samples"):
                    sval = obj.get(sk)
                    if isinstance(sval, list) and len(sval) != default_reps:
                        key = (prefix or "root", row_label(obj), sk, len(sval))
                        if key not in rep_seen:
                            rep_seen.add(key)
                            rec.repeat_anomalies.append(
                                RepeatAnomaly(
                                    path=prefix or "root",
                                    label=row_label(obj),
                                    field=sk,
                                    observed=len(sval),
                                    expected=default_reps,
                                )
                            )
                for tk in ("loop_gpu_ms", "exec_ms", "gpu_busy_ms"):
                    tval = obj.get(tk)
                    if isinstance(tval, dict) and isinstance(tval.get("samples"), list):
                        n_s = len(tval["samples"])
                        if n_s != default_reps:
                            key = (prefix or "root", row_label(obj), f"{tk}.samples", n_s)
                            if key not in rep_seen:
                                rep_seen.add(key)
                                rec.repeat_anomalies.append(
                                    RepeatAnomaly(
                                        path=prefix or "root",
                                        label=row_label(obj),
                                        field=f"{tk}.samples",
                                        observed=n_s,
                                        expected=default_reps,
                                    )
                                )

            # Non-ok status / error rows
            st = obj.get("status")
            if isinstance(st, str) and st.strip().lower() not in ("ok", "pass", "passed"):
                detail = str(obj.get("error") or obj.get("reason") or obj.get("note") or "")
                skey = (prefix or "root", row_label(obj), st.strip(), detail)
                if skey not in status_seen:
                    status_seen.add(skey)
                    rec.status_anomalies.append(
                        StatusAnomaly(
                            path=prefix or "root",
                            label=row_label(obj),
                            status=st.strip(),
                            detail=detail,
                        )
                    )

            for k, v in obj.items():
                if isinstance(v, (dict, list)):
                    walk(v, f"{prefix}.{k}" if prefix else k, current_inherited)
        elif isinstance(obj, list):
            # If sibling dict items in a list have mixed toolchain recording (some record a tool
            # version and others omit it without an inherited parent value), mark the omitting items
            # explicitly as <UNRECORDED> so one run's version is never projected onto another.
            dict_items = [(idx, item) for idx, item in enumerate(obj) if isinstance(item, dict)]
            sibling_tools: set[str] = set()
            item_tools: dict[int, set[str]] = {}
            for idx, item in dict_items:
                found = _collect_subtree_tools(item)
                item_tools[idx] = found
                sibling_tools |= found
            for idx, item in dict_items:
                item_path = f"{prefix}[{idx}]"
                for tool in sorted(sibling_tools - inherited_tools):
                    if tool not in item_tools[idx]:
                        add_toolchain(tool, item_path, UNRECORDED)

            for idx, item in enumerate(obj):
                if isinstance(item, (dict, list)):
                    walk(item, f"{prefix}[{idx}]", inherited_tools)

    walk(doc)
    rec.nvcc_arches = sorted(nvcc_arches_set)
    return rec


def json_diff_paths(a: Any, b: Any, prefix: str = "") -> tuple[list[str], list[str], list[str]]:
    """Return (added_in_b, removed_from_a, changed_values) dotted key paths."""
    added: list[str] = []
    removed: list[str] = []
    changed: list[str] = []
    if type(a) is not type(b):
        changed.append(prefix or "root")
        return added, removed, changed
    if isinstance(a, dict):
        ak, bk = set(a.keys()), set(b.keys())
        for k in sorted(bk - ak):
            added.append(f"{prefix}.{k}" if prefix else k)
        for k in sorted(ak - bk):
            removed.append(f"{prefix}.{k}" if prefix else k)
        for k in sorted(ak & bk):
            sub_a, sub_r, sub_c = json_diff_paths(a[k], b[k], f"{prefix}.{k}" if prefix else k)
            added.extend(sub_a)
            removed.extend(sub_r)
            changed.extend(sub_c)
    elif isinstance(a, list):
        if len(a) != len(b):
            changed.append(f"{prefix} (len {len(a)} vs {len(b)})")
        else:
            for idx, (ia, ib) in enumerate(zip(a, b)):
                sub_a, sub_r, sub_c = json_diff_paths(ia, ib, f"{prefix}[{idx}]")
                added.extend(sub_a)
                removed.extend(sub_r)
                changed.extend(sub_c)
    else:
        if a != b:
            changed.append(prefix or "root")
    return added, removed, changed


def norm_token(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def find_mirror_candidate(
    receipt: Path,
    mirror_files: list[Path],
    mirror_shas: dict[Path, str] | None = None,
) -> Path | None:
    # 1. Exact basename match
    exact = [m for m in mirror_files if m.name == receipt.name]
    if len(exact) == 1:
        return exact[0]

    # 2. Normalized stem suffix match disambiguated by ancestor path tokens (run-id + workload)
    r_stem = norm_token(receipt.stem)
    candidates = [m for m in mirror_files if norm_token(m.stem).endswith(r_stem)]
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        r_parent_norm = norm_token(receipt.parent.name)
        workload_tokens = [
            tok
            for part in receipt.parts[-5:-1]
            for tok in re.split(r"[^a-z0-9]+", part.lower())
            if len(tok) >= 4 and tok not in ("runs", "receipts", "data", "proof", "demos", "simulations", "inference")
        ]
        scored = []
        for m in candidates:
            m_norm = norm_token(str(m))
            parent_hit = 1 if (r_parent_norm and r_parent_norm in m_norm) else 0
            tok_hits = sum(1 for tok in set(workload_tokens) if tok in m_norm)
            scored.append((parent_hit, tok_hits, m))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        top_score = (scored[0][0], scored[0][1])
        top = [m for ph, th, m in scored if (ph, th) == top_score]
        if len(top) == 1 and (top_score[0] > 0 or top_score[1] > 0):
            return top[0]

    # 3. Exact SHA-256 fallback (handles renamed byte-identical mirrors)
    if mirror_shas is not None:
        r_sha = sha256_file(receipt)
        sha_matches = [m for m, s in mirror_shas.items() if s == r_sha]
        if len(sha_matches) == 1:
            return sha_matches[0]
        if len(sha_matches) > 1:
            r_tokens = {
                tok
                for part in receipt.parts[-4:-1]
                for tok in re.split(r"[^a-z0-9]+", part.lower())
                if len(tok) >= 4 and tok not in ("runs", "receipts", "data", "proof", "demos")
            }
            ranked = sorted(
                sha_matches,
                key=lambda m: sum(1 for t in r_tokens if t in norm_token(str(m))),
                reverse=True,
            )
            return ranked[0]
    return None


def compare_pair(src: Path, mirror: Path | None, *, base_dir: Path | None = None, mirror_base: Path | None = None) -> MirrorComparison:
    src_disp = str(src.relative_to(base_dir)) if base_dir and src.is_relative_to(base_dir) else str(src)
    src_sha = sha256_file(src)
    if mirror is None or not mirror.is_file():
        return MirrorComparison(receipt=src_disp, mirror=None, status="missing", receipt_sha256=src_sha)
    mir_disp = str(mirror.relative_to(mirror_base)) if mirror_base and mirror.is_relative_to(mirror_base) else str(mirror)
    mir_sha = sha256_file(mirror)
    if src_sha == mir_sha:
        return MirrorComparison(
            receipt=src_disp,
            mirror=mir_disp,
            status="exact_match",
            receipt_sha256=src_sha,
            mirror_sha256=mir_sha,
        )
    a_doc = json.loads(src.read_text(encoding="utf-8"))
    b_doc = json.loads(mirror.read_text(encoding="utf-8"))
    added, removed, changed = json_diff_paths(a_doc, b_doc)
    return MirrorComparison(
        receipt=src_disp,
        mirror=mir_disp,
        status="json_diff",
        receipt_sha256=src_sha,
        mirror_sha256=mir_sha,
        added_paths=added,
        removed_paths=removed,
        changed_paths=changed,
    )


def discover_receipts(inputs: list[Path]) -> list[Path]:
    found: list[Path] = []
    for p in inputs:
        if not p.exists():
            raise FileNotFoundError(f"receipt path does not exist: {p}")
        if p.is_file():
            found.append(p.resolve())
        elif p.is_dir():
            for child in sorted(p.rglob("*.json")):
                if child.is_file() and "__pycache__" not in child.parts:
                    found.append(child.resolve())
    unique = sorted(set(found))
    if not unique:
        raise FileNotFoundError("no .json receipt files found under supplied --receipts paths")
    return unique


def render_markdown(receipts: list[ReceiptProvenance], mirrors: list[MirrorComparison], default_reps: int) -> str:
    lines: list[str] = []
    lines.append("# Receipt Provenance & Forensic Audit Ledger")
    lines.append("")
    lines.append(f"- **Receipts audited:** {len(receipts)}")
    lines.append(f"- **Expected default repeats:** {default_reps}")
    lines.append("")

    lines.append("## 1. Toolchain & Release Provenance (Scoped; Recorded vs. `<UNRECORDED>`)")
    lines.append("")
    lines.append("| Receipt | Release / Version | `nvcc` (Arches) | PyTorch | Triton | Container | Domain Libs |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for r in receipts:
        rel_ver = r.tool_release if r.tool_release == r.tool_version else f"{r.tool_release} / {r.tool_version}"
        nvcc_s = r.summary_for("nvcc")
        if r.nvcc_arches:
            nvcc_s = f"{nvcc_s} ({', '.join(r.nvcc_arches)})"
        pt_s = r.summary_for("pytorch")
        tr_s = r.summary_for("triton")
        ct_s = r.summary_for("container_image")
        extra_tools = sorted({e.tool for e in r.toolchain_entries} - {"nvcc", "pytorch", "triton", "container_image"})
        libs = "; ".join(f"{t}={r.summary_for(t)}" for t in extra_tools) if extra_tools else "—"
        lines.append(f"| `{r.path}` | `{rel_ver}` | `{nvcc_s}` | `{pt_s}` | `{tr_s}` | `{ct_s}` | `{libs}` |")
    lines.append("")

    lines.append("## 2. Hardware Inventory & Exact SI/IEC Capacities")
    lines.append("")
    has_hw = False
    for r in receipts:
        for g in r.gpu_groups:
            has_hw = True
            cap = (
                f"{g.per_gpu_mib} MiB/GPU ({g.per_gpu_gib:.2f} GiB / {g.per_gpu_gb:.2f} GB; "
                f"total {g.total_tib:.2f} TiB / {g.total_tb:.2f} TB)"
                if g.per_gpu_mib is not None
                else UNRECORDED
            )
            lines.append(
                f"- `{r.path}` (`{g.source_key}`): **{g.count}× {g.name}** · {cap} · "
                f"CC `{g.compute_cap}` · driver `{g.driver_version}` · max SM `{g.max_sm_clock}` · "
                f"max mem `{g.max_mem_clock}` · power limit `{g.power_limit}`"
            )
        for h in r.host_hardware:
            has_hw = True
            cap = f"{h.mem_gib:.2f} GiB / {h.mem_gb:.2f} GB" if h.mem_gib is not None else UNRECORDED
            lines.append(
                f"- `{r.path}` (`{h.source_key}`): **{h.cpu_brand}** · {cap} · "
                f"CPUs `{h.logical_cpus}` · GPU cores `{h.gpu_cores}` · API `{h.graphics_api}` · OS `{h.os_name}`"
            )
        if not r.gpu_groups and not r.host_hardware and r.hardware_notes:
            has_hw = True
            for note in r.hardware_notes:
                lines.append(f"- `{r.path}` (freeform): {note}")
    if not has_hw:
        lines.append("- *(none found)*")
    lines.append("")

    lines.append("## 3. Forcing / Provenance Modes")
    lines.append("")
    forcing_rows = [(r.path, fm) for r in receipts for fm in r.forcing_modes]
    if forcing_rows:
        for rpath, fm in forcing_rows:
            lines.append(f"- `{rpath}` → `{fm}`")
    else:
        lines.append("- *(none recorded)*")
    lines.append("")

    lines.append(f"## 4. Non-Default Repeat Counts (`!= {default_reps}`)")
    lines.append("")
    rep_rows = [(r.path, a) for r in receipts for a in r.repeat_anomalies]
    if rep_rows:
        for rpath, a in rep_rows:
            lines.append(f"- `{rpath}` `{a.path}` ({a.label}): `{a.field} = {a.observed}` (expected {a.expected})")
    else:
        lines.append(f"- *(all recorded repeat counts equal {default_reps})*")
    lines.append("")

    lines.append("## 5. Non-`ok` Status Rows & Verbatim Error Notes")
    lines.append("")
    st_rows = [(r.path, a) for r in receipts for a in r.status_anomalies]
    note_rows = [(r.path, n) for r in receipts for n in r.verbatim_error_notes]
    if not st_rows and not note_rows:
        lines.append("- *(none found)*")
    else:
        for rpath, a in st_rows:
            detail = f" — `{a.detail}`" if a.detail else ""
            lines.append(f"- `{rpath}` `{a.path}` ({a.label}): status=`{a.status}`{detail}")
        for rpath, n in note_rows:
            lines.append(f"- `{rpath}` note: `{n}`")
    lines.append("")

    if mirrors:
        lines.append("## 6. Mirror Receipt SHA-256 Parity")
        lines.append("")
        for m in mirrors:
            if m.status == "exact_match":
                lines.append(f"- `MATCH` `{m.receipt}` == `{m.mirror}` (`{m.receipt_sha256[:12]}`)")
            elif m.status == "missing":
                lines.append(f"- `MISSING` `{m.receipt}` (no matching mirror found)")
            else:
                parts = []
                if m.added_paths:
                    parts.append(f"added_in_mirror={m.added_paths[:5]}")
                if m.removed_paths:
                    parts.append(f"only_in_receipt={m.removed_paths[:5]}")
                if m.changed_paths:
                    parts.append(f"changed={m.changed_paths[:5]}")
                summary = "; ".join(parts) if parts else "diff"
                lines.append(f"- `DIFF` `{m.receipt}` vs `{m.mirror}` ({summary})")
        lines.append("")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--receipts",
        nargs="+",
        type=Path,
        required=True,
        help="One or more receipt JSON files or directories (searched recursively for *.json).",
    )
    ap.add_argument(
        "--base-dir",
        type=Path,
        default=None,
        help="Optional root directory for concise relative paths in output.",
    )
    ap.add_argument(
        "--mirror-dir",
        type=Path,
        default=None,
        help="Optional companion directory (e.g., demos/ or dataset raw/) to check SHA-256 parity.",
    )
    ap.add_argument(
        "--pair",
        action="append",
        default=[],
        help="Explicit receipt:mirror file pair for SHA-256/JSON diff (repeatable).",
    )
    ap.add_argument(
        "--default-reps",
        type=int,
        default=3,
        help="Expected repeat count; entries with different reps/sample counts are flagged (0 disables).",
    )
    ap.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional file path to write output instead of stdout.",
    )
    args = ap.parse_args(argv)

    base_dir = args.base_dir.resolve() if args.base_dir else None
    try:
        receipt_files = discover_receipts(args.receipts)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.mirror_dir is not None and not args.mirror_dir.is_dir():
        print(f"error: --mirror-dir does not exist or is not a directory: {args.mirror_dir}", file=sys.stderr)
        return 2

    provenance_rows: list[ReceiptProvenance] = []
    for rf in receipt_files:
        try:
            provenance_rows.append(audit_receipt(rf, default_reps=args.default_reps, base_dir=base_dir))
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    mirror_results: list[MirrorComparison] = []
    if args.pair:
        for spec in args.pair:
            if ":" not in spec:
                print(f"error: --pair must be SRC:MIRROR, got: {spec!r}", file=sys.stderr)
                return 2
            src_s, mir_s = spec.split(":", 1)
            src_p, mir_p = Path(src_s).resolve(), Path(mir_s).resolve()
            if not src_p.is_file():
                print(f"error: --pair source file not found: {src_p}", file=sys.stderr)
                return 2
            mirror_results.append(compare_pair(src_p, mir_p if mir_p.is_file() else None, base_dir=base_dir))
    elif args.mirror_dir is not None:
        mirror_base = args.mirror_dir.resolve()
        mirror_files = sorted(p.resolve() for p in mirror_base.rglob("*.json") if p.is_file())
        mirror_shas = {m: sha256_file(m) for m in mirror_files}
        for rf in receipt_files:
            cand = find_mirror_candidate(rf, mirror_files, mirror_shas=mirror_shas)
            mirror_results.append(compare_pair(rf, cand, base_dir=base_dir, mirror_base=mirror_base))

    if args.format == "json":
        payload = {
            "default_reps": args.default_reps,
            "receipts": [asdict(r) for r in provenance_rows],
            "mirrors": [asdict(m) for m in mirror_results],
        }
        rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    else:
        rendered = render_markdown(provenance_rows, mirror_results, args.default_reps)

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
