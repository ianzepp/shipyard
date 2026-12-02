#!/usr/bin/env python3
"""Validate and render structured visual reports using Shipyard reporting themes.

Zero-dependency Python 3 CLI that separates grounded report statistics (JSON spec)
from pluggable visual themes (HTML5 + CSS + print/PDF rules), with optional
headless Chrome/Chromium export to PNG or PDF for visual inspection and sharing.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from themes import DEFAULT_THEME, get_theme, list_themes  # noqa: E402

SUPPORTED_BLOCKS = frozenset(
    {
        "kpi_strip",
        "stacked_bar",
        "comparison_table",
        "callout",
        "range_shifts",
        "receipts",
        "bar_list",
        "notes",
        "code_block",
        "code_compare",
    }
)

VALID_COLUMNS = frozenset({"left", "right", "full", "auto"})

PLACEHOLDER_RE = re.compile(
    r"\b(?:TODO|TBD|FIXME|LOREM IPSUM|PLACEHOLDER)\b|\bXX+(?:\.\d+)?%",
    re.IGNORECASE,
)

CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _scan_placeholders(node: Any, path: str, warnings: list[str]) -> None:
    if isinstance(node, str):
        match = PLACEHOLDER_RE.search(node)
        if match:
            warnings.append(f"{path}: contains placeholder token '{match.group(0)}'")
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            _scan_placeholders(item, f"{path}[{idx}]", warnings)
    elif isinstance(node, dict):
        for key, val in node.items():
            _scan_placeholders(val, f"{path}.{key}" if path else str(key), warnings)


def validate_spec(spec: Any) -> tuple[list[str], list[str]]:
    """Validate a report JSON specification and return (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(spec, dict):
        return (["Top-level report spec must be a JSON object."], warnings)

    title = spec.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append("title: required non-empty string.")

    theme_id = spec.get("theme")
    if theme_id is not None:
        if not isinstance(theme_id, str) or not theme_id.strip():
            errors.append("theme: must be a non-empty string when specified.")
        else:
            try:
                get_theme(theme_id)
            except KeyError as exc:
                errors.append(f"theme: {exc}")

    hero = spec.get("hero_kpi")
    if hero is not None:
        if not isinstance(hero, dict):
            errors.append("hero_kpi: must be an object with 'value' and 'label'.")
        elif hero.get("value") is None or not str(hero.get("value")).strip():
            errors.append("hero_kpi.value: required non-empty string.")

    sections = spec.get("sections")
    if not isinstance(sections, list) or not sections:
        errors.append("sections: required non-empty list of section objects.")
        return (errors, warnings)

    for s_idx, section in enumerate(sections):
        s_path = f"sections[{s_idx}]"
        if not isinstance(section, dict):
            errors.append(f"{s_path}: must be an object.")
            continue

        s_title = section.get("title")
        if not isinstance(s_title, str) or not s_title.strip():
            errors.append(f"{s_path}.title: required non-empty string.")

        col = section.get("column")
        if col is not None and col not in VALID_COLUMNS:
            errors.append(
                f"{s_path}.column: invalid value '{col}' "
                f"(expected one of {', '.join(sorted(VALID_COLUMNS))})."
            )

        blocks = section.get("blocks")
        if not isinstance(blocks, list) or not blocks:
            errors.append(f"{s_path}.blocks: required non-empty list.")
            continue

        for b_idx, block in enumerate(blocks):
            b_path = f"{s_path}.blocks[{b_idx}]"
            if not isinstance(block, dict):
                errors.append(f"{b_path}: must be an object.")
                continue

            btype = block.get("type")
            if btype not in SUPPORTED_BLOCKS:
                errors.append(
                    f"{b_path}.type: unsupported block type '{btype}' "
                    f"(expected one of {', '.join(sorted(SUPPORTED_BLOCKS))})."
                )
                continue

            _validate_block(block, btype, b_path, errors, warnings)

    if not spec.get("footer"):
        warnings.append(
            "footer: omitted; add footer.provenance to document data sources and methodology."
        )

    _scan_placeholders(spec, "", warnings)
    return (errors, warnings)


def _validate_block(
    block: dict[str, Any],
    btype: str,
    b_path: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    if btype == "kpi_strip":
        items = block.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{b_path}.items: required non-empty list.")
            return
        if len(items) > 4:
            warnings.append(f"{b_path}.items: {len(items)} KPIs may crowd a single row (2-4 recommended).")
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"{b_path}.items[{i}]: must be an object.")
                continue
            if item.get("value") is None or not str(item.get("value")).strip():
                errors.append(f"{b_path}.items[{i}].value: required non-empty value.")
            if not str(item.get("label", "")).strip():
                errors.append(f"{b_path}.items[{i}].label: required non-empty label.")

    elif btype == "stacked_bar":
        segments = block.get("segments")
        if not isinstance(segments, list) or not segments:
            errors.append(f"{b_path}.segments: required non-empty list.")
            return
        total = 0.0
        for i, seg in enumerate(segments):
            if not isinstance(seg, dict):
                errors.append(f"{b_path}.segments[{i}]: must be an object.")
                continue
            pct = seg.get("pct")
            if not _is_number(pct) or float(pct) < 0:
                errors.append(f"{b_path}.segments[{i}].pct: required non-negative number.")
                continue
            total += float(pct)
            if not str(seg.get("label", "")).strip():
                errors.append(f"{b_path}.segments[{i}].label: required non-empty label.")
        if total <= 0:
            errors.append(f"{b_path}.segments: total percentage must be > 0.")
        elif abs(total - 100.0) > 0.6:
            warnings.append(
                f"{b_path}.segments: percentages sum to {total:.2f}% (expected ~100%); "
                "bar widths will be normalized."
            )

    elif btype == "comparison_table":
        columns = block.get("columns")
        rows = block.get("rows")
        if not isinstance(columns, list) or len(columns) < 2:
            errors.append(f"{b_path}.columns: required list of at least 2 column headers.")
            return
        if not isinstance(rows, list) or not rows:
            errors.append(f"{b_path}.rows: required non-empty list.")
            return
        expected_vals = len(columns) - 1
        for i, row in enumerate(rows):
            if not isinstance(row, dict):
                errors.append(f"{b_path}.rows[{i}]: must be an object.")
                continue
            vals = row.get("values")
            if not isinstance(vals, list) or len(vals) != expected_vals:
                errors.append(
                    f"{b_path}.rows[{i}].values: expected {expected_vals} values "
                    f"to match {len(columns)} columns."
                )

    elif btype == "range_shifts":
        items = block.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{b_path}.items: required non-empty list.")
            return
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"{b_path}.items[{i}]: must be an object.")
                continue
            if not str(item.get("label", "")).strip():
                errors.append(f"{b_path}.items[{i}].label: required non-empty label.")
            if not _is_number(item.get("from")) or not _is_number(item.get("to")):
                errors.append(f"{b_path}.items[{i}]: numeric 'from' and 'to' are required.")
            lo = item.get("min")
            hi = item.get("max")
            if lo is not None and not _is_number(lo):
                errors.append(f"{b_path}.items[{i}].min: must be numeric.")
            if hi is not None and not _is_number(hi):
                errors.append(f"{b_path}.items[{i}].max: must be numeric.")
            if _is_number(lo) and _is_number(hi) and float(hi) <= float(lo):
                errors.append(f"{b_path}.items[{i}]: 'max' must be greater than 'min'.")

    elif btype == "receipts":
        items = block.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{b_path}.items: required non-empty list.")
            return
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"{b_path}.items[{i}]: must be an object.")
                continue
            if not str(item.get("ref", "")).strip():
                errors.append(f"{b_path}.items[{i}].ref: required non-empty reference.")
            if not str(item.get("text", "")).strip():
                errors.append(f"{b_path}.items[{i}].text: required non-empty finding text.")

    elif btype == "callout":
        if not str(block.get("lead", "")).strip() and not str(block.get("body", "")).strip():
            errors.append(f"{b_path}: callout requires 'lead' or 'body'.")

    elif btype == "bar_list":
        items = block.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{b_path}.items: required non-empty list.")
            return
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"{b_path}.items[{i}]: must be an object.")
                continue
            if not _is_number(item.get("value")) or float(item["value"]) < 0:
                errors.append(f"{b_path}.items[{i}].value: required non-negative number.")

    elif btype == "notes":
        items = block.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{b_path}.items: required non-empty list of strings.")

    elif btype == "code_block":
        code = block.get("code")
        if not isinstance(code, str) or not code.strip():
            errors.append(f"{b_path}.code: required non-empty code string.")
        hl = block.get("highlight_lines")
        if hl is not None and (
            not isinstance(hl, list)
            or any(not isinstance(x, int) or isinstance(x, bool) or x < 1 for x in hl)
        ):
            errors.append(f"{b_path}.highlight_lines: must be a list of positive 1-based line integers.")

    elif btype == "code_compare":
        layout = block.get("layout")
        if layout is not None and layout not in ("split", "stack"):
            errors.append(f"{b_path}.layout: invalid value '{layout}' (expected 'split' or 'stack').")
        for side in ("left", "right"):
            pane = block.get(side)
            if not isinstance(pane, dict):
                errors.append(f"{b_path}.{side}: required pane object with 'label' and 'code'.")
                continue
            if not str(pane.get("label") or pane.get("title") or "").strip():
                errors.append(f"{b_path}.{side}.label: required non-empty label.")
            if not isinstance(pane.get("code"), str) or not pane["code"].strip():
                errors.append(f"{b_path}.{side}.code: required non-empty code string.")


