"""Audit Broadsheet theme: high-density Swiss technical dossier on graph-paper stock.

Visual DNA:
- Warm archival paper canvas (#f4f2ec) with subtle 22px engineering graph grid
- Full-width obsidian masthead (#141414) crowned with a 3px vermilion rule (#d9381e)
- Razor-sharp 0px-radius white panels framed in 1.5px obsidian ink with black title bars
- Semantic signal restraint: obsidian ink for structure, vermilion (#d9381e) for alerts/waste,
  deep teal (#0e7a6d) exclusively for winning/favorable comparative values
- Tabular monospace metrics, 100% stacked proportional bars, comparative tables,
  open-to-solid square dumbbell shift tracks, receipt chips, and left-ruled callouts
"""

from __future__ import annotations

from typing import Any

from themes.base import SHARED_CODE_CSS, render_code_block, render_code_compare
from themes.formatting import clamp_pct, escape_html, format_inline

THEME_META: dict[str, Any] = {
    "id": "audit-broadsheet",
    "name": "Audit Broadsheet",
    "summary": (
        "High-density Swiss technical dossier on graph-paper stock with obsidian "
        "framing, vermilion accents, tabular KPIs, dumbbell shift tracks, and "
        "verified receipt ledgers."
    ),
    "default_width": 1360,
    "default_height": 880,
}

