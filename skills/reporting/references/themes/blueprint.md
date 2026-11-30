# Theme: `blueprint`

**Blueprint** renders reports as technical cyanotype engineering drawings on a
deep Prussian indigo ground with luminous white/cyan linework and **amber
reserved strictly for callouts, alerts, and key deltas**.

## Best For

- Systems architecture, runtime, compiler, and layered infrastructure reports
- Hardware/GPU throughput benchmarks and capacity schematics
- Specialized technical reviews where a dark cyanotype drawing frame fits the
  domain *(opt-in — use `audit-broadsheet`, `lab-notebook`, `field-notebook`,
  or `whiteboard-marker` for general audiences)*

## Visual DNA

- **Prussian indigo cyanotype ground:** `#0e2240` overlaid with a dual-tier
  engineering CAD grid (`20px` minor cyan rules + `100px` major cyan rules),
  subtle vertical/horizontal fold-crease shading, an outer technical drawing
  frame border, and corner `+` registration crosshairs.
- **Strict 3-color discipline:**
  - Luminous white (`#eef7ff`) for primary titles, values, and target markers
  - Technical cyan (`#66d4ff`) for structural borders, positive wins, inline
    symbols, and grid lines
  - **Amber (`#f5a623`) only** for alerts, adverse metrics, hero KPI, shift
    deltas, receipt chips, and incident callouts
- **Technical title blocks & hatched bars:** sharp `0px` CAD geometry,
  translucent dark-navy panel interiors (`rgba(11, 27, 52, 0.78)`), cyan-hatched
  remainder segments on `stacked_bar`, and bordered revision-stamp footer.

## Color Tokens

| Token | Value | Role |
| --- | --- | --- |
| `--bp-bg` | `#0e2240` | Deep Prussian cyanotype canvas |
| `--bp-surface` | `rgba(11, 27, 52, 0.78)` | Translucent blueprint panel ground |
| `--white` | `#eef7ff` | Primary headings, baseline values, target markers |
| `--cyan` | `#66d4ff` | Structural borders, positive metrics, grid rules, inline code |
| `--amber` | `#f5a623` | Exclusive highlight color for alerts, callouts, deltas, receipts |

## Export Defaults

- Default viewport: `1360 × 920` at `2×` scale (`2720 × 1840` retina PNG).
- Best consumed on screen or exported as PNG/PDF (heavy dark background uses
  significant ink on physical desktop printers).
