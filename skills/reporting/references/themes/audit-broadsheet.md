# Theme: `audit-broadsheet`

**Audit Broadsheet** is a high-density Swiss technical dossier aesthetic built
for engineering audits, benchmark comparisons, incident dossiers, and telemetry
summaries that must read crisply in a single broadsheet view or print cleanly to
PDF.

## Visual DNA

- **Archival graph-paper canvas:** warm off-white stock (`#f4f2ec`) overlaid
  with a subtle `22px` hairline engineering grid (`rgba(20, 20, 20, 0.048)`).
- **Zero-radius precision:** flat white panels (`#ffffff`) framed in `1.5px`
  obsidian ink (`#141414`) with zero drop shadows and `0px` corner radius
  (tiny `2px` radius reserved solely for receipt chips).
- **Obsidian masthead with vermilion crown:** full-width `#141414` banner topped
  with a `3px` international vermilion rule (`#d9381e`), uppercase bold display
  title (`TITLE // SUBJECT`), muted monospace metadata strip with bright white
  numeric tokens, and one right-aligned hero KPI callout.
- **Numbered dark section bars:** every panel opens with a full-bleed `#141414`
  header strip pairing a white monospace numbered title (`01 // ...`) on the
  left with a vermilion-rust uppercase qualifier (`SYNTHETIC TESTS EXCLUDED`,
  `SAME 4X RTX 3090`, `VERIFIED GIT RECEIPTS`) on the right.

## Color Tokens

| Token | Hex | Role |
| --- | --- | --- |
| `--paper` | `#f4f2ec` | Outer broadsheet canvas |
| `--surface` | `#ffffff` | Panel interiors and KPI boxes |
| `--ink` | `#141414` | Masthead, panel bars, primary borders, delta badges, target squares |
| `--muted` | `#66635c` | Secondary captions, table headers, legend labels, provenance footer |
| `--hairline` | `#e8e5dd` | Horizontal row separators inside tables, shifts, and receipts |
| `--rule` | `#d6d3ca` | KPI strip outer/inner grid lines, receipt chip borders |
| `--accent` | `#d9381e` | Top masthead crown, adverse metrics, stacked-bar highlight, shift spans, callout border |
| `--accent-tint` | `#fdf1ee` | Soft blush tint for alert callout boxes |
| `--positive` | `#0e7a6d` | Deep teal reserved strictly for winning/favorable comparative metrics |
| `--bar-muted` | `#939598` | Secondary friction segments (e.g., tool errors) |
| `--bar-paper` | `#e6e4de` | Baseline/remainder segments and bar tracks |

## Typography

- **Display & prose sans:** `'Inter', 'Helvetica Neue', -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif`
  - Masthead title: `27px`, weight `800`, uppercase, tight leading (`1.12`)
  - Hero KPI: `36px`, weight `800`, `tabular-nums`
  - KPI strip figures: `28px`, weight `800`, `tabular-nums`
  - Table labels & receipt findings: `12.2–12.5px`, clean sans-serif
- **Technical monospace:** `'JetBrains Mono', 'SF Mono', 'IBM Plex Mono', ui-monospace, Menlo, Consolas, monospace`
  - Metadata strip, panel headers, KPI captions, stacked-bar headers/legends,
    table values, shift deltas, receipt chips, callouts, and footer provenance.
  - All numeric columns enforce `font-variant-numeric: tabular-nums`.

## Signature Layout Patterns

- **Classic 3-panel broadsheet (default for 3 sections):**
  - Left column (`1.06fr`): tall primary analysis panel (`01`) stacking
    `kpi_strip` → `stacked_bar` → `comparison_table` → bottom-anchored `callout`.
  - Right column (`1fr`): stacked secondary panels (`02` `range_shifts` above
    `03` `receipts`), stretched so both columns finish on the exact same
    horizontal baseline.
- **Viewport & export defaults:**
  - Default raster export size: `1360 × 880` at `2×` scale (`2720 × 1760`
    retina PNG). Increase `--height` if adding extra rows or full-width bands.
  - Print CSS preserves background colors and grid lines (`print-color-adjust:
    exact`) with `10mm` page margins and `break-inside: avoid` on panels.