CSS = r"""
:root {
  --paper: #f4f2ec;
  --grid-line: rgba(20, 20, 20, 0.048);
  --surface: #ffffff;
  --ink: #141414;
  --ink-soft: #262626;
  --muted: #66635c;
  --muted-on-dark: #949494;
  --hairline: #e8e5dd;
  --rule: #d6d3ca;
  --accent: #d9381e;
  --accent-bright: #e34829;
  --accent-on-dark: #dc573a;
  --accent-tint: #fdf1ee;
  --positive: #0e7a6d;
  --positive-tint: #edf7f5;
  --amber: #b86e00;
  --amber-tint: #fdf7eb;
  --chip-bg: #f3f1eb;
  --bar-muted: #939598;
  --bar-paper: #e6e4de;
  --code-bg: #171717;
  --code-fg: #f0eee8;
  --code-head-bg: #222220;
  --code-head-fg: #d6d3ca;
  --code-border: #141414;
  --code-border-positive: #0e7a6d;
  --code-border-alert: #d9381e;
  --code-badge-neutral: #a8a49c;
  --code-badge-positive: #4dd0bd;
  --code-badge-alert: #ff775c;
  --code-badge-amber: #f5b642;
  --code-out-bg: #101010;
  --code-out-fg: #6ee7b7;
  --tok-kw: #ff7a5c;
  --tok-type: #67d4c4;
  --tok-fn: #f3c979;
  --tok-str: #b9e4c9;
  --tok-num: #fca572;
  --tok-attr: #e5b869;
  --tok-cmt: #8a867d;
  --font-sans: 'Inter', 'Helvetica Neue', -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
  --font-mono: 'JetBrains Mono', 'SF Mono', 'IBM Plex Mono', ui-monospace, 'Cascadia Code', Menlo, Monaco, Consolas, monospace;
}

*, *::before, *::after {
  box-sizing: border-box;
}

html, body {
  margin: 0;
  padding: 0;
  background-color: var(--paper);
  color: var(--ink);
  font-family: var(--font-sans);
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}

body {
  background-image:
    linear-gradient(to right, var(--grid-line) 1px, transparent 1px),
    linear-gradient(to bottom, var(--grid-line) 1px, transparent 1px);
  background-size: 22px 22px;
  min-height: 100vh;
}

.sheet {
  max-width: 1320px;
  margin: 0 auto;
  padding: 26px 28px 22px;
}

/* ── Masthead Banner ─────────────────────────────────────────────── */
.masthead {
  background: var(--ink);
  border-top: 3px solid var(--accent);
  color: #ffffff;
  padding: 20px 26px 18px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 24px;
}

.masthead-main {
  min-width: 0;
  flex: 1;
}

.masthead-title {
  margin: 0;
  font-family: var(--font-sans);
  font-size: 27px;
  font-weight: 800;
  letter-spacing: 0.015em;
  line-height: 1.12;
  text-transform: uppercase;
  color: #ffffff;
}

.masthead-title .slash-sep {
  color: rgba(255, 255, 255, 0.72);
  font-weight: 700;
  padding: 0 3px;
}

.masthead-meta {
  margin-top: 9px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 0;
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0.055em;
  text-transform: uppercase;
  color: var(--muted-on-dark);
}

.masthead-meta .meta-item {
  white-space: nowrap;
}

.masthead-meta .meta-val {
  color: #f0f0f0;
  font-weight: 600;
}

.masthead-meta .meta-dot {
  margin: 0 9px;
  color: #5a5a5a;
}

.masthead-hero {
  text-align: right;
  flex-shrink: 0;
  padding-left: 16px;
}

.masthead-hero-value {
  font-family: var(--font-sans);
  font-size: 36px;
  font-weight: 800;
  line-height: 1.0;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--accent-bright);
}

.masthead-hero-value.tone-positive {
  color: #2dd4bf;
}

.masthead-hero-value.tone-neutral {
  color: #ffffff;
}

.masthead-hero-value.tone-amber {
  color: #f59e0b;
}

.masthead-hero-label {
  margin-top: 6px;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.075em;
  text-transform: uppercase;
  color: var(--muted-on-dark);
  white-space: nowrap;
}

/* ── Grid Layout ─────────────────────────────────────────────────── */
.grid-stack {
  margin-top: 18px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.dossier-columns {
  display: grid;
  grid-template-columns: 1.06fr 1fr;
  gap: 18px;
  align-items: stretch;
}

.dossier-col {
  display: flex;
  flex-direction: column;
  gap: 18px;
  min-width: 0;
}

.dossier-col > .panel:last-child {
  flex: 1;
}

/* ── Panel Card ──────────────────────────────────────────────────── */
.panel {
  background: var(--surface);
  border: 1.5px solid var(--ink);
  display: flex;
  flex-direction: column;
  min-width: 0;
  break-inside: avoid;
}

.panel-header {
  background: var(--ink);
  color: #f5f5f5;
  padding: 8px 14px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.panel-title {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: #f5f5f5;
}

.panel-tag {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.075em;
  text-transform: uppercase;
  color: var(--accent-on-dark);
  white-space: nowrap;
}

.panel-tag.tone-neutral {
  color: var(--muted-on-dark);
}

.panel-tag.tone-positive {
  color: #34d399;
}

.panel-body {
  padding: 16px 18px 18px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  flex: 1;
}

/* ── Inline Code ─────────────────────────────────────────────────── */
.inline-code {
  font-family: var(--font-mono);
  font-size: 0.9em;
  background: var(--chip-bg);
  border: 1px solid var(--hairline);
  padding: 1px 4px;
  color: var(--ink);
}

/* ── Block: KPI Strip ────────────────────────────────────────────── */
.kpi-strip {
  display: grid;
  border: 1px solid var(--rule);
  background: var(--surface);
}

.kpi-cell {
  padding: 12px 14px 13px;
  min-width: 0;
}

.kpi-cell + .kpi-cell {
  border-left: 1px solid var(--rule);
}

.kpi-value {
  font-family: var(--font-sans);
  font-size: 28px;
  font-weight: 800;
  line-height: 1.05;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
}

.kpi-value.tone-alert {
  color: var(--accent);
}

.kpi-value.tone-positive {
  color: var(--positive);
}

.kpi-value.tone-amber {
  color: var(--amber);
}

.kpi-label {
  margin-top: 7px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  line-height: 1.45;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--muted);
}

.kpi-detail {
  margin-top: 2px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  line-height: 1.35;
  letter-spacing: 0.03em;
  text-transform: uppercase;
  color: #77746c;
}

/* ── Block: Stacked Bar ──────────────────────────────────────────── */
.stacked-bar-block {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.stacked-bar-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.055em;
  text-transform: uppercase;
  color: var(--muted);
}

.stacked-bar-callout {
  color: var(--ink-soft);
  font-weight: 700;
  white-space: nowrap;
}

.stacked-bar-track {
  display: flex;
  width: 100%;
  height: 14px;
  border: 1px solid var(--ink);
  overflow: hidden;
  background: var(--bar-paper);
}

.stacked-bar-seg {
  height: 100%;
}

.seg-ink { background: var(--ink); }
.seg-alert, .seg-accent { background: var(--accent); }
.seg-muted { background: var(--bar-muted); }
.seg-neutral, .seg-paper { background: var(--bar-paper); }
.seg-positive { background: var(--positive); }
.seg-amber { background: var(--amber); }

.stacked-bar-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--ink-soft);
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
}

.legend-swatch {
  width: 8px;
  height: 8px;
  display: inline-block;
  flex-shrink: 0;
}

.legend-swatch.seg-neutral,
.legend-swatch.seg-paper {
  border: 1px solid rgba(20, 20, 20, 0.35);
}

.legend-pct {
  font-weight: 700;
  color: var(--ink);
}

/* ── Block: Comparison Table ─────────────────────────────────────── */
.cmp-table {
  width: 100%;
  border-collapse: collapse;
  font-variant-numeric: tabular-nums;
}

.cmp-table thead th {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--muted);
  padding: 4px 0 8px;
  border-bottom: 1px solid var(--rule);
  text-align: right;
  white-space: nowrap;
}

.cmp-table thead th:first-child {
  text-align: left;
}

.cmp-table tbody td {
  padding: 8.5px 0;
  border-bottom: 1px solid var(--hairline);
  vertical-align: middle;
}

.cmp-table tbody tr:last-child td {
  border-bottom: none;
}

.cmp-table tbody td.col-label {
  font-family: var(--font-sans);
  font-size: 12.5px;
  font-weight: 500;
  color: var(--ink-soft);
  padding-right: 12px;
}

.cmp-table tbody td.col-val {
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 500;
  text-align: right;
  white-space: nowrap;
  padding-left: 14px;
  color: var(--ink-soft);
}

.cmp-table tbody td.tone-bold {
  font-weight: 700;
  color: var(--ink);
}

.cmp-table tbody td.tone-alert {
  font-weight: 700;
  color: var(--accent);
}

.cmp-table tbody td.tone-positive {
  font-weight: 700;
  color: var(--positive);
}

.cmp-table tbody td.tone-amber {
  font-weight: 700;
  color: var(--amber);
}

.cmp-table tbody td.tone-muted {
  color: var(--muted);
}

/* ── Block: Callout ──────────────────────────────────────────────── */
.callout {
  padding: 11px 14px;
  border-left: 3px solid var(--accent);
  background: var(--accent-tint);
  font-family: var(--font-mono);
  font-size: 11px;
  line-height: 1.58;
  color: var(--ink-soft);
  margin-top: auto;
}

.callout.tone-neutral {
  border-left-color: var(--ink);
  background: var(--paper);
}

.callout.tone-positive {
  border-left-color: var(--positive);
  background: var(--positive-tint);
}

.callout.tone-amber {
  border-left-color: var(--amber);
  background: var(--amber-tint);
}

.callout-lead {
  font-weight: 700;
  text-transform: uppercase;
  color: var(--ink);
  letter-spacing: 0.02em;
}

.callout-quote {
  font-style: italic;
  color: #3a231e;
}

/* ── Block: Range Shifts (Dumbbell Tracks) ───────────────────────── */
.range-shifts {
  display: flex;
  flex-direction: column;
}

.shift-row {
  padding: 11px 0 12px;
  border-bottom: 1px solid var(--hairline);
}

.shift-row:first-child {
  padding-top: 2px;
}

.shift-row:last-of-type {
  border-bottom: none;
  padding-bottom: 6px;
}

.shift-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}

.shift-label {
  font-family: var(--font-sans);
  font-size: 12.5px;
  font-weight: 700;
  color: var(--ink);
}

.shift-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.shift-values {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--muted);
  white-space: nowrap;
}

.shift-values .shift-to {
  color: var(--ink);
  font-weight: 700;
}

.shift-delta {
  display: inline-block;
  background: var(--ink);
  color: #ffffff;
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 700;
  padding: 2px 6px;
  letter-spacing: 0.02em;
  white-space: nowrap;
}

.shift-delta.tone-alert {
  background: var(--accent);
}

.shift-delta.tone-positive {
  background: var(--positive);
}

.shift-track-wrap {
  margin-top: 10px;
  position: relative;
  height: 14px;
  display: flex;
  align-items: center;
}

.shift-rail {
  width: 100%;
  height: 2px;
  background: #dedbd3;
  position: relative;
}

.shift-span {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  height: 4px;
  background: var(--accent);
}

.shift-span.tone-positive {
  background: var(--positive);
}

.shift-span.tone-ink {
  background: var(--ink);
}

.shift-marker {
  position: absolute;
  top: 50%;
  width: 10px;
  height: 10px;
  transform: translate(-50%, -50%);
}

.shift-marker-from {
  background: var(--surface);
  border: 2px solid #2b2b2b;
  z-index: 2;
}

.shift-marker-to {
  background: var(--ink);
  border: 2px solid var(--ink);
  z-index: 3;
}

.shift-footer {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--hairline);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  font-family: var(--font-mono);
  font-size: 9.8px;
  color: var(--muted);
}

.shift-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 7px;
}

.shift-key {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
}

.shift-dot {
  color: #a3a098;
}

.key-box {
  width: 8px;
  height: 8px;
  display: inline-block;
  flex-shrink: 0;
}

.key-box-from {
  background: var(--surface);
  border: 1.5px solid #2b2b2b;
}

.key-box-to {
  background: var(--ink);
}

.shift-verified {
  color: var(--muted);
  white-space: nowrap;
}

/* ── Block: Receipts Ledger ──────────────────────────────────────── */
.receipts-list {
  display: flex;
  flex-direction: column;
}

.receipt-row {
  display: grid;
  grid-template-columns: 142px 1fr;
  gap: 14px;
  align-items: start;
  padding: 9px 0;
  border-bottom: 1px solid var(--hairline);
}

.receipt-row:first-child {
  padding-top: 2px;
}

.receipt-row:last-child {
  border-bottom: none;
  padding-bottom: 2px;
}

.receipt-chip {
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 600;
  color: #c7381b;
  background: var(--chip-bg);
  border: 1px solid var(--rule);
  border-radius: 2px;
  padding: 4px 8px;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.receipt-chip.tone-neutral {
  color: var(--ink);
}

.receipt-chip.tone-positive {
  color: var(--positive);
}

.receipt-text {
  font-family: var(--font-sans);
  font-size: 12.2px;
  line-height: 1.45;
  color: var(--ink-soft);
}

.receipt-text strong {
  color: var(--ink);
  font-weight: 700;
}

.receipt-text .inline-code {
  background: none;
  border: none;
  padding: 0;
  font-weight: 700;
  font-size: 0.94em;
  color: var(--ink);
}

/* ── Block: Bar List ─────────────────────────────────────────────── */
.bar-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.bar-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.bar-row-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 10px;
  font-size: 12px;
}

.bar-row-label {
  font-family: var(--font-sans);
  font-weight: 500;
  color: var(--ink-soft);
}

.bar-row-val {
  font-family: var(--font-mono);
  font-size: 11.5px;
  font-weight: 700;
  color: var(--ink);
  white-space: nowrap;
}

.bar-row-track {
  width: 100%;
  height: 8px;
  background: var(--bar-paper);
  border: 1px solid var(--rule);
}

.bar-row-fill {
  height: 100%;
  background: var(--ink);
}

.bar-row-fill.tone-alert { background: var(--accent); }
.bar-row-fill.tone-positive { background: var(--positive); }
.bar-row-fill.tone-amber { background: var(--amber); }
.bar-row-fill.tone-muted { background: var(--bar-muted); }

/* ── Block: Notes ────────────────────────────────────────────────── */
.notes-list {
  margin: 0;
  padding-left: 16px;
  display: flex;
  flex-direction: column;
  gap: 7px;
  font-family: var(--font-sans);
  font-size: 12.2px;
  line-height: 1.5;
  color: var(--ink-soft);
}

.notes-list li::marker {
  color: var(--accent);
}

/* ── Footer Bar ──────────────────────────────────────────────────── */
.sheet-footer {
  margin-top: 15px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
}

.footer-provenance {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 500;
  letter-spacing: 0.065em;
  text-transform: uppercase;
  color: var(--muted);
}

.footer-stamp {
  background: var(--ink);
  color: #f5f5f5;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.075em;
  text-transform: uppercase;
  padding: 5px 10px;
  white-space: nowrap;
}

/* ── Responsive & Print ──────────────────────────────────────────── */
@media (max-width: 900px) {
  .sheet {
    padding: 16px;
  }
  .masthead {
    flex-direction: column;
    align-items: flex-start;
  }
  .masthead-hero {
    text-align: left;
    padding-left: 0;
  }
  .dossier-columns {
    grid-template-columns: 1fr;
  }
  .receipt-row {
    grid-template-columns: 1fr;
    gap: 6px;
  }
  .receipt-chip {
    justify-self: start;
  }
  .sheet-footer {
    flex-direction: column;
    align-items: flex-start;
  }
}

@media print {
  @page {
    margin: 10mm;
  }
  body {
    background-color: var(--paper);
  }
  .sheet {
    max-width: none;
    padding: 0;
  }
}
"""


