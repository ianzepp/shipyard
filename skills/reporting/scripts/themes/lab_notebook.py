"""Lab Notebook theme: monochromatic sepia/graphite researcher's journal on aged parchment.

Visual DNA (inspired by qrstatic lab-notebook slides & house-style.md):
- Warm aged parchment stock (#f1e9d7) with faint horizontal notebook ruling,
  delicate margin line, subtle worn vignette, and a faint coffee-ring stain
- Strictly monochromatic dark sepia ink (#2a2017) & graphite (#695b4b) — no bright color
- Double-underlined all-caps drafted title, dashed notebook dividers, sketched
  ink borders with subtle paper shadow
- Hatched/stippled monochromatic stacked bars so segments remain legible without color
- Pinned callout note card with SVG pushpin and monospace receipt snippets
"""

from __future__ import annotations

from typing import Any

from themes.base import build_html_document

THEME_META: dict[str, Any] = {
    "id": "lab-notebook",
    "name": "Lab Notebook",
    "summary": (
        "Monochromatic dark sepia ink and graphite on warm aged ruled parchment "
        "with double-underlined headings, hatched monochrome bars, pinned note "
        "cards, and dense margin-annotation craft."
    ),
    "default_width": 1360,
    "default_height": 900,
}

PUSHPIN_SVG = (
    '<svg class="pushpin" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">'
    '<circle cx="12" cy="9" r="5.5" fill="#2a2017" stroke="#f7f1e3" stroke-width="1.5"/>'
    '<circle cx="10.4" cy="7.5" r="1.4" fill="#a89882"/>'
    '<path d="M12 14.5 L12 22" stroke="#2a2017" stroke-width="1.8" stroke-linecap="round"/>'
    "</svg>"
)

COFFEE_STAIN_SVG = (
    '<svg class="coffee-ring" viewBox="0 0 180 180" width="180" height="180" aria-hidden="true">'
    '<circle cx="90" cy="90" r="68" fill="none" stroke="#8c6d46" stroke-width="5" opacity="0.075"/>'
    '<circle cx="92" cy="88" r="64" fill="none" stroke="#6f5230" stroke-width="2" opacity="0.065"/>'
    '<circle cx="88" cy="92" r="71" fill="none" stroke="#a07f54" stroke-width="1.5" opacity="0.05"/>'
    "</svg>"
)

