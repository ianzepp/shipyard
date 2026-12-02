"""Studio Dark theme: carbon-obsidian developer release & syntax showcase dossier.

Visual DNA:
- Deep carbon-obsidian canvas (#0a0d12) with subtle 22px micro-dot matrix and top ambient glow
- Elevated graphite-slate panels (#111620) framed by crisp 1px #232c3d hairlines and specular top edge
- Luminous alabaster ink (#f1f5f9), electric coral-vermilion accent (#ff6b4a), and emerald wins (#34d399)
- First-class dark IDE code surfaces (#080b10) with high-contrast syntax coloring for language releases,
  compiler benchmarks, SDK changelogs, and dark-feed social sharing (X, GitHub, Discord)
"""

from __future__ import annotations

from typing import Any

from themes.base import build_html_document

THEME_META: dict[str, Any] = {
    "id": "studio-dark",
    "name": "Studio Dark",
    "summary": (
        "Carbon-obsidian developer studio canvas with elevated slate cards, "
        "luminous syntax highlighting, coral-vermilion accents, and emerald "
        "wins — built for language launches, SDK releases, and dark feeds."
    ),
    "default_width": 1360,
    "default_height": 900,
}

STUDIO_CHROME = (
    '<div class="studio-glow" aria-hidden="true"></div>'
)

