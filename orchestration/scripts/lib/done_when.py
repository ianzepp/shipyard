"""Shared mechanical Done-when scrubber for triage and rejection review."""
from __future__ import annotations

import re

DONE_WHEN_HEAD_RE = re.compile(
    r"^\s*(?:#{1,6}\s+done[- ]when\b|(?:[-*+]\s+)?\*\*done[- ]when:?\*\*:?\s*$|done[- ]when:\s*$)",
    re.I,
)
SECTION_END_RE = re.compile(
    r"^\s*(?:#{1,6}\s+\S|(?:[-*+]\s+)?\*\*[A-Z][^*\n]{1,48}:?\*\*:?\s*$|[-*_]{3,}\s*$|<!--\s*/plan\s*-->)"
)
BULLET_PREFIX_RE = re.compile(r"^(\s*(?:[-*+]\s+(?:\[[ xX]\]\s+)?|\d+\.\s+))(.*)$")
FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
MIN_SCRUB_LEN = 12


def _norm_done_when_text(text: str) -> str:
    s = (text or "").strip()
    m = BULLET_PREFIX_RE.match(s)
    if m:
        s = m.group(2).strip()
    return re.sub(r"\s+", " ", s)


def _md_code(text: str) -> str:
    """Wrap inline Markdown code safely even when `text` itself contains backticks."""
    s = re.sub(r"\s+", " ", (text or "")).strip()
    runs = re.findall(r"`+", s)
    fence = "`" * (max((len(r) for r in runs), default=0) + 1)
    if s.startswith("`") or s.endswith("`") or (s.startswith(" ") and s.endswith(" ")):
        return f"{fence} {s} {fence}"
    return f"{fence}{s}{fence}"


def format_scrub_audit_lines(scrubbed: list[dict], routed_to_plan: bool = False) -> list[str]:
    lines = ["", "**Updated `Done when` (removed unexecutable agent-lane requirement(s)):**"]
    for s in scrubbed:
        reason = re.sub(r"\s+", " ", (s.get("reason") or "")).strip()
        if s["action"] == "removed":
            lines.append(f"- Removed: {_md_code(s['old'])} — {reason}")
        else:
            lines.append(f"- Rewrote: {_md_code(s['old'])} → {_md_code(s['new'])} — {reason}")
    if routed_to_plan:
        lines.append("- All `Done when` items were removed; routed to `status:plan` to author legal in-lane acceptance criteria.")
    return lines


def scrub_illegal_done_when(body: str, items: list[dict]) -> tuple[str, list[dict], bool]:
    """Remove (or strip the illegal clause from) unexecutable Done-when lines inside the issue body.

    Strictly scoped to lines inside `Done when` section(s) (including inside `<!-- plan -->`).
    Preserves original newline style (CRLF vs LF), drops indented continuation/sub-bullet lines
    under a removed bullet, respects both backtick and tilde CommonMark fenced code blocks,
    and never mutates code blocks outside `Done when`.

    Returns `(updated_body, applied_entries, done_when_emptied)`.
    """
    if not body or not items:
        return body, [], False

    targets: list[dict] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        norm = _norm_done_when_text(raw.get("line") or "")
        if len(norm) < MIN_SCRUB_LEN:
            continue
        repl_raw = (raw.get("replacement") or "").strip()
        repl_m = BULLET_PREFIX_RE.match(repl_raw)
        repl_text = repl_m.group(2).strip() if repl_m else repl_raw
        repl_text = re.sub(r"\s+", " ", repl_text).strip()
        targets.append({
            "norm": norm,
            "raw_stripped": (raw.get("line") or "").strip(),
            "reason": re.sub(r"\s+", " ", (raw.get("reason") or "prohibited in agent lane")).strip(),
            "replacement": repl_text,
        })
    if not targets:
        return body, [], False

    eol = "\r\n" if "\r\n" in body else "\n"
    lines = body.splitlines()
    out_lines: list[str] = []
    applied: list[dict] = []
    in_done_when = False
    fence_char: str | None = None
    fence_len = 0
    skip_indent_gt: int | None = None
    removed_prev = False
    section_has_remaining: list[bool] = []

    for line in lines:
        stripped = line.strip()
        if fence_char is not None:
            if re.match(rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_len},}}\s*$", line):
                fence_char = None
                fence_len = 0
            if in_done_when and section_has_remaining:
                section_has_remaining[-1] = True
            out_lines.append(line)
            removed_prev = False
            continue
        fm = FENCE_OPEN_RE.match(line)
        if fm and not (fm.group(1).startswith("`") and "`" in fm.group(2)):
            skip_indent_gt = None
            fence_char = fm.group(1)[0]
            fence_len = len(fm.group(1))
            if in_done_when and section_has_remaining:
                section_has_remaining[-1] = True
            out_lines.append(line)
            removed_prev = False
            continue
        if DONE_WHEN_HEAD_RE.match(line):
            in_done_when = True
            skip_indent_gt = None
            section_has_remaining.append(False)
            out_lines.append(line)
            removed_prev = False
            continue
        if in_done_when and SECTION_END_RE.match(line):
            in_done_when = False
            skip_indent_gt = None
            out_lines.append(line)
            removed_prev = False
            continue

        if in_done_when:
            if skip_indent_gt is not None:
                if stripped and (len(line) - len(line.lstrip(" \t"))) > skip_indent_gt:
                    continue
                skip_indent_gt = None

            if not stripped:
                if removed_prev and out_lines and not out_lines[-1].strip():
                    continue
                out_lines.append(line)
                continue

            line_norm = _norm_done_when_text(line)
            hit = None
            for t in targets:
                if stripped == t["raw_stripped"] or (line_norm and line_norm == t["norm"]):
                    hit = t
                    break
            if hit is not None:
                if hit["replacement"]:
                    bm = BULLET_PREFIX_RE.match(line)
                    prefix = bm.group(1) if bm else "- "
                    new_line = f"{prefix}{hit['replacement']}"
                    if new_line.strip() == stripped:
                        section_has_remaining[-1] = True
                        out_lines.append(line)
                        removed_prev = False
                        continue
                    section_has_remaining[-1] = True
                    out_lines.append(new_line)
                    applied.append({
                        "action": "rewrote",
                        "old": stripped,
                        "new": new_line.strip(),
                        "reason": hit["reason"],
                    })
                    removed_prev = False
                else:
                    skip_indent_gt = len(line) - len(line.lstrip(" \t"))
                    applied.append({
                        "action": "removed",
                        "old": stripped,
                        "new": "",
                        "reason": hit["reason"],
                    })
                    removed_prev = True
                continue

            section_has_remaining[-1] = True
            removed_prev = False

        out_lines.append(line)

    if not applied:
        return body, [], False

    updated = eol.join(out_lines)
    if body.endswith(("\n", "\r\n")):
        updated += eol
    emptied = bool(section_has_remaining) and not any(section_has_remaining)
    return updated, applied, emptied