def _render_title_with_slashes(title: str) -> str:
    parts = title.split("//")
    if len(parts) == 1:
        return escape_html(title)
    escaped = [escape_html(p.strip()) for p in parts]
    return ' <span class="slash-sep">//</span> '.join(escaped)


def _render_masthead(spec: dict[str, Any]) -> str:
    title_html = _render_title_with_slashes(str(spec.get("title", "REPORT")))
    meta_items = spec.get("meta") or []
    meta_parts: list[str] = []
    for item in meta_items:
        if isinstance(item, dict):
            val = escape_html(item.get("value", ""))
            lbl = escape_html(item.get("label", ""))
            if val and lbl:
                meta_parts.append(
                    f'<span class="meta-item"><span class="meta-val">{val}</span> {lbl}</span>'
                )
            elif val:
                meta_parts.append(
                    f'<span class="meta-item"><span class="meta-val">{val}</span></span>'
                )
            else:
                meta_parts.append(f'<span class="meta-item">{lbl}</span>')
        else:
            meta_parts.append(f'<span class="meta-item">{escape_html(item)}</span>')

    meta_html = ""
    if meta_parts:
        joined = '<span class="meta-dot" aria-hidden="true">&middot;</span>'.join(meta_parts)
        meta_html = f'<div class="masthead-meta">{joined}</div>'

    hero_html = ""
    hero = spec.get("hero_kpi")
    if isinstance(hero, dict) and hero.get("value") is not None:
        tone = escape_html(hero.get("tone", "alert"))
        val = escape_html(hero.get("value", ""))
        lbl = escape_html(hero.get("label", ""))
        hero_html = (
            '<div class="masthead-hero">'
            f'<div class="masthead-hero-value tone-{tone}">{val}</div>'
            f'<div class="masthead-hero-label">{lbl}</div>'
            "</div>"
        )

    return (
        '<header class="masthead">'
        '<div class="masthead-main">'
        f'<h1 class="masthead-title">{title_html}</h1>'
        f"{meta_html}"
        "</div>"
        f"{hero_html}"
        "</header>"
    )


