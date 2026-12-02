---
name: reporting
description: Generate grounded, visually crafted statistical reports, version release broadsheets, and dossier documents for human consumption. Separates verified data computation (denominators, deduping, polarity, compiler/git/log receipts) from pluggable visual themes (audit-broadsheet, studio-dark, lab-notebook, field-notebook, whiteboard-marker, and blueprint), rendering self-contained HTML5 plus optional high-DPI PNG and PDF exports. Use when asked to build an executive/engineering audit, version release or language changelog broadsheet, benchmark comparison, sprint/release telemetry summary, postmortem dossier, or any visual report from logs, git history, CI, metrics, or structured datasets.
---

# Reporting

Turn raw logs, git history, benchmarks, telemetry, or structured datasets into
**verified, publication-grade visual reports** built for human scanning — not
walls of raw Markdown tables or unverified prose summaries.

## Architecture

Reporting strictly separates **data truth** from **visual presentation**:

1. **Compute & verify statistics first** into a structured JSON report spec
   ([references/data-contract.md](references/data-contract.md)).
2. **Apply a pluggable visual theme** via `scripts/render-report.py`
   ([references/themes/index.md](references/themes/index.md)).

Because the spec is theme-agnostic, the same verified report renders cleanly
across all registered themes (`audit-broadsheet`, `studio-dark`, `lab-notebook`,
`field-notebook`, `whiteboard-marker`, `blueprint`) and any future theme added
to `references/themes/` and `scripts/themes/`.

## Modes

| Mode | Use when | Deliverable |
| --- | --- | --- |
| **Broadsheet** *(default)* | Dense single-view audit, benchmark comparison, or executive dossier meant to be read at a glance or shared as an image | Self-contained HTML + high-DPI PNG (and/or PDF) using `audit-broadsheet` |
| **Release Broadsheet** | Version release announcement, programming-language changelog, or SDK migration summary combining syntax diffs (`code_compare` / `code_block`), benchmark shifts, and commit receipts | Self-contained HTML + high-DPI PNG (`studio-dark` or `audit-broadsheet`) |
| **Multi-Section Document** | Larger postmortem, quarterly review, or multi-domain analysis that spans multiple visual bands | Full-width + 2-column HTML + print-ready PDF |
| **Data-Only / Refresh** | Re-running statistics against updated inputs or switching visual themes without rewriting prose | Updated `report.json` + re-rendered HTML/PNG/PDF |

## Hard Constraints

- **Verified receipts, zero invented metrics:** every number, percentage,
  denominator, delta, commit hash, file line, and quote must come from executed
  queries, logs, git history, test/bench runs, or explicit user-provided data.
  Never fill a card with estimates, placeholders (`TODO`, `TBD`, `XX%`), or
  fabricated baselines.
- **Explicit denominators & deduping:** every percentage must state or imply an
  unambiguous denominator (e.g., `3.7% (1,577 / 42,625)`), and every report must
  declare its time window, exclusions, and deduplication basis in the masthead
  or footer provenance strip. See
  [references/statistics-guide.md](references/statistics-guide.md).
- **Signal restraint:** color carries meaning, never decoration. Reserve alert
  tones for waste/regressions/caps and positive tones for verified wins; leave
  baseline counts neutral.
- **Visually inspect before delivering:** when PNG export is available (Chrome /
  Chromium), render a PNG and inspect it directly to verify alignment, legend
  wrapping, contrast, and zero clipped text before handing the report to the
  user.
- **Keep repo trees clean:** write generated report artifacts only where the
  user asked (or a scratch/output path), never cluttering tracked source trees
  with untracked temp files.

## Workflow

1. **Scope the question and audience:** confirm what decision or comparison the
   report answers, the exact time window or commit range, the target entities
   (e.g., Baseline vs Candidate, Service A vs Service B, Before vs After), and
   the desired output format (`html`, `png`, `pdf`, or a combination).
2. **Gather & compute ground-truth statistics:** run deterministic scripts or
   queries against the source data (git log, JSONL/CSV logs, CI artifacts,
   benchmarks, issue trackers). Deduplicate records (e.g., by run ID, UUID, or
   commit SHA), exclude synthetic/canary traffic explicitly, and retain exact
   receipts (commit SHAs, `path:line`, timestamps, verbatim quotes). See
   [references/statistics-guide.md](references/statistics-guide.md).
3. **Select the visual theme:** pick the visual world that matches the audience
   and report type (default: `audit-broadsheet`; see
   [references/themes/index.md](references/themes/index.md) for selection
   heuristics across `audit-broadsheet`, `lab-notebook`, `field-notebook`,
   `whiteboard-marker`, and `blueprint`):
   ```bash
   python3 <skill-dir>/scripts/render-report.py --list-themes
   ```
