"""Blueprint theme: cyanotype engineering schematic on Prussian indigo with amber-only callouts.

Visual DNA (from house-style.md Blueprint world):
- Deep indigo/navy cyanotype ground (#0e2240) with dual-tier cyan CAD grid
  (20px minor + 100px major rules) and subtle paper fold-crease sheen
- Outer technical drawing frame with corner registration crosshairs
- Crisp luminous white (#eef7ff) and cyan (#66d4ff) linework, sharp 0px geometry
- Amber (#f5a623) reserved strictly for callouts, alerts, and key highlights
- Technical title-block masthead and engineering revision stamp footer
"""

from __future__ import annotations

from typing import Any

from themes.base import build_html_document

THEME_META: dict[str, Any] = {
    "id": "blueprint",
    "name": "Blueprint",
    "summary": (
        "Prussian indigo cyanotype drawing with major/minor cyan CAD grid, "
        "fold creases, crisp white/cyan line art, and amber-only callouts — "
        "best suited for systems architecture and infrastructure reports."
    ),
    "default_width": 1360,
    "default_height": 920,
}

REG_MARKS = (
    '<div class="bp-crease bp-crease-v" aria-hidden="true"></div>'
    '<div class="bp-crease bp-crease-h" aria-hidden="true"></div>'
    '<span class="bp-mark bp-tl" aria-hidden="true">+</span>'
    '<span class="bp-mark bp-tr" aria-hidden="true">+</span>'
    '<span class="bp-mark bp-bl" aria-hidden="true">+</span>'
    '<span class="bp-mark bp-br" aria-hidden="true">+</span>'
)

