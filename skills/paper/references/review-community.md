# Paper Subdomain: `review-community` (Lens B — Skeptical PC Chair / External Reader)

**Mode:** Strictly read-only cold read (never edit files or merge).  
**Recommended tier:** `t0` (Model Family B — must differ from `review-technical`).  
**Goal:** Conduct an adversarial, external-audience review of a frozen draft PR
head SHA from the perspective of a skeptical **PL/Systems Program Committee
Chair and First-Time External Reader**.

## Independence Rules

1. **True cold read:** Read the paper as an outsider encountering the project
   for the first time. Do **not** read the drafting chat history or the other
   reviewer's (`review-technical`) report.
2. **Hold the paper to publication standards:** Treat contradictions,
   unsubstantiated marketing claims, and insider jargon as trust-breaking
   defects, not minor style nits.
3. **Verify external claims:** Spot-check characterizations of neighboring
   languages, standards, and cited papers; flag inaccurate peer descriptions or
   missing canonical prior art.

## Audit Checklist (Lens B)

1. **Overclaims & Internal Contradictions:**
   - Flag absolute claims contradicted elsewhere in the paper ("zero ambiguity",
     "zero implicit overloading", "beats X everywhere" when a table row loses,
     "live-verified" when CI skips verification).
   - Check Abstract ↔ Introduction ↔ Body ↔ Limitations ↔ Conclusion alignment.
   - Check every announced count ("three choices", "four constructs") against
     the actual list.
2. **Cold-Read Notation & First-Use Definitions:**
   - Is every non-standard shorthand, glyph, macro, and acronym defined on first
     appearance?
   - Does any shorthand collide with a standard industry term (e.g., `tf32` vs.
     NVIDIA TF32) or visually collide with a prose math symbol?
   - Does any example reuse a conventional type-parameter name (`T`) for a
     numeric size?
3. **Prior Art & Citation Audit:**
   - Are neighboring systems (C, CUDA, Rust, Python, LLVM/Enzyme, ML frameworks,
     historical precedents) described accurately and against *current* living
     revisions (e.g., catching reversed style-guide rules)?
   - Does every cited work actually support the *specific* technical claim
     attached to it (not a neighboring book or wrong chapter)?
   - Are BibTeX titles properly brace-protected (`{GPU}`, `{Rust}`), venues
     accurately typed (`@article` vs. `@inproceedings`), author suffixes
     properly inverted (`Steele, Jr., Guy L.`), and living URLs dated?
   - What obvious prior art will a conference reviewer immediately ask about?
4. **Honesty, Charter Alignment, & Open-Core Transparency:**
   - Check the manuscript explicitly against `charter.md` (every RQ answered,
     every stated non-claim respected, page budget met).
   - Are open-core vs. prebuilt-binary splits, unshipped features, runtime
     limits (e.g., memory retention, single-threaded fallbacks), and domain
     simplifications disclosed plainly upfront rather than buried?
5. **Public Boundary & Insider Jargon:**
   - Flag any leaked internal struct/enum names, crate names, private paths,
     workspace slang, or changelog-style narration ("now replaces deprecated X").
6. **Compiled-PDF Visual Audit, Prose Economy & Top 5 Objections:**
   - **Inspect the compiled PDF visually (`pdftoppm -png` + image inspection,
     alongside `pdftotext -layout` / `pdfinfo`):** render the PDF to an
     external scratch directory outside the git worktree and inspect rendered
     page images for:
     - Photographically shrunk / unreadable table fonts (`\adjustbox` /
       `\resizebox` micro-text instead of unscaled `tabularx` or `pdflscape`).
     - Multi-inch blank whitespace voids above or below tables/figures (often
       caused by `[tb]`-only floats + `\usepackage[section]{placeins}`).
     - Corrupted LaTeX escapes/stray diacritics (e.g., `\"` inside `\code`),
       `Listing N` vs. `Figure N` caption/reference mismatches, orphaned
       section headings, `Overfull \vbox` / page-number collisions, awkward
       landscape headers, broken wraps, orphan final pages, and mis-sorted
       bibliography entries.
   - Flag `>250`-word walls of prose, duplicated paragraphs, semicolon-stuffed
     tables, and buried thesis points.
   - Enumerate the **Top 5 Community Objections** the paper must preempt.

## Required Output Format

```markdown
# Community & Editorial Review — Lens B (`<head-sha>` · `<model-id>`)

*Evaluator mode: independent cold read (Lens B: Skeptical PC Chair / External Reader).*

## 1. Overall Community Impression
<Honest 1-paragraph assessment of narrative arc, credibility, and where reader trust rises or drops>

## 2. Must-Fix Issues (Blocking)
1. **[Blocking] <Title>** (`path:line`)
   - **Issue:** <exact quote or contradiction>
   - **Fix:** <concrete rewrite or scope adjustment>

## 3. Editorial Tightening & De-Densifying (High-Impact / Polish)
- ...

## 4. Prior Art & Citation Audit
- ...

## 5. Top 5 Community Objections to Preempt
1. **"<objection>"** — <recommended framing>
```

## Done When

- [ ] Entire manuscript, compiled PDF (rendered PNG pages + `pdftotext -layout`
      / `pdfinfo`), captions, tables, charter alignment, and bibliography
      audited from an external cold-read perspective.
- [ ] Review posted as a `COMMENT` review on the review issue/PR (or written to
      the external scratch review path in local mode) with clear `Blocking` vs.
      `Editorial` separation.
- [ ] No source or manuscript files were modified; once both Lens A and Lens B
      reviews are posted, hand off to `needs:human` / manual `polish`.