def find_chrome_binary() -> str | None:
    """Locate an installed Chrome/Chromium binary for optional PNG/PDF export."""
    for candidate in CHROME_CANDIDATES:
        if "/" in candidate:
            if Path(candidate).is_file():
                return candidate
        else:
            found = shutil.which(candidate)
            if found:
                return found
    return None


def export_with_chrome(
    html_path: Path,
    *,
    png_path: Path | None = None,
    pdf_path: Path | None = None,
    width: int = 1360,
    height: int = 880,
    scale: float = 2.0,
) -> list[str]:
    """Export rendered HTML to PNG and/or PDF via headless Chrome/Chromium."""
    chrome = find_chrome_binary()
    if chrome is None:
        raise RuntimeError(
            "Headless export requires Chrome or Chromium, but no binary was found. "
            "Open the generated HTML in a browser or install Chrome/Chromium."
        )

    url = html_path.resolve().as_uri()
    written: list[str] = []

    if png_path is not None:
        png_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--window-size={width},{height}",
            f"--force-device-scale-factor={scale:g}",
            f"--screenshot={png_path.resolve()}",
            url,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0 or not png_path.exists():
            raise RuntimeError(
                f"Chrome PNG export failed (exit {result.returncode}): {result.stderr.strip()}"
            )
        written.append(str(png_path))

    if pdf_path is not None:
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path.resolve()}",
            url,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0 or not pdf_path.exists():
            raise RuntimeError(
                f"Chrome PDF export failed (exit {result.returncode}): {result.stderr.strip()}"
            )
        written.append(str(pdf_path))

    return written