4. **Author the structured JSON report spec:** map verified metrics onto the
   composable visual primitives in
   [references/data-contract.md](references/data-contract.md):
   - **Masthead:** concise uppercase `TITLE // SUBJECT`, compact metadata strip
     (date range, sample volume, key totals), and one high-signal `hero_kpi`.
   - **Panel 01 (Primary Story):** `kpi_strip` (2–4 headline stats) →
     `stacked_bar` (100% composition breakdown) → `comparison_table` (head-to-head
     metrics with semantic coloring) → `callout` (worst-case incident or anchor
     quote).
   - **Panel 02 (Before → After Shifts):** `range_shifts` dumbbell tracks for
     throughput, latency, cost, or quality deltas (supports `lower = faster`
     polarity naturally).
   - **Panel 03 (Evidence Receipts):** `receipts` ledger pairing exact commit
     SHAs, PR numbers, or `file:line` chips with 1–2 line factual findings.
   - *(Optional)* `code_block` and `code_compare` for verified source snippets,
     before/after syntax shifts, or CLI outputs; `bar_list` for ranked top
     drivers; and `notes` for compact methodology caveats or action items.
   - **Footer:** uppercase `provenance` strip (tool, dedupe keys, exclusions) +
     compact `stamp` badge.
5. **Validate and render:**
   ```bash
   python3 <skill-dir>/scripts/render-report.py \
     --input report.json \
     --output report.html \
     --png report.png \
     --strict
   ```
   Use `--starter-spec` to print a ready-to-edit JSON skeleton, `--validate-only`
   to verify math and schema before rendering, `--pdf report.pdf` for print
   distribution, and `--width` / `--height` / `--scale` to tune raster framing.
6. **Visually inspect & tighten:** view the generated PNG (or HTML) and check:
   - Hero KPI and masthead metadata fit cleanly without awkward wrapping.
   - Stacked bar percentages sum to 100% (or rounding tolerance) and legends
     read cleanly on one line.
   - Range shift markers sit comfortably inside their rails with accurate
     directionality (`from → to`, including lower-is-better rows).
   - Left and right dossier columns balance vertically without giant empty voids
     or bottom clipping (adjust `--height` or section density if needed).
7. **Deliver concisely:** provide clickable paths to the generated report files
   (`report.html`, `report.png`, `report.pdf`, and `report.json` if kept), along
   with a 3–5 bullet executive summary of the verified headline findings and any
   data exclusions or caveats.

## Renderer Script

`<skill-dir>` is this skill's install path (Claude Code plugin:
`${CLAUDE_PLUGIN_ROOT}/skills/reporting`):

```bash
python3 <skill-dir>/scripts/render-report.py \
  --input <spec.json> \
  --output <report.html> \
  [--theme audit-broadsheet] \
  [--png <report.png>] \
  [--pdf <report.pdf>] \
  [--width 1360] [--height 880] [--scale 2] \
  [--validate-only] [--strict]
```

Zero third-party Python dependencies. HTML output is completely self-contained
(offline-safe, print-safe, XSS-escaped). Optional `--png` and `--pdf` exports
auto-detect installed Chrome/Chromium.

## References

- [references/data-contract.md](references/data-contract.md) — JSON report spec
  schema, block primitives, tones, inline formatting, and validation rules
- [references/statistics-guide.md](references/statistics-guide.md) — statistical
  rigor, denominators, deduplication, polarity, receipt standards, and anti-slop
  rules
- [references/themes/index.md](references/themes/index.md) — registered visual
  themes (`audit-broadsheet`, `studio-dark`, `lab-notebook`, `field-notebook`,
  `whiteboard-marker`, `blueprint`), selection heuristics, and instructions for
  adding new themes
- [references/themes/audit-broadsheet.md](references/themes/audit-broadsheet.md) —
  default Swiss engineering dossier theme spec
- [references/themes/studio-dark.md](references/themes/studio-dark.md) —
  carbon-obsidian developer studio theme for language/SDK releases and dark feeds
- [references/themes/lab-notebook.md](references/themes/lab-notebook.md) —
  monochrome aged-parchment researcher journal theme spec
- [references/themes/field-notebook.md](references/themes/field-notebook.md) —
  dot-grid survey paper with sepia ink & terracotta accents theme spec
- [references/themes/whiteboard-marker.md](references/themes/whiteboard-marker.md) —
  porcelain dry-erase board with functional marker coding theme spec
- [references/themes/blueprint.md](references/themes/blueprint.md) —
  Prussian indigo cyanotype drawing with amber-only callouts theme spec
- [scripts/render-report.py](scripts/render-report.py) — deterministic validator,
  HTML renderer, and headless Chrome PNG/PDF exporter
