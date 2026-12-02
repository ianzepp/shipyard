"""Field Notebook theme: warm expedition/survey journal with sepia ink and terracotta accents.

Visual DNA (from house-style.md Field Notebook world):
- Warm archival linen/parchment stock (#f5efe1) with subtle 18px survey dot-grid
- Deep sepia/espresso ink (#2b2119) paired with earthy terracotta (#b84722) accents
  and muted field-sage (#2e6b4f) for verified positive outcomes
- Manila index-tab style panel headers, double-stamped hero callout box,
  terracotta pushpin callout cards, and clean survey-log cadence
"""

from __future__ import annotations

from typing import Any

from themes.base import build_html_document

THEME_META: dict[str, Any] = {
    "id": "field-notebook",
    "name": "Field Notebook",
    "summary": (
        "Warm dot-grid survey paper with espresso sepia ink, terracotta accents, "
        "field-sage positive markers, folder-tab headers, and expedition stamp framing."
    ),
    "default_width": 1360,
    "default_height": 900,
}

TERRACOTTA_PIN_SVG = (
    '<svg class="field-pin" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">'
    '<circle cx="12" cy="9" r="5.5" fill="#b84722" stroke="#2b2119" stroke-width="1.3"/>'
    '<circle cx="10.4" cy="7.4" r="1.4" fill="#f3b69e"/>'
    '<path d="M12 14.5 L12 22" stroke="#2b2119" stroke-width="1.6" stroke-linecap="round"/>'
    "</svg>"
)

