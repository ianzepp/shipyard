# Reporting Themes

Shipyard `reporting` decouples structured report specs
([data-contract.md](../data-contract.md)) from visual themes so multiple
aesthetics can live side by side and re-render the exact same data.

## Registered Themes

| Theme ID | Name | Visual World | Best For | Spec |
| --- | --- | --- | --- | --- |
| `audit-broadsheet` *(default)* | Audit Broadsheet | Graph-paper stock, obsidian bars, vermilion + deep teal | High-density engineering audits, benchmark comparisons, postmortems, telemetry dossiers | [audit-broadsheet.md](audit-broadsheet.md) |
| `studio-dark` | Studio Dark | Carbon-obsidian canvas, elevated slate cards, luminous IDE syntax tokens, coral-vermilion + emerald | Programming-language & SDK version release broadsheets, compiler changelogs, dark-feed X/GitHub cards | [studio-dark.md](studio-dark.md) |
| `lab-notebook` | Lab Notebook | Aged ruled parchment, purely monochrome sepia ink & graphite, hatched bars, pinned notes | Research reports, experiment write-ups, mechanism-heavy benchmark analyses, B&W-safe printouts | [lab-notebook.md](lab-notebook.md) |
| `field-notebook` | Field Notebook | Dot-grid survey paper, espresso ink, terracotta accents, sage wins, index tabs | Build logs, migration journeys, operational surveys, multi-stage engineering readouts | [field-notebook.md](field-notebook.md) |
| `whiteboard-marker` | Whiteboard Marker | Porcelain dry-erase board, functional cobalt/crimson/green markers, sticky-note callouts | Sprint retros, architecture reviews, before/after comparisons, leadership/founder readouts | [whiteboard-marker.md](whiteboard-marker.md) |
| `blueprint` | Blueprint | Prussian indigo cyanotype, dual CAD grid, fold creases, white/cyan art, amber-only highlights | Specialized systems architecture, layered infrastructure, hardware/GPU schematic reports | [blueprint.md](blueprint.md) |

Run `python3 <skill-dir>/scripts/render-report.py --list-themes` to list all
themes registered in the renderer.

## Theme Selection Heuristics

- **Default to `audit-broadsheet`** when the user asks for an audit, telemetry
  breakdown, benchmark comparison, or dense dossier without naming a theme.
- **Pick `studio-dark`** for programming-language or SDK release broadsheets,
  syntax-heavy changelogs, or dark-mode social/announcement visuals.
- **Pick `whiteboard-marker`** for stakeholder readouts, sprint/product reviews,
  or approachable before/after comparisons.
- **Pick `lab-notebook`** for research experiments, ablation write-ups, or
  monochromatic print-ready artifacts.
- **Pick `field-notebook`** for chronological build logs, operational surveys,
  or warm editorial field reports.
- **Pick `blueprint`** only when the domain explicitly fits a dark engineering
  schematic (systems internals, infrastructure topology, hardware telemetry) or
  the user asks for it.

## Adding a New Theme

To add a new design theme cleanly without breaking existing reports:

1. **Write the visual spec** in `references/themes/<theme-id>.md` documenting:
   - Aesthetic intent and ideal use cases
   - Color tokens (canvas, surface, ink, semantic accent/positive/muted roles)
   - Typography scale and tabular-numeral rules
   - Grid/panel geometry and border/elevation conventions
   - How each block primitive (`kpi_strip`, `stacked_bar`, `comparison_table`,
     `callout`, `range_shifts`, `receipts`, `bar_list`, `notes`) adapts to the
     theme
2. **Implement the renderer module** in `scripts/themes/<theme_module>.py`:
   - Export `THEME_META`:
     ```python
     THEME_META = {
         "id": "<theme-id>",
         "name": "<Display Name>",
         "summary": "<One-line description>",
         "default_width": 1360,
         "default_height": 900,
     }
     ```
   - Export `render_document(spec: dict[str, Any]) -> str` returning a
     self-contained, offline-safe HTML5 string (reusing `themes.base.build_html_document`
     or custom markup with `themes.formatting` helpers).
   - Support all 8 standard block primitives from [data-contract.md](../data-contract.md)
     so any existing report spec renders seamlessly under `--theme <theme-id>`.
3. **Register the theme** in `scripts/themes/__init__.py` (`THEMES` dict) and add
   a row to the table above.
4. **Verify visually & with tests:** add a theme render check to
   `scripts/tests/test_render_report.py`, render a sample PNG with
   `render-report.py --theme <theme-id> --png ...`, and inspect the output
   visually for typography, alignment, contrast, and print safety.