CSS = r"""
:root {
  --bp-bg: #0e2240;
  --bp-surface: rgba(11, 27, 52, 0.78);
  --bp-surface-strong: rgba(8, 21, 42, 0.90);
  --bp-grid-minor: rgba(102, 212, 255, 0.08);
  --bp-grid-major: rgba(102, 212, 255, 0.17);
  --white: #eef7ff;
  --cyan: #66d4ff;
  --cyan-soft: #9fd8f2;
  --cyan-dim: rgba(102, 212, 255, 0.34);
  --cyan-hairline: rgba(102, 212, 255, 0.18);
  --amber: #f5a623;
  --amber-tint: rgba(245, 166, 35, 0.12);
  --mint: #5ce6c8;
  --code-bg: rgba(6, 16, 34, 0.92);
  --code-fg: #eef7ff;
  --code-head-bg: rgba(102, 212, 255, 0.11);
  --code-head-fg: #9fd8f2;
  --code-border: rgba(102, 212, 255, 0.42);
  --code-border-positive: #5ce6c8;
  --code-border-alert: #f5a623;
  --code-badge-neutral: #9fd8f2;
  --code-badge-positive: #5ce6c8;
  --code-badge-alert: #f5a623;
  --code-badge-amber: #f5a623;
  --code-out-bg: rgba(4, 11, 24, 0.95);
  --code-out-fg: #5ce6c8;
  --code-hl-bg: rgba(245, 166, 35, 0.14);
  --code-hl-bar: #f5a623;
  --tok-kw: #f5a623;
  --tok-type: #66d4ff;
  --tok-fn: #eef7ff;
  --tok-str: #5ce6c8;
  --tok-num: #ffd166;
  --tok-attr: #9fd8f2;
  --tok-cmt: rgba(159, 216, 242, 0.58);
  --font-sans: 'Inter', 'Helvetica Neue', -apple-system, BlinkMacSystemFont, sans-serif;
  --font-mono: 'JetBrains Mono', 'SF Mono', 'IBM Plex Mono', ui-monospace, Menlo, Consolas, monospace;
}

*, *::before, *::after {
  box-sizing: border-box;
}

html, body {
  margin: 0;
  padding: 0;
  background-color: var(--bp-bg);
  color: var(--white);
  font-family: var(--font-sans);
  -webkit-font-smoothing: antialiased;
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}

body {
  background-image:
    linear-gradient(to right, var(--bp-grid-major) 1px, transparent 1px),
    linear-gradient(to bottom, var(--bp-grid-major) 1px, transparent 1px),
    linear-gradient(to right, var(--bp-grid-minor) 1px, transparent 1px),
    linear-gradient(to bottom, var(--bp-grid-minor) 1px, transparent 1px);
  background-size: 100px 100px, 100px 100px, 20px 20px, 20px 20px;
  min-height: 100vh;
}

.sheet {
  position: relative;
  max-width: 1324px;
  margin: 14px auto;
  padding: 22px 26px 20px;
  border: 1.5px solid var(--cyan-dim);
  outline: 1px solid rgba(102, 212, 255, 0.16);
  outline-offset: 4px;
}

/* Subtle paper fold creases */
.bp-crease {
  position: absolute;
  pointer-events: none;
  z-index: 0;
}

.bp-crease-v {
  top: 0;
  bottom: 0;
  left: 50%;
  width: 2px;
  background: linear-gradient(to right, rgba(255, 255, 255, 0.06), rgba(0, 0, 0, 0.14));
}

.bp-crease-h {
  left: 0;
  right: 0;
  top: 50%;
  height: 2px;
  background: linear-gradient(to bottom, rgba(255, 255, 255, 0.05), rgba(0, 0, 0, 0.12));
}

/* Corner registration crosshairs */
.bp-mark {
  position: absolute;
  font-family: var(--font-mono);
  font-size: 13px;
  line-height: 1;
  color: var(--cyan);
  opacity: 0.7;
  pointer-events: none;
}
.bp-tl { top: 5px; left: 7px; }
.bp-tr { top: 5px; right: 7px; }
.bp-bl { bottom: 5px; left: 7px; }
.bp-br { bottom: 5px; right: 7px; }

/* ── Masthead (Technical Title Block) ────────────────────────────── */
.masthead {
  position: relative;
  z-index: 1;
  background: var(--bp-surface-strong);
  border: 1.5px solid var(--cyan);
  border-top: 3px solid var(--amber);
  padding: 18px 24px 16px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 24px;
}

.masthead-main { min-width: 0; flex: 1; }

.masthead-title {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 0.045em;
  line-height: 1.15;
  text-transform: uppercase;
  color: var(--white);
}

.masthead-title .slash-sep {
  color: var(--cyan);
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
  letter-spacing: 0.055em;
  text-transform: uppercase;
  color: var(--cyan-soft);
}

.masthead-meta .meta-item { white-space: nowrap; }
.masthead-meta .meta-val { color: var(--white); font-weight: 700; }
.masthead-meta .meta-dot { margin: 0 8px; color: var(--cyan-dim); }

.masthead-hero {
  text-align: right;
  flex-shrink: 0;
  padding-left: 20px;
  border-left: 1px solid var(--cyan-dim);
}

.masthead-hero-value {
  font-family: var(--font-mono);
  font-size: 34px;
  font-weight: 800;
  line-height: 1.0;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--amber);
}

.masthead-hero-value.tone-positive { color: var(--cyan); }
.masthead-hero-value.tone-neutral { color: var(--white); }

.masthead-hero-label {
  margin-top: 6px;
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--cyan-soft);
  white-space: nowrap;
}

/* ── Grid Layout ─────────────────────────────────────────────────── */
.grid-stack {
  position: relative;
  z-index: 1;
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

.dossier-col > .panel:last-child { flex: 1; }

/* ── Panel Card ──────────────────────────────────────────────────── */
.panel {
  background: var(--bp-surface);
  border: 1.5px solid var(--cyan);
  display: flex;
  flex-direction: column;
  min-width: 0;
  break-inside: avoid;
}

.panel-header {
  background: rgba(102, 212, 255, 0.13);
  border-bottom: 1px solid var(--cyan);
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
  letter-spacing: 0.075em;
  text-transform: uppercase;
  color: var(--white);
}

.panel-num { color: var(--cyan); }
.panel-sep { color: var(--cyan-dim); }

.panel-tag {
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--amber);
  white-space: nowrap;
}

.panel-tag.tone-neutral { color: var(--cyan-soft); }
.panel-tag.tone-positive { color: var(--cyan); }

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
  background: rgba(102, 212, 255, 0.12);
  border: 1px solid var(--cyan-dim);
  padding: 0 4px;
  color: var(--cyan);
}

/* ── Block: KPI Strip ────────────────────────────────────────────── */
.kpi-strip {
  display: grid;
  border: 1px solid var(--cyan-dim);
  background: rgba(7, 19, 38, 0.55);
}

.kpi-cell {
  padding: 11px 13px 12px;
  min-width: 0;
}

.kpi-cell + .kpi-cell {
  border-left: 1px solid var(--cyan-dim);
}

.kpi-value {
  font-family: var(--font-mono);
  font-size: 27px;
  font-weight: 800;
  line-height: 1.05;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--white);
}

.kpi-value.tone-alert { color: var(--amber); }
.kpi-value.tone-positive { color: var(--cyan); }
.kpi-value.tone-amber { color: var(--amber); }

.kpi-label {
  margin-top: 7px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  line-height: 1.45;
  letter-spacing: 0.045em;
  text-transform: uppercase;
  color: var(--cyan-soft);
}

.kpi-detail {
  margin-top: 2px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  text-transform: uppercase;
  color: rgba(159, 216, 242, 0.72);
}

/* ── Block: Stacked Bar ──────────────────────────────────────────── */
.stacked-bar-block { display: flex; flex-direction: column; gap: 7px; }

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
  color: var(--cyan-soft);
}

.stacked-bar-callout {
  color: var(--amber);
  font-weight: 700;
  white-space: nowrap;
}

.stacked-bar-track {
  display: flex;
  width: 100%;
  height: 14px;
  border: 1px solid var(--cyan);
  overflow: hidden;
  background: rgba(8, 21, 42, 0.85);
}

.stacked-bar-seg {
  height: 100%;
  border-right: 1px solid rgba(14, 34, 64, 0.75);
}
.stacked-bar-seg:last-child { border-right: none; }

.seg-ink { background: var(--white); }
.seg-alert, .seg-accent { background: var(--amber); }
.seg-muted { background: #3b7ea3; }
.seg-positive { background: var(--cyan); }
.seg-amber { background: var(--amber); }
.seg-neutral, .seg-paper {
  background: repeating-linear-gradient(
    -45deg,
    rgba(102, 212, 255, 0.16) 0px,
    rgba(102, 212, 255, 0.16) 2px,
    rgba(8, 21, 42, 0.85) 2px,
    rgba(8, 21, 42, 0.85) 5px
  );
}

.stacked-bar-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  font-family: var(--font-mono);
  font-size: 10.2px;
  color: var(--cyan-soft);
}

.legend-item { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.legend-swatch { width: 8px; height: 8px; display: inline-block; border: 1px solid var(--cyan-dim); flex-shrink: 0; }
.legend-pct { font-weight: 700; color: var(--white); }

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
  letter-spacing: 0.065em;
  text-transform: uppercase;
  color: var(--cyan);
  padding: 4px 0 8px;
  border-bottom: 1px solid var(--cyan-dim);
  text-align: right;
  white-space: nowrap;
}

.cmp-table thead th:first-child { text-align: left; }

.cmp-table tbody td {
  padding: 8px 0;
  border-bottom: 1px solid var(--cyan-hairline);
  vertical-align: middle;
}

.cmp-table tbody tr:last-child td { border-bottom: none; }

.cmp-table tbody td.col-label {
  font-family: var(--font-sans);
  font-size: 12.3px;
  font-weight: 500;
  color: var(--white);
  padding-right: 12px;
}

.cmp-table tbody td.col-val {
  font-family: var(--font-mono);
  font-size: 11.8px;
  font-weight: 500;
  text-align: right;
  white-space: nowrap;
  padding-left: 14px;
  color: var(--cyan-soft);
}

.cmp-table tbody td.tone-bold { font-weight: 700; color: var(--white); }
.cmp-table tbody td.tone-alert { font-weight: 700; color: var(--amber); }
.cmp-table tbody td.tone-positive { font-weight: 700; color: var(--cyan); }
.cmp-table tbody td.tone-amber { font-weight: 700; color: var(--amber); }
.cmp-table tbody td.tone-muted { color: rgba(159, 216, 242, 0.6); }

/* ── Block: Amber Callout ────────────────────────────────────────── */
.callout {
  padding: 11px 14px;
  border: 1px solid rgba(245, 166, 35, 0.45);
  border-left: 3.5px solid var(--amber);
  background: var(--amber-tint);
  font-family: var(--font-mono);
  font-size: 10.8px;
  line-height: 1.56;
  color: var(--white);
  margin-top: auto;
}

.callout.tone-positive {
  border-color: var(--cyan-dim);
  border-left-color: var(--cyan);
  background: rgba(102, 212, 255, 0.10);
}

.callout.tone-neutral {
  border-color: var(--cyan-dim);
  border-left-color: var(--white);
  background: rgba(238, 247, 255, 0.06);
}

.callout-lead {
  font-weight: 800;
  text-transform: uppercase;
  color: var(--amber);
}

.callout.tone-positive .callout-lead { color: var(--cyan); }
.callout.tone-neutral .callout-lead { color: var(--white); }

.callout-quote {
  font-style: italic;
  color: #fde4b0;
}

/* ── Block: Range Shifts ─────────────────────────────────────────── */
.range-shifts { display: flex; flex-direction: column; }

.shift-row {
  padding: 10px 0 11px;
  border-bottom: 1px solid var(--cyan-hairline);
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
  font-size: 12.3px;
  font-weight: 700;
  color: var(--white);
}

.shift-meta { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }

.shift-values {
  font-family: var(--font-mono);
  font-size: 10.8px;
  color: var(--cyan-soft);
  white-space: nowrap;
}

.shift-values .shift-to { color: var(--white); font-weight: 700; }

.shift-delta {
  display: inline-block;
  background: var(--amber);
  color: #0b182e;
  font-family: var(--font-mono);
  font-size: 10.2px;
  font-weight: 800;
  padding: 2px 6px;
  white-space: nowrap;
}

.shift-delta.tone-positive { background: var(--cyan); }

.shift-track-wrap {
  margin-top: 10px;
  position: relative;
  height: 14px;
  display: flex;
  align-items: center;
}

.shift-rail {
  width: 100%;
  height: 1.5px;
  background: var(--cyan-dim);
  position: relative;
}

.shift-span {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  height: 4px;
  background: var(--amber);
}

.shift-span.tone-positive { background: var(--cyan); }
.shift-span.tone-ink { background: var(--white); }

.shift-marker {
  position: absolute;
  top: 50%;
  width: 10px;
  height: 10px;
  transform: translate(-50%, -50%);
}

.shift-marker-from {
  background: var(--bp-bg);
  border: 2px solid var(--cyan);
  z-index: 2;
}

.shift-marker-to {
  background: var(--white);
  border: 2px solid var(--white);
  z-index: 3;
}

.shift-footer {
  margin-top: 10px;
  padding-top: 9px;
  border-top: 1px solid var(--cyan-hairline);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  font-family: var(--font-mono);
  font-size: 9.8px;
  color: var(--cyan-soft);
}

.shift-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 7px; }
.shift-key { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.shift-dot { color: var(--cyan-dim); }
.key-box { width: 8px; height: 8px; display: inline-block; flex-shrink: 0; }
.key-box-from { background: var(--bp-bg); border: 1.5px solid var(--cyan); }
.key-box-to { background: var(--white); }
.shift-verified { color: var(--cyan); white-space: nowrap; }

/* ── Block: Receipts Ledger ──────────────────────────────────────── */
.receipts-list { display: flex; flex-direction: column; }

.receipt-row {
  display: grid;
  grid-template-columns: 142px 1fr;
  gap: 14px;
  align-items: start;
  padding: 8.5px 0;
  border-bottom: 1px solid var(--cyan-hairline);
}

.receipt-row:first-child { padding-top: 2px; }
.receipt-row:last-child { border-bottom: none; padding-bottom: 2px; }

.receipt-chip {
  font-family: var(--font-mono);
  font-size: 10.2px;
  font-weight: 700;
  color: var(--amber);
  background: rgba(245, 166, 35, 0.10);
  border: 1px solid rgba(245, 166, 35, 0.55);
  padding: 3.5px 7px;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.receipt-chip.tone-neutral,
.receipt-chip.tone-positive {
  color: var(--cyan);
  background: rgba(102, 212, 255, 0.10);
  border-color: var(--cyan-dim);
}

.receipt-text {
  font-family: var(--font-sans);
  font-size: 12.1px;
  line-height: 1.45;
  color: var(--cyan-soft);
}

.receipt-text strong { color: var(--white); font-weight: 700; }
.receipt-text .inline-code {
  background: none;
  border: none;
  padding: 0;
  color: var(--cyan);
  font-weight: 700;
}

/* ── Block: Bar List & Notes ─────────────────────────────────────── */
.bar-list { display: flex; flex-direction: column; gap: 10px; }
.bar-row { display: flex; flex-direction: column; gap: 4px; }
.bar-row-head { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; font-size: 12px; }
.bar-row-label { color: var(--white); font-weight: 500; }
.bar-row-val { font-family: var(--font-mono); font-size: 11.2px; font-weight: 700; color: var(--cyan); white-space: nowrap; }
.bar-row-track { width: 100%; height: 8px; background: rgba(7, 19, 38, 0.75); border: 1px solid var(--cyan-dim); }
.bar-row-fill { height: 100%; background: var(--white); }
.bar-row-fill.tone-alert { background: var(--amber); }
.bar-row-fill.tone-positive { background: var(--cyan); }
.bar-row-fill.tone-amber { background: var(--amber); }
.bar-row-fill.tone-muted { background: #3b7ea3; }

.notes-list {
  margin: 0;
  padding-left: 16px;
  display: flex;
  flex-direction: column;
  gap: 7px;
  font-size: 12.1px;
  line-height: 1.5;
  color: var(--cyan-soft);
}
.notes-list li::marker { color: var(--amber); }

/* ── Footer (Engineering Stamp Block) ────────────────────────────── */
.sheet-footer {
  position: relative;
  z-index: 1;
  margin-top: 15px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
}

.footer-provenance {
  font-family: var(--font-mono);
  font-size: 9.8px;
  letter-spacing: 0.065em;
  text-transform: uppercase;
  color: var(--cyan-soft);
}

.footer-stamp {
  border: 1.5px solid var(--cyan);
  background: var(--bp-surface-strong);
  color: var(--white);
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 700;
  letter-spacing: 0.085em;
  text-transform: uppercase;
  padding: 4px 11px;
  white-space: nowrap;
}

@media (max-width: 900px) {
  .sheet { margin: 8px; padding: 14px; }
  .masthead { flex-direction: column; align-items: flex-start; }
  .masthead-hero { text-align: left; padding-left: 0; border-left: none; }
  .dossier-columns { grid-template-columns: 1fr; }
  .receipt-row { grid-template-columns: 1fr; gap: 6px; }
  .receipt-chip { justify-self: start; }
  .sheet-footer { flex-direction: column; align-items: flex-start; }
}

@media print {
  @page { margin: 8mm; }
  .sheet { max-width: none; margin: 0; }
}
"""


def render_document(spec: dict[str, Any]) -> str:
    """Render a validated report specification in the Blueprint theme."""
    return build_html_document(
        spec,
        css=CSS,
        sheet_prefix=REG_MARKS,
    )