def starter_spec() -> dict[str, Any]:
    """Return a minimal, valid starter JSON spec demonstrating all primary blocks."""
    return {
        "theme": DEFAULT_THEME,
        "title": "Q4 ENGINEERING AUDIT // SERVICE A VS SERVICE B",
        "meta": [
            "2026-10-01 .. 2026-11-30",
            {"value": "142", "label": "PRS MERGED"},
            {"value": "18,420", "label": "CI RUNS"},
            {"value": "0", "label": "SEV-1 INCIDENTS"},
        ],
        "hero_kpi": {
            "value": "41.2%",
            "label": "CI MINUTES RECLAIMED",
            "tone": "alert",
        },
        "sections": [
            {
                "number": "01",
                "title": "PIPELINE EFFICIENCY & RELIABILITY",
                "tag": "PRODUCTION BRANCHES ONLY",
                "column": "left",
                "blocks": [
                    {
                        "type": "kpi_strip",
                        "items": [
                            {
                                "value": "94.6%",
                                "label": "First-pass CI green rate",
                                "detail": "(1,342 / 1,419)",
                                "tone": "positive",
                            },
                            {
                                "value": "11.4m",
                                "label": "Median PR merge latency",
                                "detail": "(Baseline: 19.8m)",
                                "tone": "neutral",
                            },
                            {
                                "value": "3.1%",
                                "label": "Flaky retry share",
                                "detail": "(44 retries)",
                                "tone": "alert",
                            },
                        ],
                    },
                    {
                        "type": "stacked_bar",
                        "title": "CI RUN OUTCOME BREAKDOWN (1,419 RUNS)",
                        "callout": "94.6% CLEAN PASS",
                        "segments": [
                            {"label": "Clean Pass", "pct": 94.6, "tone": "ink"},
                            {"label": "Flaky Retry", "pct": 3.1, "tone": "alert"},
                            {"label": "Infra Error", "pct": 1.4, "tone": "muted"},
                            {"label": "True Failure", "pct": 0.9, "tone": "neutral"},
                        ],
                    },
                    {
                        "type": "comparison_table",
                        "columns": ["Metric (60d, deduped)", "Before", "After"],
                        "rows": [
                            {
                                "label": "Median build duration",
                                "values": [
                                    {"text": "19m 48s", "tone": "bold"},
                                    {"text": "11m 24s", "tone": "positive"},
                                ],
                            },
                            {
                                "label": "Flaky test retries",
                                "values": [
                                    {"text": "182 (12.8%)", "tone": "alert"},
                                    {"text": "44 (3.1%)", "tone": "positive"},
                                ],
                            },
                        ],
                    },
                    {
                        "type": "callout",
                        "tone": "alert",
                        "lead": "WORST REGRESSION WINDOW (NOV 12)",
                        "body": "Cache key collision triggered 29 cold Rust rebuilds (4.6h runner time).",
                        "quote": "Lockfile hash was excluded from the sccache prefix.",
                    },
                ],
            },
            {
                "number": "02",
                "title": "THROUGHPUT & LATENCY SHIFTS",
                "tag": "SAME 8-CORE RUNNERS",
                "column": "right",
                "blocks": [
                    {
                        "type": "range_shifts",
                        "items": [
                            {
                                "label": "Unit suite throughput (tests/s)",
                                "from": 42.0,
                                "to": 71.5,
                                "min": 0.0,
                                "max": 85.0,
                                "from_label": "v1 42.0",
                                "to_label": "v2 71.5",
                                "delta": "+70%",
                            },
                            {
                                "label": "P95 API latency (lower = faster)",
                                "from": 184.0,
                                "to": 118.0,
                                "min": 60.0,
                                "max": 220.0,
                                "from_label": "v1 184 ms",
                                "to_label": "v2 118 ms",
                                "delta": "-36%",
                            },
                        ],
                        "legend": {
                            "from": "v1 baseline (9a1c02e)",
                            "to": "v2 release (4d8f71b)",
                            "verified": "CI bench verified",
                        },
                    }
                ],
            },
            {
                "number": "03",
                "title": "VERIFIED COMMIT RECEIPTS",
                "tag": "GIT LOG EVIDENCE",
                "column": "right",
                "blocks": [
                    {
                        "type": "receipts",
                        "items": [
                            {
                                "ref": "9a1c02e -> 4d8f71b",
                                "text": "Included `Cargo.lock` digest in runner cache key, eliminating cold rebuild spikes.",
                            },
                            {
                                "ref": "src/pool.rs:114",
                                "text": "Raised connection checkout timeout guard from **250ms** to **750ms** under burst load.",
                            },
                        ],
                    }
                ],
            },
        ],
        "footer": {
            "provenance": "SOURCE: GITHUB ACTIONS API & GIT LOG // DEDUPED BY RUN_ATTEMPT_ID",
            "stamp": "SHIPYARD REPORT",
        },
    }