CSS = r"""
:root {
  --parchment: #f1e9d7;
  --parchment-light: #f8f2e4;
  --parchment-deep: #e6dac2;
  --rule-line: rgba(98, 79, 55, 0.13);
  --margin-line: rgba(112, 74, 52, 0.22);
  --ink: #2a2017;
  --ink-soft: #3d3024;
  --graphite: #685948;
  --graphite-light: #8d7e6c;
  --hairline: rgba(42, 32, 23, 0.18);
  --border-ink: #382b1f;
  --code-bg: #ebe1cc;
  --code-fg: #2a2017;
  --code-head-bg: #e1d4ba;
  --code-head-fg: #2a2017;
  --code-border: #382b1f;
  --code-border-positive: #2a2017;
  --code-border-alert: #2a2017;
  --code-badge-neutral: #58493a;
  --code-badge-positive: #2a2017;
  --code-badge-alert: #2a2017;
  --code-badge-amber: #4b3d2f;
  --code-out-bg: #e3d7be;
  --code-out-fg: #2a2017;
  --code-hl-bg: rgba(42, 32, 23, 0.08);
  --code-hl-bar: #2a2017;
  --code-ln: #8d7e6c;
  --tok-kw: #1d150e;
  --tok-type: #3d3024;
  --tok-fn: #2a2017;
  --tok-str: #534435;
  --tok-num: #2a2017;
  --tok-attr: #4a3b2c;
  --tok-cmt: #766756;
  --font-serif: 'Iowan Old Style', 'Palatino Linotype', 'Book Antiqua', Georgia, serif;
  --font-sans: 'Avenir Next', 'Helvetica Neue', -apple-system, BlinkMacSystemFont, sans-serif;
  --font-mono: 'JetBrains Mono', 'SF Mono', 'IBM Plex Mono', ui-monospace, Menlo, Consolas, monospace;
}

*, *::before, *::after {
  box-sizing: border-box;
}

html, body {
  margin: 0;
  padding: 0;
  background-color: var(--parchment);
  color: var(--ink);
  font-family: var(--font-sans);
  -webkit-font-smoothing: antialiased;
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}

body {
  background-image:
    radial-gradient(ellipse at 15% 10%, rgba(255, 250, 236, 0.55) 0%, transparent 55%),
    radial-gradient(ellipse at 92% 94%, rgba(145, 114, 72, 0.14) 0%, transparent 50%),
    repeating-linear-gradient(
      to bottom,
      transparent 0px,
      transparent 23px,
      var(--rule-line) 23px,
      var(--rule-line) 24px
    );
  min-height: 100vh;
}

.sheet {
  position: relative;
  max-width: 1320px;
  margin: 0 auto;
  padding: 26px 32px 24px 44px;
  overflow: hidden;
}

/* Faint notebook left margin vertical rule */
.sheet::before {
  content: "";
  position: absolute;
  top: 0;
  bottom: 0;
  left: 24px;
  width: 2px;
  border-left: 1px solid var(--margin-line);
  border-right: 1px solid rgba(112, 74, 52, 0.10);
  pointer-events: none;
}

.coffee-ring {
  position: absolute;
  top: -28px;
  right: 210px;
  pointer-events: none;
  z-index: 0;
}

/* ── Masthead ────────────────────────────────────────────────────── */
.masthead {
  position: relative;
  z-index: 1;
  background: rgba(248, 242, 228, 0.86);
  border: 1.5px solid var(--border-ink);
  border-radius: 3px 5px 4px 3px;
  box-shadow: 3px 3px 0 rgba(42, 32, 23, 0.14);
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
  font-family: var(--font-mono);
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 0.04em;
  line-height: 1.18;
  text-transform: uppercase;
  color: var(--ink);
  display: inline-block;
  padding-bottom: 5px;
  border-bottom: 3px double var(--ink);
}

.masthead-title .slash-sep {
  color: var(--graphite);
  padding: 0 4px;
}

.masthead-meta {
  margin-top: 10px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 0;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--graphite);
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
  color: var(--graphite-light);
}

.masthead-hero {
  text-align: right;
  flex-shrink: 0;
  border: 1.5px dashed var(--border-ink);
  background: var(--parchment);
  padding: 10px 16px;
  border-radius: 3px;
}

.masthead-hero-value {
  font-family: var(--font-mono);
  font-size: 32px;
  font-weight: 800;
  line-height: 1.0;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
  text-decoration: underline;
  text-decoration-style: double;
  text-underline-offset: 4px;
}

.masthead-hero-label {
  margin-top: 8px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--graphite);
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

.dossier-col > .panel:last-child {
  flex: 1;
}

/* ── Panel Card ──────────────────────────────────────────────────── */
.panel {
  background: rgba(248, 242, 228, 0.90);
  border: 1.5px solid var(--border-ink);
  border-radius: 3px 4px 3px 5px;
  box-shadow: 2.5px 2.5px 0 rgba(42, 32, 23, 0.13);
  display: flex;
  flex-direction: column;
  min-width: 0;
  break-inside: avoid;
}

.panel-header {
  background: var(--parchment-deep);
  border-bottom: 1.5px dashed var(--border-ink);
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
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--ink);
}

.panel-num {
  display: inline-block;
  border: 1px solid var(--border-ink);
  padding: 0 4px;
  background: var(--parchment-light);
  margin-right: 2px;
}

.panel-sep {
  color: var(--graphite);
}

.panel-tag {
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--ink-soft);
  border: 1px solid var(--graphite);
  padding: 1px 6px;
  background: var(--parchment-light);
  white-space: nowrap;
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
  background: var(--parchment-deep);
  border: 1px solid rgba(42, 32, 23, 0.25);
  padding: 0px 4px;
  color: var(--ink);
}

/* ── Block: KPI Strip ────────────────────────────────────────────── */
.kpi-strip {
  display: grid;
  border: 1.5px solid var(--border-ink);
  background: var(--parchment-light);
  border-radius: 2px;
}

.kpi-cell {
  padding: 11px 13px 12px;
  min-width: 0;
}

.kpi-cell + .kpi-cell {
  border-left: 1px dashed var(--border-ink);
}

.kpi-value {
  font-family: var(--font-mono);
  font-size: 26px;
  font-weight: 800;
  line-height: 1.05;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
}

/* Pure monochrome emphasis: alert gets crisp double-underline, positive gets solid underline */
.kpi-value.tone-alert {
  text-decoration: underline;
  text-decoration-style: double;
  text-underline-offset: 4px;
}

.kpi-value.tone-positive {
  text-decoration: underline;
  text-underline-offset: 4px;
}

.kpi-label {
  margin-top: 8px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  line-height: 1.45;
  letter-spacing: 0.03em;
  text-transform: uppercase;
  color: var(--ink-soft);
}

.kpi-detail {
  margin-top: 2px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: var(--graphite);
  text-transform: uppercase;
}

/* ── Block: Stacked Bar (Monochrome Hatching) ────────────────────── */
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
  color: var(--ink-soft);
}

.stacked-bar-callout {
  color: var(--ink);
  border-bottom: 1px solid var(--ink);
  white-space: nowrap;
}

.stacked-bar-track {
  display: flex;
  width: 100%;
  height: 15px;
  border: 1.5px solid var(--ink);
  overflow: hidden;
  background: var(--parchment-light);
}

.stacked-bar-seg {
  height: 100%;
  border-right: 1px solid rgba(42, 32, 23, 0.55);
}

.stacked-bar-seg:last-child {
  border-right: none;
}

/* Distinct monochrome ink patterns so every segment reads clearly without color */
.seg-ink {
  background: var(--ink);
}

.seg-alert, .seg-accent {
  background: repeating-linear-gradient(
    -45deg,
    var(--ink) 0px,
    var(--ink) 2.5px,
    var(--parchment-light) 2.5px,
    var(--parchment-light) 5px
  );
}

.seg-muted {
  background: repeating-linear-gradient(
    90deg,
    var(--graphite) 0px,
    var(--graphite) 1.5px,
    var(--parchment-deep) 1.5px,
    var(--parchment-deep) 4px
  );
}

.seg-positive {
  background: #4e4031;
}

.seg-amber {
  background: repeating-linear-gradient(
    45deg,
    #524334 0px,
    #524334 2px,
    var(--parchment) 2px,
    var(--parchment) 5px
  );
}

.seg-neutral, .seg-paper {
  background: var(--parchment-light);
}

.stacked-bar-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  font-family: var(--font-mono);
  font-size: 10.2px;
  color: var(--ink-soft);
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
}

.legend-swatch {
  width: 10px;
  height: 10px;
  display: inline-block;
  border: 1px solid var(--ink);
  flex-shrink: 0;
}

.legend-pct {
  font-weight: 800;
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
  color: var(--graphite);
  padding: 4px 0 8px;
  border-bottom: 1.5px solid var(--border-ink);
  text-align: right;
  white-space: nowrap;
}

.cmp-table thead th:first-child {
  text-align: left;
}

.cmp-table tbody td {
  padding: 8px 0;
  border-bottom: 1px dotted rgba(42, 32, 23, 0.28);
  vertical-align: middle;
}

.cmp-table tbody tr:last-child td {
  border-bottom: none;
}

.cmp-table tbody td.col-label {
  font-family: var(--font-serif);
  font-size: 13px;
  font-weight: 500;
  color: var(--ink);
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

.cmp-table tbody td.tone-bold {
  font-weight: 800;
  color: var(--ink);
}

.cmp-table tbody td.tone-alert {
  font-weight: 800;
  color: var(--ink);
  text-decoration: underline;
  text-decoration-style: dashed;
  text-underline-offset: 3px;
}

.cmp-table tbody td.tone-positive {
  font-weight: 800;
  color: var(--ink);
}

.cmp-table tbody td.tone-positive::before {
  content: "✓ ";
  font-weight: 700;
}

.cmp-table tbody td.tone-muted {
  color: var(--graphite);
}

/* ── Block: Pinned Note Callout ──────────────────────────────────── */
.callout {
  position: relative;
  padding: 14px 15px 12px;
  border: 1.5px solid var(--border-ink);
  background: var(--parchment);
  box-shadow: 2px 2px 0 rgba(42, 32, 23, 0.16);
  font-family: var(--font-mono);
  font-size: 10.8px;
  line-height: 1.55;
  color: var(--ink-soft);
  margin-top: auto;
}

.pushpin {
  position: absolute;
  top: -9px;
  left: 50%;
  transform: translateX(-50%);
}

.callout-lead {
  font-weight: 800;
  text-transform: uppercase;
  color: var(--ink);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.callout-quote {
  font-family: var(--font-serif);
  font-style: italic;
  font-size: 12px;
  color: var(--ink);
}

/* ── Block: Range Shifts ─────────────────────────────────────────── */
.range-shifts {
  display: flex;
  flex-direction: column;
}

.shift-row {
  padding: 10px 0 11px;
  border-bottom: 1px dotted rgba(42, 32, 23, 0.28);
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
  font-family: var(--font-serif);
  font-size: 13px;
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
  color: var(--graphite);
  white-space: nowrap;
}

.shift-values .shift-to {
  color: var(--ink);
  font-weight: 800;
}

.shift-delta {
  display: inline-block;
  background: var(--ink);
  color: var(--parchment-light);
  font-family: var(--font-mono);
  font-size: 10.2px;
  font-weight: 700;
  padding: 2px 6px;
  border-radius: 2px;
  white-space: nowrap;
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
  height: 1.5px;
  border-top: 1.5px dashed rgba(42, 32, 23, 0.35);
  position: relative;
}

.shift-span {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  height: 4px;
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
  background: var(--parchment-light);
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
  border-top: 1px dashed rgba(42, 32, 23, 0.32);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  font-family: var(--font-mono);
  font-size: 9.8px;
  color: var(--graphite);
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
  color: var(--graphite-light);
}

.key-box {
  width: 8px;
  height: 8px;
  display: inline-block;
  flex-shrink: 0;
}

.key-box-from {
  background: var(--parchment-light);
  border: 1.5px solid var(--ink);
}

.key-box-to {
  background: var(--ink);
}

.shift-verified {
  color: var(--graphite);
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
  gap: 13px;
  align-items: start;
  padding: 8.5px 0;
  border-bottom: 1px dotted rgba(42, 32, 23, 0.28);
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
  font-size: 10.2px;
  font-weight: 700;
  color: var(--ink);
  background: var(--parchment);
  border: 1px solid var(--border-ink);
  border-top: 3px solid var(--border-ink);
  padding: 3.5px 7px;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.receipt-text {
  font-family: var(--font-serif);
  font-size: 12.6px;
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
  border-bottom: 1px dotted var(--ink);
  padding: 0;
  font-weight: 700;
  font-size: 0.9em;
}

/* ── Block: Bar List & Notes ─────────────────────────────────────── */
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
  font-size: 12.5px;
}

.bar-row-label {
  font-family: var(--font-serif);
  color: var(--ink);
}

.bar-row-val {
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  color: var(--ink);
  white-space: nowrap;
}

.bar-row-track {
  width: 100%;
  height: 9px;
  background: var(--parchment-light);
  border: 1px solid var(--border-ink);
}

.bar-row-fill {
  height: 100%;
  background: var(--ink);
}

.bar-row-fill.tone-alert {
  background: repeating-linear-gradient(
    -45deg,
    var(--ink) 0px,
    var(--ink) 3px,
    var(--parchment-light) 3px,
    var(--parchment-light) 6px
  );
}

.notes-list {
  margin: 0;
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: 7px;
  font-family: var(--font-serif);
  font-size: 12.6px;
  line-height: 1.5;
  color: var(--ink-soft);
}

/* ── Footer ──────────────────────────────────────────────────────── */
.sheet-footer {
  position: relative;
  z-index: 1;
  margin-top: 15px;
  padding-top: 8px;
  border-top: 1px dashed rgba(42, 32, 23, 0.35);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
}

.footer-provenance {
  font-family: var(--font-mono);
  font-size: 9.8px;
  letter-spacing: 0.055em;
  text-transform: uppercase;
  color: var(--graphite);
}

.footer-stamp {
  border: 1.5px solid var(--border-ink);
  background: var(--parchment-light);
  color: var(--ink);
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  padding: 4px 10px;
  white-space: nowrap;
}

@media (max-width: 900px) {
  .sheet { padding: 16px 16px 16px 28px; }
  .masthead { flex-direction: column; align-items: flex-start; }
  .masthead-hero { text-align: left; }
  .dossier-columns { grid-template-columns: 1fr; }
  .receipt-row { grid-template-columns: 1fr; gap: 6px; }
  .receipt-chip { justify-self: start; }
  .sheet-footer { flex-direction: column; align-items: flex-start; }
}

@media print {
  @page { margin: 10mm; }
  .sheet { max-width: none; padding: 8px 12px 8px 26px; }
}
"""


def render_document(spec: dict[str, Any]) -> str:
    """Render a validated report specification in the Lab Notebook theme."""
    return build_html_document(
        spec,
        css=CSS,
        sheet_prefix=COFFEE_STAIN_SVG,
        callout_ornament=PUSHPIN_SVG,
        title_sep="—",
    )
