---
name: carousel
description: Generate multi-slide technical carousels and info decks for LinkedIn (native swipeable multi-page PDF at 4:5 or 1:1), X/social image grids (per-slide PNGs), and widescreen technical briefings. Shares Shipyard's 6 visual themes (studio-dark, audit-broadsheet, lab-notebook, field-notebook, whiteboard-marker, blueprint) and enforces verified repository ground truth, mobile-legible code blocks, and one-idea-per-slide pacing.
---

# Carousel

Turn verified repository milestones, programming-language features, benchmarks,
architecture boundaries, and version releases into **high-craft multi-slide
carousels** built for LinkedIn Document posts, X image decks, and technical
briefings.

## Architecture

Like `reporting`, `carousel` strictly separates **verified content** from
**visual presentation**:

1. **Extract & verify claims first** into a theme-agnostic JSON deck spec
   ([references/data-contract.md](references/data-contract.md)) — checking every
   code snippet with the live compiler/CLI and citing real benchmark/git
   receipts.
2. **Render across any Shipyard theme & aspect ratio** via
   `scripts/render-carousel.py` (`studio-dark` default, `audit-broadsheet`,
   `lab-notebook`, `field-notebook`, `whiteboard-marker`, `blueprint`).

## Aspect Presets & Channels

| Preset | Dimensions | Primary Channel | Deliverable |
| --- | --- | --- | --- |
| `portrait` *(default)* | `1080 × 1350` (`4:5`) | **LinkedIn native swipeable PDF carousel** | Multi-page zero-margin `.pdf` + `slide-01..NN.png` |
| `square` | `1080 × 1080` (`1:1`) | Cross-platform LinkedIn / Threads / Instagram | Multi-page `.pdf` + per-slide `.png` |
| `landscape` | `1600 × 900` (`16:9`) | X 4-image grid, GitHub Discussions, lightning talk deck | Per-slide `.png` + `.pdf` + `.html` |

## Hard Constraints

- **One core idea per slide:** carousels fail when crammed like broadsheets.
  Keep each slide to **1 headline + at most 1–2 visual blocks**, `≤ 14` lines per
  code card, and `4–9` slides per deck.
- **Compiler/repo-verified code & numbers:** run the project's actual checker or
  CLI (e.g., `faber check`, `cargo check`, `pytest`, git tags) on every snippet
  shown on a slide. Zero invented flags, hallucinated syntax, or `TODO`/`XX%`
  placeholders.
- **Mobile-first legibility:** maintain generous typography (`40–62px` headlines,
  `18–20px` code) so developers reading in a phone feed never have to pinch-zoom.
- **Visually inspect exported slides:** render `--png-dir` and inspect key slides
  (cover, densest code/metric slide, closing CTA) to verify zero vertical
  clipping or awkward line wraps before delivering.
- **Clean repo trees:** write generated `.html`, `.pdf`, and `.png` outputs to
  the user's requested output/release directory or scratch space — never leave
  untracked build clutter inside source trees.

## Recommended Slide Arc (5–8 Slides)

1. **Slide 01 — Hook (`hero: true`):** sharp category kicker, bold outcome-first
   headline, 1-sentence value prop, and 2–3 high-signal `hero_pills`.
2. **Slide 02 — The Core Problem or Before/After (`code_compare`):** show the
   exact ergonomic, safety, or syntax shift in concrete code.
3. **Slide 03–04 — Mechanism / Syntax / Architecture (`code_block` or `flow_steps`):**
   spotlight the distinguishing design choice (e.g., sealed locale surfaces,
   zero-copy lowering, device-neutral kernel routing).
4. **Slide 05 — Measured Proof (`kpi_grid` + `bar_chart`):** hardware-attributed
   throughput, latency, or footprint numbers with explicit baselines.
5. **Slide 06 — Release Receipts (`receipts` or `bullets`):** concrete shipped
   capabilities tied to tags, PRs, or modules.
6. **Slide 07 — Closing CTA (`cta`):** copy-ready install/quickstart command and
   canonical docs/repo links.

## Workflow

1. **Confirm channel, audience, and ground truth:** inspect recent tags/commits,
   manifests, docs, and runnable examples; pick the aspect preset (`portrait`
   for LinkedIn PDF, `landscape` for X/decks) and visual theme (`studio-dark`
   default for developer feeds).
2. **Verify every code snippet & metric:** execute the language/project tool on
   every snippet you plan to show, and pull exact figures from recorded benchmark
   runs or git history.
3. **Author `carousel.json`:** follow [references/data-contract.md](references/data-contract.md)
   (run `--starter-spec` for a skeleton).
4. **Validate & render:**
   ```bash
   python3 <skill-dir>/scripts/render-carousel.py \
     --input carousel.json \
     --output carousel.html \
     --pdf linkedin-carousel.pdf \
     --png-dir slides/ \
     --strict
   ```
5. **Inspect & tighten:** check `slides/slide-01.png` .. `slide-NN.png` for
   framing, balance, syntax contrast, and breathing room; trim copy if any block
   crowds the footer.
6. **Deliver:** share clickable links to the `.pdf` (ready for LinkedIn
   "Add a document" upload), per-slide `.png` directory, and `.html` preview,
   plus a concise suggested post caption.

## References

- [references/data-contract.md](references/data-contract.md) — JSON deck schema,
  slide fields, all 10 slide block primitives, and validation rules
- [scripts/render-carousel.py](scripts/render-carousel.py) — validator, HTML5
  renderer, and headless Chrome multi-page PDF + per-slide PNG exporter