CSS = r"""
:root {
  --linen: #f5efe1;
  --card: #fcf9f1;
  --manila: #ebe0c8;
  --dot: rgba(74, 54, 36, 0.17);
  --ink: #2b2119;
  --ink-soft: #413327;
  --muted: #6f5f4e;
  --hairline: #e4dac6;
  --rule: #cfc2a9;
  --terracotta: #b84722;
  --terracotta-deep: #993818;
  --terracotta-tint: #faece5;
  --sage: #2e6b4f;
  --sage-tint: #eaf4ee;
  --ochre: #b07314;
  --ochre-tint: #fbf3e2;
  --bar-muted: #9b8e7e;
  --bar-paper: #eae2d0;
  --code-bg: #261d16;
  --code-fg: #f5efe1;
  --code-head-bg: #33271e;
  --code-head-fg: #e6dac4;
  --code-border: #4a392c;
  --code-border-positive: #2e6b4f;
  --code-border-alert: #b84722;
  --code-badge-neutral: #b8aa96;
  --code-badge-positive: #74c69d;
  --code-badge-alert: #f28b66;
  --code-badge-amber: #f3c06b;
  --code-out-bg: #1d1610;
  --code-out-fg: #95d5b2;
  --tok-kw: #f28b66;
  --tok-type: #8ecae6;
  --tok-fn: #f3c06b;
  --tok-str: #b7e4c7;
  --tok-num: #f4a261;
  --tok-attr: #e9c46a;
  --tok-cmt: #9b8e7e;
  --font-sans: 'Inter', 'Helvetica Neue', -apple-system, BlinkMacSystemFont, sans-serif;
  --font-serif: 'Iowan Old Style', 'Palatino Linotype', Georgia, serif;
  --font-mono: 'JetBrains Mono', 'SF Mono', 'IBM Plex Mono', ui-monospace, Menlo, Consolas, monospace;
}

*, *::before, *::after {
  box-sizing: border-box;
}

html, body {
  margin: 0;
  padding: 0;
  background-color: var(--linen);
  color: var(--ink);
  font-family: var(--font-sans);
  -webkit-font-smoothing: antialiased;
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}

body {
  background-image: radial-gradient(circle, var(--dot) 1px, transparent 1px);
  background-size: 18px 18px;
  min-height: 100vh;
}

.sheet {
  max-width: 1320px;
  margin: 0 auto;
  padding: 24px 28px 22px;
}

/* ── Masthead ────────────────────────────────────────────────────── */
.masthead {
  background: var(--card);
  border: 1.5px solid var(--ink);
  border-top: 4px solid var(--terracotta);
  box-shadow: 0 2px 0 rgba(43, 33, 25, 0.08);
  padding: 18px 24px 16px;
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
  font-family: var(--font-serif);
  font-size: 27px;
  font-weight: 800;
  letter-spacing: 0.015em;
  line-height: 1.14;
  text-transform: uppercase;
  color: var(--ink);
}

.masthead-title .slash-sep {
  color: var(--terracotta);
  padding: 0 3px;
}

.masthead-meta {
  margin-top: 9px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 0;
  font-family: var(--font-mono);
  font-size: 10.6px;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--muted);
}

.masthead-meta .meta-item {
  white-space: nowrap;
}

.masthead-meta .meta-val {
  color: var(--ink);
  font-weight: 700;
}

.masthead-meta .meta-dot {
  margin: 0 8px;
  color: var(--rule);
}

/* Expedition stamp box around hero KPI */
.masthead-hero {
  text-align: right;
  flex-shrink: 0;
  border: 2px solid var(--terracotta);
  outline: 1px solid rgba(184, 71, 34, 0.35);
  outline-offset: 3px;
  background: var(--terracotta-tint);
  padding: 9px 16px;
}

.masthead-hero-value {
  font-family: var(--font-sans);
  font-size: 33px;
  font-weight: 800;
  line-height: 1.0;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--terracotta);
}

.masthead-hero-value.tone-positive {
  color: var(--sage);
}

.masthead-hero-value.tone-neutral {
  color: var(--ink);
}

.masthead-hero-value.tone-amber {
  color: var(--ochre);
}

.masthead-hero-label {
  margin-top: 6px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--ink-soft);
  white-space: nowrap;
}

/* ── Grid Layout ─────────────────────────────────────────────────── */
.grid-stack {
  margin-top: 20px;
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

/* ── Panel Card with Survey Tab Bar ──────────────────────────────── */
.panel {
  background: var(--card);
  border: 1.5px solid var(--ink);
  border-radius: 2px;
  box-shadow: 2px 2px 0 rgba(43, 33, 25, 0.10);
  display: flex;
  flex-direction: column;
  min-width: 0;
  break-inside: avoid;
}

.panel-header {
  background: var(--manila);
  border-bottom: 1.5px solid var(--ink);
  padding: 0 14px 0 0;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.panel-title {
  margin: 0;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-family: var(--font-mono);
  font-size: 10.8px;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--ink);
}

.panel-num {
  background: var(--ink);
  color: var(--card);
  padding: 8px 11px;
  font-weight: 700;
}

.panel-sep {
  display: none;
}

.panel-tag {
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 700;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--terracotta);
  white-space: nowrap;
}

.panel-tag.tone-neutral {
  color: var(--muted);
}

.panel-tag.tone-positive {
  color: var(--sage);
}

.panel-body {
  padding: 15px 18px 17px;
  display: flex;
  flex-direction: column;
  gap: 15px;
  flex: 1;
}

/* ── Inline Code ─────────────────────────────────────────────────── */
.inline-code {
  font-family: var(--font-mono);
  font-size: 0.9em;
  background: var(--manila);
  border: 1px solid var(--rule);
  padding: 0 4px;
  color: var(--ink);
}

/* ── Block: KPI Strip ────────────────────────────────────────────── */
.kpi-strip {
  display: grid;
  border: 1px solid var(--rule);
  background: var(--linen);
}

.kpi-cell {
  padding: 11px 13px 12px;
  min-width: 0;
}

.kpi-cell + .kpi-cell {
  border-left: 1px solid var(--rule);
}

.kpi-value {
  font-family: var(--font-sans);
  font-size: 27px;
  font-weight: 800;
  line-height: 1.05;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
}

.kpi-value.tone-alert { color: var(--terracotta); }
.kpi-value.tone-positive { color: var(--sage); }
.kpi-value.tone-amber { color: var(--ochre); }

.kpi-label {
  margin-top: 7px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  line-height: 1.45;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--ink-soft);
}

.kpi-detail {
  margin-top: 2px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  text-transform: uppercase;
  color: var(--muted);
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
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--muted);
}

.stacked-bar-callout {
  color: var(--terracotta);
  white-space: nowrap;
}

.stacked-bar-track {
  display: flex;
  width: 100%;
  height: 14px;
  border: 1.5px solid var(--ink);
  overflow: hidden;
  background: var(--bar-paper);
}

.stacked-bar-seg { height: 100%; }
.seg-ink { background: var(--ink); }
.seg-alert, .seg-accent { background: var(--terracotta); }
.seg-muted { background: var(--bar-muted); }
.seg-neutral, .seg-paper { background: var(--bar-paper); }
.seg-positive { background: var(--sage); }
.seg-amber { background: var(--ochre); }

.stacked-bar-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  font-family: var(--font-mono);
  font-size: 10.3px;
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
  border: 1px solid rgba(43, 33, 25, 0.35);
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
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--muted);
  padding: 4px 0 8px;
  border-bottom: 1.5px solid var(--rule);
  text-align: right;
  white-space: nowrap;
}

.cmp-table thead th:first-child { text-align: left; }

.cmp-table tbody td {
  padding: 8px 0;
  border-bottom: 1px solid var(--hairline);
  vertical-align: middle;
}

.cmp-table tbody tr:last-child td { border-bottom: none; }

.cmp-table tbody td.col-label {
  font-family: var(--font-sans);
  font-size: 12.5px;
  font-weight: 500;
  color: var(--ink-soft);
  padding-right: 12px;
}

.cmp-table tbody td.col-val {
  font-family: var(--font-mono);
  font-size: 11.8px;
  font-weight: 500;
  text-align: right;
  white-space: nowrap;
  padding-left: 14px;
  color: var(--ink-soft);
}

.cmp-table tbody td.tone-bold { font-weight: 700; color: var(--ink); }
.cmp-table tbody td.tone-alert { font-weight: 700; color: var(--terracotta); }
.cmp-table tbody td.tone-positive { font-weight: 700; color: var(--sage); }
.cmp-table tbody td.tone-amber { font-weight: 700; color: var(--ochre); }
.cmp-table tbody td.tone-muted { color: var(--muted); }

/* ── Block: Pinned Field Card Callout ────────────────────────────── */
.callout {
  position: relative;
  padding: 13px 15px 11px;
  border: 1px solid var(--rule);
  border-left: 3.5px solid var(--terracotta);
  background: var(--terracotta-tint);
  font-family: var(--font-mono);
  font-size: 10.8px;
  line-height: 1.56;
  color: var(--ink-soft);
  margin-top: auto;
}

.callout.tone-positive {
  border-left-color: var(--sage);
  background: var(--sage-tint);
}

.callout.tone-neutral {
  border-left-color: var(--ink);
  background: var(--linen);
}

.callout.tone-amber {
  border-left-color: var(--ochre);
  background: var(--ochre-tint);
}

.field-pin {
  position: absolute;
  top: -8px;
  right: 14px;
}

.callout-lead {
  font-weight: 800;
  text-transform: uppercase;
  color: var(--ink);
}

.callout-quote {
  font-family: var(--font-serif);
  font-style: italic;
  font-size: 12px;
  color: var(--terracotta-deep);
}

/* ── Block: Range Shifts ─────────────────────────────────────────── */
.range-shifts { display: flex; flex-direction: column; }

.shift-row {
  padding: 10px 0 11px;
  border-bottom: 1px solid var(--hairline);
}

.shift-row:first-child { padding-top: 2px; }
.shift-row:last-of-type { border-bottom: none; padding-bottom: 6px; }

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
  font-size: 10.8px;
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
  color: var(--card);
  font-family: var(--font-mono);
  font-size: 10.2px;
  font-weight: 700;
  padding: 2px 6px;
  white-space: nowrap;
}

.shift-delta.tone-alert { background: var(--terracotta); }
.shift-delta.tone-positive { background: var(--sage); }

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
  background: var(--rule);
  position: relative;
}

.shift-span {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  height: 4px;
  background: var(--terracotta);
}

.shift-span.tone-positive { background: var(--sage); }
.shift-span.tone-ink { background: var(--ink); }

.shift-marker {
  position: absolute;
  top: 50%;
  width: 10px;
  height: 10px;
  transform: translate(-50%, -50%);
}

.shift-marker-from {
  background: var(--card);
  border: 2px solid var(--ink);
  z-index: 2;
}

.shift-marker-to {
  background: var(--ink);
  border: 2px solid var(--ink);
  z-index: 3;
}

.shift-footer {
  margin-top: 10px;
  padding-top: 9px;
  border-top: 1px solid var(--hairline);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  font-family: var(--font-mono);
  font-size: 9.8px;
  color: var(--muted);
}

.shift-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 7px; }
.shift-key { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.shift-dot { color: var(--rule); }
.key-box { width: 8px; height: 8px; display: inline-block; flex-shrink: 0; }
.key-box-from { background: var(--card); border: 1.5px solid var(--ink); }
.key-box-to { background: var(--ink); }
.shift-verified { color: var(--muted); white-space: nowrap; }

/* ── Block: Receipts Ledger ──────────────────────────────────────── */
.receipts-list { display: flex; flex-direction: column; }

.receipt-row {
  display: grid;
  grid-template-columns: 142px 1fr;
  gap: 14px;
  align-items: start;
  padding: 8.5px 0;
  border-bottom: 1px solid var(--hairline);
}

.receipt-row:first-child { padding-top: 2px; }
.receipt-row:last-child { border-bottom: none; padding-bottom: 2px; }

.receipt-chip {
  font-family: var(--font-mono);
  font-size: 10.2px;
  font-weight: 700;
  color: var(--terracotta-deep);
  background: var(--manila);
  border: 1px solid var(--rule);
  border-left: 3px solid var(--terracotta);
  padding: 4px 7px;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.receipt-chip.tone-neutral {
  color: var(--ink);
  border-left-color: var(--ink);
}

.receipt-chip.tone-positive {
  color: var(--sage);
  border-left-color: var(--sage);
}

.receipt-text {
  font-family: var(--font-sans);
  font-size: 12.2px;
  line-height: 1.45;
  color: var(--ink-soft);
}

.receipt-text strong { color: var(--ink); font-weight: 700; }
.receipt-text .inline-code {
  background: none;
  border: none;
  padding: 0;
  font-weight: 700;
  font-size: 0.94em;
}

/* ── Block: Bar List & Notes ─────────────────────────────────────── */
.bar-list { display: flex; flex-direction: column; gap: 10px; }
.bar-row { display: flex; flex-direction: column; gap: 4px; }
.bar-row-head { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; font-size: 12px; }
.bar-row-label { color: var(--ink-soft); font-weight: 500; }
.bar-row-val { font-family: var(--font-mono); font-size: 11.2px; font-weight: 700; color: var(--ink); white-space: nowrap; }
.bar-row-track { width: 100%; height: 8px; background: var(--bar-paper); border: 1px solid var(--rule); }
.bar-row-fill { height: 100%; background: var(--ink); }
.bar-row-fill.tone-alert { background: var(--terracotta); }
.bar-row-fill.tone-positive { background: var(--sage); }
.bar-row-fill.tone-amber { background: var(--ochre); }
.bar-row-fill.tone-muted { background: var(--bar-muted); }

.notes-list {
  margin: 0;
  padding-left: 16px;
  display: flex;
  flex-direction: column;
  gap: 7px;
  font-size: 12.2px;
  line-height: 1.5;
  color: var(--ink-soft);
}
.notes-list li::marker { color: var(--terracotta); }

/* ── Footer ──────────────────────────────────────────────────────── */
.sheet-footer {
  margin-top: 15px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
}

.footer-provenance {
  font-family: var(--font-mono);
  font-size: 9.8px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--muted);
}

.footer-stamp {
  border: 1.5px solid var(--terracotta);
  background: var(--card);
  color: var(--terracotta);
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  padding: 4px 10px;
  white-space: nowrap;
}

@media (max-width: 900px) {
  .sheet { padding: 16px; }
  .masthead { flex-direction: column; align-items: flex-start; }
  .masthead-hero { text-align: left; }
  .dossier-columns { grid-template-columns: 1fr; }
  .receipt-row { grid-template-columns: 1fr; gap: 6px; }
  .receipt-chip { justify-self: start; }
  .sheet-footer { flex-direction: column; align-items: flex-start; }
}

@media print {
  @page { margin: 10mm; }
  .sheet { max-width: none; padding: 0; }
}
"""


def render_document(spec: dict[str, Any]) -> str:
    """Render a validated report specification in the Field Notebook theme."""
    return build_html_document(
        spec,
        css=CSS,
        callout_ornament=TERRACOTTA_PIN_SVG,
    )
