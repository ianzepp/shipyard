# Theme: `field-notebook`

**Field Notebook** brings an archival survey-log and expedition-journal visual
world to engineering reports: warm dot-grid linen paper, espresso sepia ink,
earthy terracotta highlights, and sage-olive markers for verified wins.

## Best For

- Build logs, migration journeys, and multi-stage rollout reports
- Operations or field investigations with many interacting steps and receipts
- Product/engineering progress dossiers that want warmth and authority without
  harsh monochrome starkness

## Visual DNA

- **Dot-grid survey stock:** warm archival linen (`#f5efe1`) overlaid with a
  subtle `18px` dot-matrix survey grid (`rgba(74, 54, 36, 0.17)`).
- **Warm high-contrast palette:** espresso sepia ink (`#2b2119`) for structure,
  **terracotta (`#b84722`)** for masthead crowning, alerts, caps, and shift
  spans, and **field sage (`#2e6b4f`)** exclusively for winning comparative
  metrics.
- **Survey tabs & expedition stamps:** flush dark-ink section index tabs
  (`01`, `02`, `03`) set into manila (`#ebe0c8`) panel header bars; double-ruled
  terracotta stamp box framing the masthead `hero_kpi`; terracotta-stamped
  footer badge.
- **Pinned field cards & tabbed receipts:** `callout` renders as a terracotta-
  ruled note card with a corner terracotta SVG pushpin; `receipts` use
  terracotta left-striped manila chips.

## Color Tokens

| Token | Value | Role |
| --- | --- | --- |
| `--linen` | `#f5efe1` | Dot-grid survey sheet canvas |
| `--card` | `#fcf9f1` | Panel interiors and masthead surface |
| `--manila` | `#ebe0c8` | Panel header bars and receipt chip fills |
| `--ink` | `#2b2119` | Primary espresso ink, panel borders, section index tabs |
| `--terracotta` | `#b84722` | Masthead accent rule, hero stamp, alerts, shift spans, callout bar |
| `--sage` | `#2e6b4f` | Verified winning/favorable comparative values |
| `--ochre` | `#b07314` | Caution / partial-coverage indicators |

## Export Defaults

- Default viewport: `1360 × 900` at `2×` scale (`2720 × 1800` retina PNG).
- Print CSS preserves warm linen tones, dot grid, and terracotta/sage accents
  via `print-color-adjust: exact`.