def _render_kpi_strip(block: dict[str, Any]) -> str:
    items = block.get("items") or []
    cols = max(1, min(len(items), 4))
    cells: list[str] = []
    for item in items:
        tone = escape_html(item.get("tone", "neutral"))
        val = escape_html(item.get("value", ""))
        lbl = format_inline(item.get("label", ""))
        detail = item.get("detail")
        detail_html = f'<div class="kpi-detail">{format_inline(detail)}</div>' if detail else ""
        cells.append(
            '<div class="kpi-cell">'
            f'<div class="kpi-value tone-{tone}">{val}</div>'
            f'<div class="kpi-label">{lbl}</div>'
            f"{detail_html}"
            "</div>"
        )
    return (
        f'<div class="kpi-strip" style="grid-template-columns: repeat({cols}, minmax(0, 1fr));">'
        + "".join(cells)
        + "</div>"
    )


def _render_stacked_bar(block: dict[str, Any]) -> str:
    title = escape_html(block.get("title", ""))
    callout = escape_html(block.get("callout", ""))
    segments = block.get("segments") or []

    total = sum(max(0.0, float(seg.get("pct", 0.0))) for seg in segments)
    norm = total if total > 0 else 100.0

    seg_bars: list[str] = []
    legend_items: list[str] = []
    for seg in segments:
        pct = max(0.0, float(seg.get("pct", 0.0)))
        width_pct = (pct / norm) * 100.0
        tone = escape_html(seg.get("tone", "neutral"))
        label = escape_html(seg.get("label", ""))
        display_pct = escape_html(seg.get("display", f"{pct:g}%"))
        seg_bars.append(
            f'<div class="stacked-bar-seg seg-{tone}" '
            f'style="width: {width_pct:.4f}%" '
            f'title="{label}: {display_pct}"></div>'
        )
        legend_items.append(
            '<span class="legend-item">'
            f'<span class="legend-swatch seg-{tone}" aria-hidden="true"></span>'
            f'<span>{label}</span> <span class="legend-pct">{display_pct}</span>'
            "</span>"
        )

    header_html = ""
    if title or callout:
        header_html = (
            '<div class="stacked-bar-header">'
            f"<span>{title}</span>"
            f'<span class="stacked-bar-callout">{callout}</span>'
            "</div>"
        )

    return (
        '<div class="stacked-bar-block">'
        f"{header_html}"
        f'<div class="stacked-bar-track" role="img" aria-label="{title}">'
        + "".join(seg_bars)
        + "</div>"
        '<div class="stacked-bar-legend">'
        + "".join(legend_items)
        + "</div>"
        "</div>"
    )