def _read_spec(input_arg: str) -> dict[str, Any]:
    if input_arg == "-":
        raw = sys.stdin.read()
    else:
        raw = Path(input_arg).read_text(encoding="utf-8")
    return json.loads(raw)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate and render Shipyard visual reports from structured JSON."
    )
    parser.add_argument("--input", "-i", help="Path to report spec JSON (or '-' for stdin).")
    parser.add_argument("--output", "-o", help="Output path for self-contained HTML report.")
    parser.add_argument(
        "--theme",
        help=f"Visual theme override (default from spec or '{DEFAULT_THEME}').",
    )
    parser.add_argument("--png", help="Optional PNG screenshot output path (requires Chrome/Chromium).")
    parser.add_argument("--pdf", help="Optional PDF output path (requires Chrome/Chromium).")
    parser.add_argument("--width", type=int, help="Viewport width in px for PNG export.")
    parser.add_argument("--height", type=int, help="Viewport height in px for PNG export.")
    parser.add_argument(
        "--scale",
        type=float,
        default=2.0,
        help="Device scale factor for PNG export (default: 2.0).",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate spec JSON and print summary without rendering.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat validation warnings as errors.",
    )
    parser.add_argument(
        "--list-themes",
        action="store_true",
        help="List all registered visual themes and exit.",
    )
    parser.add_argument(
        "--starter-spec",
        action="store_true",
        help="Print a starter JSON report specification to stdout and exit.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_themes:
        for meta in list_themes():
            default_mark = " (default)" if meta["id"] == DEFAULT_THEME else ""
            print(f"{meta['id']}{default_mark} — {meta['name']}: {meta['summary']}")
        return 0

    if args.starter_spec:
        print(json.dumps(starter_spec(), indent=2))
        return 0

    if not args.input:
        parser.error("--input is required unless using --list-themes or --starter-spec.")

    try:
        spec = _read_spec(args.input)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error reading spec: {exc}", file=sys.stderr)
        return 2

    errors, warnings = validate_spec(spec)
    for warn in warnings:
        print(f"WARNING: {warn}", file=sys.stderr)
    for err in errors:
        print(f"ERROR: {err}", file=sys.stderr)

    if errors or (args.strict and warnings):
        return 1

    if args.validate_only:
        print(
            json.dumps(
                {
                    "valid": True,
                    "theme": args.theme or spec.get("theme") or DEFAULT_THEME,
                    "sections": len(spec.get("sections", [])),
                    "warnings": warnings,
                },
                indent=2,
            )
        )
        return 0

    theme_id = args.theme or spec.get("theme") or DEFAULT_THEME
    try:
        theme = get_theme(theme_id)
    except KeyError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    html_doc = theme.render_document(spec)

    if not args.output and not args.png and not args.pdf:
        sys.stdout.write(html_doc)
        return 0

    if args.output:
        html_path = Path(args.output)
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(html_doc, encoding="utf-8")
        print(f"Wrote HTML: {html_path}")
    else:
        # Need a temporary HTML file if only --png or --pdf was requested.
        base = Path(args.png or args.pdf).with_suffix(".html")
        base.parent.mkdir(parents=True, exist_ok=True)
        base.write_text(html_doc, encoding="utf-8")
        html_path = base
        print(f"Wrote HTML: {html_path}")

    if args.png or args.pdf:
        width = args.width or int(theme.THEME_META.get("default_width", 1360))
        height = args.height or int(theme.THEME_META.get("default_height", 880))
        try:
            written = export_with_chrome(
                html_path,
                png_path=Path(args.png) if args.png else None,
                pdf_path=Path(args.pdf) if args.pdf else None,
                width=width,
                height=height,
                scale=args.scale,
            )
            for out in written:
                print(f"Exported: {out}")
        except RuntimeError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 3

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
