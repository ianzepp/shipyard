"""Whiteboard Marker theme: clean dry-erase board with functional-color marker strokes.

Visual DNA (from house-style.md Whiteboard Marker world):
- Crisp white porcelain dry-erase surface (#fbfcfd) with subtle faint eraser-smudge
  washes and a clean aluminum whiteboard frame border
- Bold dry-erase marker color coding by function:
  - Charcoal-navy (#1a2333) for primary structure
  - Cobalt blue (#1d5fd1) for section framing, headings, and neutral tracks
  - Crimson red (#d12b2b) for alerts, waste, caps, and adverse shifts
  - Forest green (#157f3d) for verified wins and positive deltas
  - Orange-amber (#d97706) for cautions
- Slightly organic rounded marker corners, hand-drawn double-underline hero highlight,
  sticky-note style callouts (#fff8cf), and round dry-erase dot dumbbell markers
"""

from __future__ import annotations

from typing import Any

from themes.base import build_html_document

THEME_META: dict[str, Any] = {
    "id": "whiteboard-marker",
    "name": "Whiteboard Marker",
    "summary": (
        "Clean porcelain dry-erase whiteboard with faint eraser washes, bold "
        "functional-color marker coding (cobalt, crimson, forest green, amber), "
        "organic marker borders, and sticky-note callouts."
    ),
    "default_width": 1360,
    "default_height": 920,
}