def _render_comparison_table(block: dict[str, Any]) -> str:
    columns = block.get("columns") or []
    rows = block.get("rows") or []

    ths = "".join(f"<th>{escape_html(col)}</th>" for col in columns)
    trs: list[str] = []
    for row in rows:
        label = format_inline(row.get("label", ""))
        cells = row.get("values") or []
        tds = [f'<td class="col-label">{label}</td>']
        for cell in cells:
            if isinstance(cell, dict):
                text = format_inline(cell.get("text", ""))
                tone = escape_html(cell.get("tone", "neutral"))
            else:
                text = format_inline(cell)
                tone = "neutral"
            tds.append(f'<td class="col-val tone-{tone}">{text}</td>')
        trs.append("<tr>" + "".join(tds) + "</tr>")

    return (
        '<table class="cmp-table">'
        f"<thead><tr>{ths}</tr></thead>"
        f"<tbody>{''.join(trs)}</tbody>"
        "</table>"
    )


def _render_callout(block: dict[str, Any]) -> str:
    tone = escape_html(block.get("tone", "alert"))
    lead = escape_html(block.get("lead", ""))
    body = format_inline(block.get("body", ""))
    quote = block.get("quote")

    parts: list[str] = []
    if lead:
        lead_str = lead if lead.endswith(":") else f"{lead}:"
        parts.append(f'<span class="callout-lead">{lead_str}</span> ')
    if body:
        parts.append(body)
    if quote:
        q_escaped = escape_html(quote)
        if not (q_escaped.startswith("&quot;") and q_escaped.endswith("&quot;")):
            q_escaped = f"&ldquo;{q_escaped}&rdquo;"
        parts.append(f' <span class="callout-quote">{q_escaped}</span>')

    return f'<div class="callout tone-{tone}">{"".join(parts)}</div>'