CSS = r"""
:root {
  --bg: #0a0d12;
  --surface: #111620;
  --surface-elevated: #161d2a;
  --border: #232c3d;
  --border-strong: #324059;
  --hairline: rgba(148, 163, 184, 0.13);
  --dot: rgba(148, 163, 184, 0.11);
  --ink: #f1f5f9;
  --ink-soft: #cbd5e1;
  --muted: #8b9bb4;
  --accent: #ff6b4a;
  --accent-tint: rgba(255, 107, 74, 0.11);
  --positive: #34d399;
  --positive-tint: rgba(52, 211, 153, 0.11);
  --amber: #f59e0b;
  --amber-tint: rgba(245, 158, 11, 0.12);
  --sky: #38bdf8;
  --code-bg: #070a0f;
  --code-fg: #e6edf3;
  --code-head-bg: #0d121b;
  --code-head-fg: #9fb0c9;
  --code-border: #232c3d;
  --code-border-positive: rgba(52, 211, 153, 0.65);
  --code-border-alert: rgba(255, 107, 74, 0.65);
  --code-badge-neutral: #9fb0c9;
  --code-badge-positive: #34d399;
  --code-badge-alert: #ff6b4a;
  --code-badge-amber: #fbbf24;
  --code-out-bg: #05070b;
  --code-out-fg: #34d399;
  --code-hl-bg: rgba(56, 189, 248, 0.11);
  --code-hl-bar: #38bdf8;
  --code-ln: rgba(139, 155, 180, 0.42);
  --tok-kw: #ff7b72;
  --tok-type: #79c0ff;
  --tok-fn: #d2a8ff;
  --tok-str: #a5d6ff;
  --tok-num: #ffa657;
  --tok-attr: #f2cc60;
  --tok-cmt: #6e7f99;
  --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', 'Segoe UI', sans-serif;
  --font-mono: 'JetBrains Mono', 'SF Mono', 'IBM Plex Mono', ui-monospace, Menlo, Consolas, monospace;
}

*, *::before, *::after {
  box-sizing: border-box;
}

html, body {
  margin: 0;
  padding: 0;
  background-color: var(--bg);
  color: var(--ink);
  font-family: var(--font-sans);
  -webkit-font-smoothing: antialiased;
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}

body {
  background-image: radial-gradient(circle, var(--dot) 1px, transparent 1px);
  background-size: 22px 22px;
  min-height: 100vh;
}

.sheet {
  position: relative;
  max-width: 1324px;
  margin: 0 auto;
  padding: 24px 28px 20px;
  overflow: hidden;
}

.studio-glow {
  position: absolute;
  top: -120px;
  right: 8%;
  width: 560px;
  height: 240px;
  background: radial-gradient(ellipse at center, rgba(255, 107, 74, 0.12) 0%, rgba(56, 189, 248, 0.06) 45%, transparent 75%);
  pointer-events: none;
  z-index: 0;
}

/* ── Masthead ────────────────────────────────────────────────────── */
.masthead {
  position: relative;
  z-index: 1;
  background: linear-gradient(180deg, var(--surface-elevated) 0%, var(--surface) 100%);
  border: 1px solid var(--border-strong);
  border-top: 3px solid var(--accent);
  border-radius: 6px;
  padding: 18px 24px 16px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 24px;
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.35);
}

.masthead-main { min-width: 0; flex: 1; }

.masthead-title {
  margin: 0;
  font-family: var(--font-sans);
  font-size: 25px;
  font-weight: 800;
  letter-spacing: -0.01em;
  line-height: 1.14;
  text-transform: uppercase;
  color: var(--ink);
}

.masthead-title .slash-sep {
  color: var(--accent);
  font-family: var(--font-mono);
  font-weight: 700;
  padding: 0 4px;
}

.masthead-meta {
  margin-top: 8px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 0;
  font-family: var(--font-mono);
  font-size: 10.6px;
  letter-spacing: 0.055em;
  text-transform: uppercase;
  color: var(--muted);
}

.masthead-meta .meta-item { white-space: nowrap; }
.masthead-meta .meta-val { color: var(--ink); font-weight: 700; }
.masthead-meta .meta-dot { margin: 0 9px; color: var(--border-strong); }

.masthead-hero {
  text-align: right;
  flex-shrink: 0;
  padding-left: 20px;
  border-left: 1px solid var(--border);
}

.masthead-hero-value {
  font-family: var(--font-mono);
  font-size: 34px;
  font-weight: 800;
  line-height: 1.0;
  letter-spacing: -0.025em;
  font-variant-numeric: tabular-nums;
  color: var(--accent);
}

.masthead-hero-value.tone-positive { color: var(--positive); }
.masthead-hero-value.tone-neutral { color: var(--ink); }
.masthead-hero-value.tone-amber { color: var(--amber); }

.masthead-hero-label {
  margin-top: 6px;
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--muted);
  white-space: nowrap;
}

/* ── Grid Layout ─────────────────────────────────────────────────── */
.grid-stack {
  position: relative;
  z-index: 1;
  margin-top: 16px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.dossier-columns {
  display: grid;
  grid-template-columns: 1.06fr 1fr;
  gap: 16px;
  align-items: stretch;
}

.dossier-col {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

.dossier-col > .panel:last-child { flex: 1; }

/* ── Panel Card ──────────────────────────────────────────────────── */
.panel {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 6px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04), 0 8px 22px rgba(0, 0, 0, 0.24);
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
  break-inside: avoid;
}

.panel-header {
  background: rgba(22, 29, 42, 0.85);
  border-bottom: 1px solid var(--border);
  padding: 9px 15px;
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
  color: var(--ink);
}

.panel-num { color: var(--accent); }
.panel-sep { color: var(--muted); opacity: 0.6; }

.panel-tag {
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.075em;
  text-transform: uppercase;
  padding: 2px 7px;
  border-radius: 3px;
  color: var(--accent);
  background: var(--accent-tint);
  border: 1px solid rgba(255, 107, 74, 0.32);
  white-space: nowrap;
}

.panel-tag.tone-neutral {
  color: var(--ink-soft);
  background: rgba(148, 163, 184, 0.1);
  border-color: var(--border-strong);
}

.panel-tag.tone-positive {
  color: var(--positive);
  background: var(--positive-tint);
  border-color: rgba(52, 211, 153, 0.35);
}

.panel-body {
  padding: 14px 16px 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  flex: 1;
}

.code-card {
  border-radius: 4px;
}

/* ── Inline Code ─────────────────────────────────────────────────── */
.inline-code {
  font-family: var(--font-mono);
  font-size: 0.9em;
  background: #080b10;
  border: 1px solid var(--border);
  border-radius: 3px;
  padding: 0 4px;
  color: var(--sky);
}

/* ── Block: KPI Strip ────────────────────────────────────────────── */
.kpi-strip {
  display: grid;
  border: 1px solid var(--border);
  border-radius: 4px;
  background: #0c1018;
}

.kpi-cell {
  padding: 11px 13px 12px;
  min-width: 0;
}

.kpi-cell + .kpi-cell {
  border-left: 1px solid var(--border);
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

.kpi-value.tone-alert { color: var(--accent); }
.kpi-value.tone-positive { color: var(--positive); }
.kpi-value.tone-amber { color: var(--amber); }

.kpi-label {
  margin-top: 6px;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.38;
  color: var(--ink-soft);
}

.kpi-detail {
  margin-top: 2px;
  font-family: var(--font-mono);
  font-size: 9.8px;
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
  letter-spacing: 0.055em;
  text-transform: uppercase;
  color: var(--muted);
}

.stacked-bar-callout {
  color: var(--positive);
  font-weight: 700;
  white-space: nowrap;
}

.stacked-bar-track {
  display: flex;
  width: 100%;
  height: 13px;
  border-radius: 3px;
  border: 1px solid var(--border-strong);
  overflow: hidden;
  background: #080b10;
}

.stacked-bar-seg {
  height: 100%;
  border-right: 1px solid var(--bg);
}
.stacked-bar-seg:last-child { border-right: none; }

.seg-ink { background: var(--sky); }
.seg-alert, .seg-accent { background: var(--accent); }
.seg-muted { background: #475569; }
.seg-positive { background: var(--positive); }
.seg-amber { background: var(--amber); }
.seg-neutral, .seg-paper { background: #283449; }

.stacked-bar-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 14px;
  font-family: var(--font-mono);
  font-size: 10.2px;
  color: var(--muted);
}

.legend-item { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.legend-swatch { width: 8px; height: 8px; border-radius: 2px; display: inline-block; flex-shrink: 0; }
.legend-pct { font-weight: 700; color: var(--ink); }

/* ── Block: Comparison Table ─────────────────────────────────────── */
.cmp-table {
  width: 100%;
  border-collapse: collapse;
  font-variant-numeric: tabular-nums;
}

.cmp-table thead th {
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 700;
  letter-spacing: 0.065em;
  text-transform: uppercase;
  color: var(--muted);
  padding: 4px 0 8px;
  border-bottom: 1px solid var(--border-strong);
  text-align: right;
  white-space: nowrap;
}

.cmp-table thead th:first-child { text-align: left; }

.cmp-table tbody td {
  padding: 7.5px 0;
  border-bottom: 1px solid var(--hairline);
  vertical-align: middle;
}

.cmp-table tbody tr:last-child td { border-bottom: none; }

.cmp-table tbody td.col-label {
  font-size: 12.2px;
  font-weight: 500;
  color: var(--ink);
  padding-right: 12px;
}

.cmp-table tbody td.col-val {
  font-family: var(--font-mono);
  font-size: 11.6px;
  font-weight: 500;
  text-align: right;
  white-space: nowrap;
  padding-left: 14px;
  color: var(--ink-soft);
}

.cmp-table tbody td.tone-bold { font-weight: 700; color: var(--ink); }
.cmp-table tbody td.tone-alert { font-weight: 700; color: var(--accent); }
.cmp-table tbody td.tone-positive { font-weight: 700; color: var(--positive); }
.cmp-table tbody td.tone-amber { font-weight: 700; color: var(--amber); }
.cmp-table tbody td.tone-muted { color: var(--muted); }

/* ── Block: Callout ──────────────────────────────────────────────── */
.callout {
  padding: 11px 14px;
  border: 1px solid rgba(255, 107, 74, 0.35);
  border-left: 3.5px solid var(--accent);
  border-radius: 4px;
  background: var(--accent-tint);
  font-size: 12px;
  line-height: 1.52;
  color: var(--ink-soft);
  margin-top: auto;
}

.callout.tone-positive {
  border-color: rgba(52, 211, 153, 0.35);
  border-left-color: var(--positive);
  background: var(--positive-tint);
}

.callout.tone-neutral {
  border-color: var(--border-strong);
  border-left-color: var(--sky);
  background: rgba(56, 189, 248, 0.07);
}

.callout-lead {
  font-family: var(--font-mono);
  font-size: 10.6px;
  font-weight: 800;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--accent);
}

.callout.tone-positive .callout-lead { color: var(--positive); }
.callout.tone-neutral .callout-lead { color: var(--sky); }

.callout-quote {
  font-style: italic;
  color: var(--ink);
}

/* ── Block: Range Shifts ─────────────────────────────────────────── */
.range-shifts { display: flex; flex-direction: column; }

.shift-row {
  padding: 9px 0 10px;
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
  font-size: 12.2px;
  font-weight: 600;
  color: var(--ink);
}

.shift-meta { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }

.shift-values {
  font-family: var(--font-mono);
  font-size: 10.8px;
  color: var(--muted);
  white-space: nowrap;
}

.shift-values .shift-to { color: var(--ink); font-weight: 700; }

.shift-delta {
  display: inline-block;
  background: var(--positive-tint);
  border: 1px solid rgba(52, 211, 153, 0.4);
  color: var(--positive);
  border-radius: 3px;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 800;
  padding: 1.5px 6px;
  white-space: nowrap;
}

.shift-delta.tone-alert {
  background: var(--accent-tint);
  border-color: rgba(255, 107, 74, 0.4);
  color: var(--accent);
}

.shift-track-wrap {
  margin-top: 9px;
  position: relative;
  height: 14px;
  display: flex;
  align-items: center;
}

.shift-rail {
  width: 100%;
  height: 2px;
  background: var(--border-strong);
  position: relative;
}

.shift-span {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  height: 4px;
  border-radius: 2px;
  background: linear-gradient(90deg, var(--sky), var(--positive));
}

.shift-span.tone-alert { background: var(--accent); }

.shift-marker {
  position: absolute;
  top: 50%;
  width: 10px;
  height: 10px;
  border-radius: 2px;
  transform: translate(-50%, -50%);
}

.shift-marker-from {
  background: var(--bg);
  border: 2px solid var(--muted);
  z-index: 2;
}

.shift-marker-to {
  background: var(--positive);
  border: 2px solid var(--positive);
  z-index: 3;
}

.shift-footer {
  margin-top: 9px;
  padding-top: 8px;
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
.shift-dot { color: var(--border-strong); }
.key-box { width: 8px; height: 8px; border-radius: 2px; display: inline-block; flex-shrink: 0; }
.key-box-from { background: var(--bg); border: 1.5px solid var(--muted); }
.key-box-to { background: var(--positive); }
.shift-verified { color: var(--positive); white-space: nowrap; }

/* ── Block: Receipts Ledger ──────────────────────────────────────── */
.receipts-list { display: flex; flex-direction: column; }

.receipt-row {
  display: grid;
  grid-template-columns: 138px 1fr;
  gap: 13px;
  align-items: start;
  padding: 8px 0;
  border-bottom: 1px solid var(--hairline);
}

.receipt-row:first-child { padding-top: 2px; }
.receipt-row:last-child { border-bottom: none; padding-bottom: 2px; }

.receipt-chip {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  color: var(--accent);
  background: var(--accent-tint);
  border: 1px solid rgba(255, 107, 74, 0.38);
  border-radius: 3px;
  padding: 3px 7px;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.receipt-chip.tone-positive {
  color: var(--positive);
  background: var(--positive-tint);
  border-color: rgba(52, 211, 153, 0.38);
}

.receipt-chip.tone-neutral {
  color: var(--sky);
  background: rgba(56, 189, 248, 0.1);
  border-color: rgba(56, 189, 248, 0.32);
}

.receipt-text {
  font-size: 12px;
  line-height: 1.45;
  color: var(--ink-soft);
}

.receipt-text strong { color: var(--ink); font-weight: 700; }

/* ── Block: Bar List & Notes ─────────────────────────────────────── */
.bar-list { display: flex; flex-direction: column; gap: 10px; }
.bar-row { display: flex; flex-direction: column; gap: 4px; }
.bar-row-head { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; font-size: 12px; }
.bar-row-label { color: var(--ink); font-weight: 500; }
.bar-row-val { font-family: var(--font-mono); font-size: 11.2px; font-weight: 700; color: var(--positive); white-space: nowrap; }
.bar-row-track { width: 100%; height: 8px; border-radius: 2px; background: #080b10; border: 1px solid var(--border); overflow: hidden; }
.bar-row-fill { height: 100%; background: var(--sky); }
.bar-row-fill.tone-alert { background: var(--accent); }
.bar-row-fill.tone-positive { background: var(--positive); }
.bar-row-fill.tone-amber { background: var(--amber); }
.bar-row-fill.tone-muted { background: #475569; }

.notes-list {
  margin: 0;
  padding-left: 16px;
  display: flex;
  flex-direction: column;
  gap: 7px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--ink-soft);
}
.notes-list li::marker { color: var(--accent); }

/* ── Footer ──────────────────────────────────────────────────────── */
.sheet-footer {
  position: relative;
  z-index: 1;
  margin-top: 14px;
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
  border: 1px solid var(--border-strong);
  border-radius: 4px;
  background: var(--surface-elevated);
  color: var(--ink);
  font-family: var(--font-mono);
  font-size: 9.8px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  padding: 4px 11px;
  white-space: nowrap;
}

@media (max-width: 900px) {
  .sheet { padding: 14px; }
  .masthead { flex-direction: column; align-items: flex-start; }
  .masthead-hero { text-align: left; padding-left: 0; border-left: none; }
  .dossier-columns { grid-template-columns: 1fr; }
  .receipt-row { grid-template-columns: 1fr; gap: 6px; }
  .receipt-chip { justify-self: start; }
  .sheet-footer { flex-direction: column; align-items: flex-start; }
}

@media print {
  @page { margin: 8mm; }
  .sheet { max-width: none; }
}
"""


def render_document(spec: dict[str, Any]) -> str:
    """Render a validated report specification in the Studio Dark theme."""
    return build_html_document(
        spec,
        css=CSS,
        sheet_prefix=STUDIO_CHROME,
    )