CSS = r"""
:root {
  --board: #fbfcfd;
  --tray-frame: #cfd6e0;
  --surface: #ffffff;
  --ink: #1a2333;
  --ink-soft: #2e3a4e;
  --muted: #606d80;
  --hairline: #e4e9f0;
  --rule: #cbd4e1;
  --blue: #1d5fd1;
  --blue-tint: #eef4ff;
  --red: #d12b2b;
  --red-tint: #fef0f0;
  --green: #157f3d;
  --green-tint: #edf9f1;
  --amber: #d97706;
  --sticky: #fff9d2;
  --sticky-edge: #ebd777;
  --bar-muted: #94a3b8;
  --bar-paper: #eef2f6;
  --code-bg: #f4f7fb;
  --code-fg: #1a2333;
  --code-head-bg: #e8eef6;
  --code-head-fg: #2e3a4e;
  --code-border: #cbd4e1;
  --code-border-positive: #157f3d;
  --code-border-alert: #d12b2b;
  --code-badge-neutral: #475569;
  --code-badge-positive: #157f3d;
  --code-badge-alert: #d12b2b;
  --code-badge-amber: #b45309;
  --code-out-bg: #edf4ff;
  --code-out-fg: #1d5fd1;
  --code-hl-bg: #fff9d2;
  --code-hl-bar: #d97706;
  --code-ln: #94a3b8;
  --tok-kw: #d12b2b;
  --tok-type: #1d5fd1;
  --tok-fn: #6d28d9;
  --tok-str: #157f3d;
  --tok-num: #b45309;
  --tok-attr: #0369a1;
  --tok-cmt: #64748b;
  --font-sans: 'Inter', 'Helvetica Neue', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  --font-mono: 'JetBrains Mono', 'SF Mono', 'IBM Plex Mono', ui-monospace, Menlo, Consolas, monospace;
}

*, *::before, *::after {
  box-sizing: border-box;
}

html, body {
  margin: 0;
  padding: 0;
  background-color: #edf1f5;
  color: var(--ink);
  font-family: var(--font-sans);
  -webkit-font-smoothing: antialiased;
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}

.sheet {
  max-width: 1324px;
  margin: 14px auto;
  padding: 24px 28px 22px;
  background-color: var(--board);
  background-image:
    radial-gradient(ellipse 320px 160px at 18% 12%, rgba(29, 95, 209, 0.035) 0%, transparent 70%),
    radial-gradient(ellipse 280px 140px at 84% 86%, rgba(209, 43, 43, 0.028) 0%, transparent 72%),
    radial-gradient(ellipse 240px 110px at 54% 48%, rgba(26, 35, 51, 0.022) 0%, transparent 70%);
  border: 2px solid var(--tray-frame);
  border-radius: 10px;
  box-shadow: inset 0 1px 0 #ffffff, 0 4px 14px rgba(26, 35, 51, 0.06);
}

/* ── Masthead ────────────────────────────────────────────────────── */
.masthead {
  padding: 4px 4px 16px;
  border-bottom: 2.5px solid var(--ink);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 24px;
}

.masthead-main { min-width: 0; flex: 1; }

.masthead-title {
  margin: 0;
  font-family: var(--font-sans);
  font-size: 27px;
  font-weight: 800;
  letter-spacing: -0.01em;
  line-height: 1.12;
  text-transform: uppercase;
  color: var(--ink);
}

.masthead-title .slash-sep {
  color: var(--blue);
  padding: 0 3px;
}

.masthead-meta {
  margin-top: 9px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 0;
  font-family: var(--font-mono);
  font-size: 10.8px;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--muted);
}

.masthead-meta .meta-item { white-space: nowrap; }
.masthead-meta .meta-val { color: var(--blue); font-weight: 700; }
.masthead-meta .meta-dot { margin: 0 8px; color: var(--rule); }

/* Hand-circled / marker-boxed Hero KPI */
.masthead-hero {
  text-align: right;
  flex-shrink: 0;
  border: 2.5px solid var(--red);
  border-radius: 14px 18px 15px 17px;
  background: var(--red-tint);
  padding: 9px 18px;
}

.masthead-hero-value {
  font-family: var(--font-sans);
  font-size: 34px;
  font-weight: 800;
  line-height: 1.0;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--red);
}

.masthead-hero-value.tone-positive { color: var(--green); }
.masthead-hero-value.tone-neutral { color: var(--blue); }
.masthead-hero-value.tone-amber { color: var(--amber); }

.masthead-hero-label {
  margin-top: 5px;
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--ink-soft);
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

.dossier-col > .panel:last-child { flex: 1; }

/* ── Panel Card (Marker-Outlined Zone) ───────────────────────────── */
.panel {
  background: rgba(255, 255, 255, 0.88);
  border: 2px solid var(--ink);
  border-radius: 9px 11px 8px 10px;
  display: flex;
  flex-direction: column;
  min-width: 0;
  break-inside: avoid;
}

.panel-header {
  background: var(--blue-tint);
  border-bottom: 2px solid var(--blue);
  border-radius: 7px 9px 0 0;
  padding: 9px 15px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.panel-title {
  margin: 0;
  font-family: var(--font-sans);
  font-size: 12.2px;
  font-weight: 800;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--blue);
}

.panel-num {
  display: inline-block;
  background: var(--blue);
  color: #ffffff;
  font-family: var(--font-mono);
  font-size: 10.5px;
  padding: 1px 6px;
  border-radius: 999px;
  margin-right: 4px;
}

.panel-sep { display: none; }

.panel-tag {
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 700;
  letter-spacing: 0.055em;
  text-transform: uppercase;
  color: var(--red);
  background: #ffffff;
  border: 1.5px solid var(--red);
  border-radius: 999px;
  padding: 1.5px 8px;
  white-space: nowrap;
}

.panel-tag.tone-neutral {
  color: var(--blue);
  border-color: var(--blue);
}

.panel-tag.tone-positive {
  color: var(--green);
  border-color: var(--green);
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
  background: var(--blue-tint);
  border: 1px solid rgba(29, 95, 209, 0.25);
  border-radius: 4px;
  padding: 0 4px;
  color: var(--blue);
}

/* ── Block: KPI Strip ────────────────────────────────────────────── */
.kpi-strip {
  display: grid;
  border: 1.5px dashed var(--rule);
  border-radius: 8px;
  background: var(--board);
}

.kpi-cell {
  padding: 11px 13px 12px;
  min-width: 0;
}

.kpi-cell + .kpi-cell {
  border-left: 1.5px dashed var(--rule);
}

.kpi-value {
  font-family: var(--font-sans);
  font-size: 28px;
  font-weight: 800;
  line-height: 1.05;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
  color: var(--blue);
}

.kpi-value.tone-alert { color: var(--red); }
.kpi-value.tone-positive { color: var(--green); }
.kpi-value.tone-amber { color: var(--amber); }

.kpi-label {
  margin-top: 7px;
  font-family: var(--font-mono);
  font-size: 9.6px;
  line-height: 1.45;
  letter-spacing: 0.03em;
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
.stacked-bar-block { display: flex; flex-direction: column; gap: 7px; }

.stacked-bar-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.045em;
  text-transform: uppercase;
  color: var(--muted);
}

.stacked-bar-callout {
  color: var(--red);
  white-space: nowrap;
}

.stacked-bar-track {
  display: flex;
  width: 100%;
  height: 15px;
  border: 2px solid var(--ink);
  border-radius: 6px;
  overflow: hidden;
  background: var(--bar-paper);
}

.stacked-bar-seg { height: 100%; }
.seg-ink { background: var(--blue); }
.seg-alert, .seg-accent { background: var(--red); }
.seg-muted { background: var(--bar-muted); }
.seg-neutral, .seg-paper { background: var(--bar-paper); }
.seg-positive { background: var(--green); }
.seg-amber { background: var(--amber); }

.stacked-bar-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  font-family: var(--font-mono);
  font-size: 10.3px;
  color: var(--ink-soft);
}

.legend-item { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.legend-swatch { width: 9px; height: 9px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
.legend-swatch.seg-neutral, .legend-swatch.seg-paper { border: 1.5px solid var(--muted); }
.legend-pct { font-weight: 700; color: var(--ink); }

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
  letter-spacing: 0.055em;
  text-transform: uppercase;
  color: var(--blue);
  padding: 4px 0 8px;
  border-bottom: 2px solid var(--blue-tint);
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
.cmp-table tbody td.tone-alert { font-weight: 700; color: var(--red); }
.cmp-table tbody td.tone-positive { font-weight: 700; color: var(--green); }
.cmp-table tbody td.tone-amber { font-weight: 700; color: var(--amber); }
.cmp-table tbody td.tone-muted { color: var(--muted); }

/* ── Block: Sticky-Note Callout ──────────────────────────────────── */
.callout {
  padding: 12px 15px;
  background: var(--sticky);
  border: 1.5px solid var(--sticky-edge);
  border-left: 4px solid var(--red);
  border-radius: 3px 6px 6px 3px;
  box-shadow: 2px 3px 6px rgba(26, 35, 51, 0.07);
  font-family: var(--font-mono);
  font-size: 10.8px;
  line-height: 1.56;
  color: var(--ink);
  margin-top: auto;
}

.callout.tone-positive {
  background: var(--green-tint);
  border-color: rgba(21, 127, 61, 0.35);
  border-left-color: var(--green);
}

.callout.tone-neutral {
  background: var(--blue-tint);
  border-color: rgba(29, 95, 209, 0.3);
  border-left-color: var(--blue);
}

.callout-lead {
  font-weight: 800;
  text-transform: uppercase;
  color: var(--red);
}

.callout.tone-positive .callout-lead { color: var(--green); }
.callout.tone-neutral .callout-lead { color: var(--blue); }

.callout-quote {
  font-style: italic;
  color: var(--ink-soft);
}

/* ── Block: Range Shifts (Marker Dots) ───────────────────────────── */
.range-shifts { display: flex; flex-direction: column; }

.shift-row {
  padding: 10px 0 11px;
  border-bottom: 1px dashed var(--hairline);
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

.shift-meta { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }

.shift-values {
  font-family: var(--font-mono);
  font-size: 10.8px;
  color: var(--muted);
  white-space: nowrap;
}

.shift-values .shift-to { color: var(--green); font-weight: 700; }

.shift-delta {
  display: inline-block;
  background: var(--green);
  color: #ffffff;
  font-family: var(--font-mono);
  font-size: 10.2px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
  white-space: nowrap;
}

.shift-delta.tone-alert { background: var(--red); }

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
  background: var(--hairline);
  border-radius: 999px;
  position: relative;
}

.shift-span {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  height: 5px;
  border-radius: 999px;
  background: var(--blue);
}

.shift-span.tone-positive { background: var(--green); }
.shift-span.tone-ink { background: var(--ink); }

.shift-marker {
  position: absolute;
  top: 50%;
  width: 11px;
  height: 11px;
  border-radius: 50%;
  transform: translate(-50%, -50%);
}

.shift-marker-from {
  background: #ffffff;
  border: 2.5px solid var(--muted);
  z-index: 2;
}

.shift-marker-to {
  background: var(--green);
  border: 2px solid var(--green);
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
.key-box { width: 9px; height: 9px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
.key-box-from { background: #ffffff; border: 2px solid var(--muted); }
.key-box-to { background: var(--green); }
.shift-verified { color: var(--green); font-weight: 700; white-space: nowrap; }

/* ── Block: Receipts Ledger ──────────────────────────────────────── */
.receipts-list { display: flex; flex-direction: column; }

.receipt-row {
  display: grid;
  grid-template-columns: 142px 1fr;
  gap: 14px;
  align-items: start;
  padding: 8.5px 0;
  border-bottom: 1px dashed var(--hairline);
}

.receipt-row:first-child { padding-top: 2px; }
.receipt-row:last-child { border-bottom: none; padding-bottom: 2px; }

.receipt-chip {
  font-family: var(--font-mono);
  font-size: 10.2px;
  font-weight: 700;
  color: var(--red);
  background: var(--red-tint);
  border: 1.5px solid rgba(209, 43, 43, 0.45);
  border-radius: 6px;
  padding: 3.5px 8px;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.receipt-chip.tone-neutral {
  color: var(--blue);
  background: var(--blue-tint);
  border-color: rgba(29, 95, 209, 0.4);
}

.receipt-chip.tone-positive {
  color: var(--green);
  background: var(--green-tint);
  border-color: rgba(21, 127, 61, 0.4);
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
  color: var(--blue);
  font-weight: 700;
}

/* ── Block: Bar List & Notes ─────────────────────────────────────── */
.bar-list { display: flex; flex-direction: column; gap: 10px; }
.bar-row { display: flex; flex-direction: column; gap: 4px; }
.bar-row-head { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; font-size: 12px; }
.bar-row-label { color: var(--ink-soft); font-weight: 500; }
.bar-row-val { font-family: var(--font-mono); font-size: 11.2px; font-weight: 700; color: var(--ink); white-space: nowrap; }
.bar-row-track { width: 100%; height: 9px; background: var(--bar-paper); border-radius: 999px; overflow: hidden; }
.bar-row-fill { height: 100%; border-radius: 999px; background: var(--blue); }
.bar-row-fill.tone-alert { background: var(--red); }
.bar-row-fill.tone-positive { background: var(--green); }
.bar-row-fill.tone-amber { background: var(--amber); }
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
.notes-list li::marker { color: var(--blue); }

/* ── Footer ──────────────────────────────────────────────────────── */
.sheet-footer {
  margin-top: 16px;
  padding-top: 10px;
  border-top: 1.5px dashed var(--rule);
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
  color: var(--muted);
}

.footer-stamp {
  border: 2px solid var(--blue);
  background: var(--blue-tint);
  color: var(--blue);
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 800;
  letter-spacing: 0.075em;
  text-transform: uppercase;
  border-radius: 999px;
  padding: 4px 12px;
  white-space: nowrap;
}

@media (max-width: 900px) {
  .sheet { margin: 8px; padding: 16px; }
  .masthead { flex-direction: column; align-items: flex-start; }
  .masthead-hero { text-align: left; }
  .dossier-columns { grid-template-columns: 1fr; }
  .receipt-row { grid-template-columns: 1fr; gap: 6px; }
  .receipt-chip { justify-self: start; }
  .sheet-footer { flex-direction: column; align-items: flex-start; }
}

@media print {
  @page { margin: 8mm; }
  html, body { background: var(--board); }
  .sheet { max-width: none; margin: 0; box-shadow: none; }
}
"""


def render_document(spec: dict[str, Any]) -> str:
    """Render a validated report specification in the Whiteboard Marker theme."""
    return build_html_document(
        spec,
        css=CSS,
    )