def _render_range_shifts(block: dict[str, Any]) -> str:
    items = block.get("items") or []
    rows_html: list[str] = []

    for item in items:
        label = escape_html(item.get("label", ""))
        from_val = float(item.get("from", 0.0))
        to_val = float(item.get("to", 0.0))

        # Auto-compute bounds if omitted so coordinates never fall off-rail.
        lo = item.get("min")
        hi = item.get("max")
        if lo is None or hi is None:
            span = abs(to_val - from_val) or max(abs(from_val), abs(to_val), 1.0)
            if lo is None:
                lo = min(0.0, min(from_val, to_val) - span * 0.25)
            if hi is None:
                hi = max(from_val, to_val) + span * 0.25
        lo_f = float(lo)
        hi_f = float(hi)

        # Leave 4% inset on each side so 10px square markers stay strictly inside the track.
        from_pct = 4.0 + clamp_pct(from_val, lo_f, hi_f) * 0.92
        to_pct = 4.0 + clamp_pct(to_val, lo_f, hi_f) * 0.92
        span_left = min(from_pct, to_pct)
        span_width = abs(to_pct - from_pct)

        from_text = escape_html(item.get("from_label", f"{from_val:g}"))
        to_text = escape_html(item.get("to_label", f"{to_val:g}"))
        delta_text = escape_html(item.get("delta", ""))
        delta_tone = escape_html(item.get("delta_tone", "ink"))
        span_tone = escape_html(item.get("span_tone", "accent"))

        delta_html = (
            f'<span class="shift-delta tone-{delta_tone}">{delta_text}</span>'
            if delta_text
            else ""
        )

        rows_html.append(
            '<div class="shift-row">'
            '<div class="shift-head">'
            f'<div class="shift-label">{label}</div>'
            '<div class="shift-meta">'
            f'<span class="shift-values">{from_text} &rarr; '
            f'<span class="shift-to">{to_text}</span></span>'
            f"{delta_html}"
            "</div>"
            "</div>"
            '<div class="shift-track-wrap" aria-hidden="true">'
            '<div class="shift-rail">'
            f'<div class="shift-span tone-{span_tone}" '
            f'style="left: {span_left:.2f}%; width: {span_width:.2f}%;"></div>'
            f'<div class="shift-marker shift-marker-from" style="left: {from_pct:.2f}%;"></div>'
            f'<div class="shift-marker shift-marker-to" style="left: {to_pct:.2f}%;"></div>'
            "</div>"
            "</div>"
            "</div>"
        )

    legend = block.get("legend") or {}
    from_key = escape_html(legend.get("from", ""))
    to_key = escape_html(legend.get("to", ""))
    verified = escape_html(legend.get("verified", ""))
    footer_html = ""
    if from_key or to_key or verified:
        key_parts: list[str] = []
        if from_key:
            key_parts.append(
                '<span class="shift-key">'
                '<span class="key-box key-box-from" aria-hidden="true"></span>'
                f"{from_key}</span>"
            )
        if to_key:
            key_parts.append(
                '<span class="shift-key">'
                '<span class="key-box key-box-to" aria-hidden="true"></span>'
                f"{to_key}</span>"
            )
        keys_joined = ' <span class="shift-dot" aria-hidden="true">&middot;</span> '.join(key_parts)
        footer_html = (
            '<div class="shift-footer">'
            f'<div class="shift-legend">{keys_joined}</div>'
            f'<div class="shift-verified">{verified}</div>'
            "</div>"
        )

    return '<div class="range-shifts">' + "".join(rows_html) + footer_html + "</div>"


