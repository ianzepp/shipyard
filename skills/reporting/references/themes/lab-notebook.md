# Theme: `lab-notebook`

**Lab Notebook** translates the dense researcher-journal aesthetic (aged ruled
parchment, strictly monochromatic dark sepia ink & graphite, double-underlined
headings, pinned notes, and hatched diagrams) into a deterministic HTML/PNG/PDF
report theme.

## Best For

- Research reports, ablation studies, and experiment write-ups
- Signal, algorithm, or benchmark investigations with mechanism-heavy findings
- Situations where a monochromatic, print-authentic, zero-neon artifact reads
  stronger than bright color coding

## Visual DNA

- **Aged ruled parchment:** warm stock (`#f1e9d7`) overlaid with `24px` faint
  horizontal notebook ruling, a vertical left margin rule, subtle aged edge
  vignette, and a faint corner coffee-ring mark.
- **Strictly monochromatic ink:** dark sepia ink (`#2a2017`) and graphite
  (`#685948`) only — no chromatic accents. Hierarchy comes from weight,
  double-underlines, dashed rules, checkmarks (`✓`), and ink hatching.
- **Drafted framing:** double-underlined all-caps monospace masthead title,
  dashed hero KPI callout box, boxed section numbers (`[01]`), dashed section
  dividers, and subtle offset ink drop-rules (`2.5px 2.5px 0`).
- **Monochrome hatched data visuals:** `stacked_bar` and `bar_list` distinguish
  categories via solid sepia ink, `-45deg` diagonal ink hatching, vertical
  graphite hatching, and open parchment — staying 100% legible in grayscale
  print and monochrome viewing.
- **Pinned callouts & terminal chips:** `callout` renders as a pinned note card
  with a top-center SVG pushpin; `receipts` render as top-barred mini terminal
  chips paired with book-serif findings.

## Color Tokens

| Token | Value | Role |
| --- | --- | --- |
| `--parchment` | `#f1e9d7` | Outer ruled notebook sheet |
| `--parchment-light` | `#f8f2e4` | Panel surfaces, KPI strip, stamp boxes |
| `--parchment-deep` | `#e6dac2` | Section header bands and inline code fills |
| `--ink` | `#2a2017` | Primary sepia ink, borders, solid fills, double-underlines |
| `--ink-soft` | `#3d3024` | Body prose and table metrics |
| `--graphite` | `#685948` | Captions, metadata, legend labels, provenance footer |

## Export Defaults

- Default viewport: `1360 × 900` at `2×` scale (`2720 × 1800` retina PNG).
- Prints cleanly in both color and grayscale/B&W without losing category
  distinction thanks to hatched bar fills and underline/checkmark semantics.