def _render_receipts(block: dict[str, Any]) -> str:
    items = block.get("items") or []
    rows: list[str] = []
    for item in items:
        ref = escape_html(item.get("ref", ""))
        tone = escape_html(item.get("tone", "alert"))
        text = format_inline(item.get("text", ""))
        rows.append(
            '<div class="receipt-row">'
            f'<div class="receipt-chip tone-{tone}" title="{ref}">{ref}</div>'
            f'<div class="receipt-text">{text}</div>'
            "</div>"
        )
    return '<div class="receipts-list">' + "".join(rows) + "</div>"


def _render_bar_list(block: dict[str, Any]) -> str:
    items = block.get("items") or []
    explicit_max = block.get("max")
    max_val = (
        float(explicit_max)
        if explicit_max is not None
        else max((float(it.get("value", 0.0)) for it in items), default=1.0)
    )
    if max_val <= 0:
        max_val = 1.0

    rows: list[str] = []
    for item in items:
        label = format_inline(item.get("label", ""))
        val = max(0.0, float(item.get("value", 0.0)))
        display = escape_html(item.get("display", f"{val:g}"))
        tone = escape_html(item.get("tone", "ink"))
        width_pct = clamp_pct(val, 0.0, max_val)
        rows.append(
            '<div class="bar-row">'
            '<div class="bar-row-head">'
            f'<span class="bar-row-label">{label}</span>'
            f'<span class="bar-row-val">{display}</span>'
            "</div>"
            '<div class="bar-row-track">'
            f'<div class="bar-row-fill tone-{tone}" style="width: {width_pct:.2f}%;"></div>'
            "</div>"
            "</div>"
        )
    return '<div class="bar-list">' + "".join(rows) + "</div>"


def _render_notes(block: dict[str, Any]) -> str:
    items = block.get("items") or []
    lis = "".join(f"<li>{format_inline(item)}</li>" for item in items)
    return f'<ul class="notes-list">{lis}</ul>'


BLOCK_RENDERERS = {
    "kpi_strip": _render_kpi_strip,
    "stacked_bar": _render_stacked_bar,
    "comparison_table": _render_comparison_table,
    "callout": _render_callout,
    "range_shifts": _render_range_shifts,
    "receipts": _render_receipts,
    "bar_list": _render_bar_list,
    "notes": _render_notes,
    "code_block": render_code_block,
    "code_compare": render_code_compare,
}


def _render_panel(section: dict[str, Any], index: int) -> str:
    num = section.get("number")
    num_str = escape_html(num) if num else f"{index:02d}"
    title = escape_html(section.get("title", "SECTION"))
    tag = escape_html(section.get("tag", ""))
    tag_tone = escape_html(section.get("tag_tone", "alert"))

    tag_html = f'<span class="panel-tag tone-{tag_tone}">{tag}</span>' if tag else ""

    blocks_html: list[str] = []
    for block in section.get("blocks") or []:
        btype = block.get("type", "")
        renderer = BLOCK_RENDERERS.get(btype)
        if renderer is not None:
            blocks_html.append(renderer(block))

    return (
        '<section class="panel">'
        '<div class="panel-header">'
        f'<h2 class="panel-title">{num_str} // {title}</h2>'
        f"{tag_html}"
        "</div>"
        f'<div class="panel-body">{"".join(blocks_html)}</div>'
        "</section>"
    )


def _render_sections(sections: list[dict[str, Any]]) -> str:
    if not sections:
        return ""

    # Preserve sequential numbering across layout buckets.
    indexed = [(idx + 1, sec) for idx, sec in enumerate(sections)]

    has_explicit_cols = any(sec.get("column") in ("left", "right", "full") for _, sec in indexed)

    if not has_explicit_cols:
        if len(indexed) == 1:
            return f'<main class="grid-stack">{_render_panel(indexed[0][1], 1)}</main>'
        if len(indexed) == 3:
            # Classic broadsheet trio: tall primary panel left, two stacked right.
            left_html = _render_panel(indexed[0][1], 1)
            right_html = _render_panel(indexed[1][1], 2) + _render_panel(indexed[2][1], 3)
            return (
                '<main class="grid-stack">'
                '<div class="dossier-columns">'
                f'<div class="dossier-col">{left_html}</div>'
                f'<div class="dossier-col">{right_html}</div>'
                "</div>"
                "</main>"
            )
        # Balanced 2-column distribution for 2 or 4+ sections.
        left_parts: list[str] = []
        right_parts: list[str] = []
        for idx, sec in indexed:
            if idx % 2 == 1:
                left_parts.append(_render_panel(sec, idx))
            else:
                right_parts.append(_render_panel(sec, idx))
        return (
            '<main class="grid-stack">'
            '<div class="dossier-columns">'
            f'<div class="dossier-col">{"".join(left_parts)}</div>'
            f'<div class="dossier-col">{"".join(right_parts)}</div>'
            "</div>"
            "</main>"
        )

    # Explicit placement: group contiguous left/right panels into 2-column bands,
    # keeping full-width panels in document order above/between/below bands.
    chunks: list[str] = []
    left_buf: list[str] = []
    right_buf: list[str] = []

    def flush_band() -> None:
        if not left_buf and not right_buf:
            return
        chunks.append(
            '<div class="dossier-columns">'
            f'<div class="dossier-col">{"".join(left_buf)}</div>'
            f'<div class="dossier-col">{"".join(right_buf)}</div>'
            "</div>"
        )
        left_buf.clear()
        right_buf.clear()

    for idx, sec in indexed:
        col = sec.get("column", "auto")
        panel_html = _render_panel(sec, idx)
        if col == "full":
            flush_band()
            chunks.append(panel_html)
        elif col == "left":
            left_buf.append(panel_html)
        elif col == "right":
            right_buf.append(panel_html)
        else:
            if len(left_buf) <= len(right_buf):
                left_buf.append(panel_html)
            else:
                right_buf.append(panel_html)

    flush_band()
    return f'<main class="grid-stack">{"".join(chunks)}</main>'


def _render_footer(spec: dict[str, Any]) -> str:
    footer = spec.get("footer")
    if not isinstance(footer, dict):
        return ""
    provenance = escape_html(footer.get("provenance", ""))
    stamp = escape_html(footer.get("stamp", ""))
    if not provenance and not stamp:
        return ""
    stamp_html = f'<div class="footer-stamp">{stamp}</div>' if stamp else ""
    return (
        '<footer class="sheet-footer">'
        f'<div class="footer-provenance">{provenance}</div>'
        f"{stamp_html}"
        "</footer>"
    )


def render_document(spec: dict[str, Any]) -> str:
    """Render a validated report specification as a self-contained HTML5 document."""
    doc_title = escape_html(spec.get("title", "Report"))
    masthead = _render_masthead(spec)
    body_grid = _render_sections(spec.get("sections") or [])
    footer = _render_footer(spec)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{doc_title}</title>
  <style>{SHARED_CODE_CSS}
{CSS}</style>
</head>
<body>
  <div class="sheet">
    {masthead}
    {body_grid}
    {footer}
  </div>
</body>
</html>
"""
