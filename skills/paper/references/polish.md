# Paper Subdomain: `polish` (Manual Closeout & Camera-Ready Gate)

**Mode:** Interactive operator-guided revision, verification, archival, and
merge.  
**Recommended tier:** Manual session (`t1` / `t0` with human in the loop).  
**Goal:** Reconcile both independent `t0` reviews (`review-technical` and
`review-community`), apply targeted revisions with full cross-section
consistency, verify visual PDF layout, scrub and archive reviews, and ship the
camera-ready PR.

## Workflow

### 1. Build the Disposition Matrix (Before Editing!)
Never blindly apply every review comment—reviewers can conflict or ask for work
that belongs in a sibling paper. Reconcile **every** `Blocking` and
`High-Impact` finding from both reviews in a concise table (posted on the PR or
confirmed with the operator):

| Review & ID | Severity | Finding Summary | Disposition (`Fix` / `Clarify` / `Re-run` / `Defer to Paper NN`) | Rationale / Target Commit |
| --- | --- | --- | --- | --- |

- **Escalate before editing** if any `Blocking` finding requires re-running
  benchmarks/baselines, narrowing the paper's core thesis, or changing an
  external-baseline harness.

### 2. Apply Revisions & Cross-Check Consistency
When fixing accepted findings:
- **Propagate changes end-to-end:** If a table number, metric definition, or
  caveat changes in the body, immediately check and update the **Abstract**,
  **Introduction**, **Figure captions**, **Limitations**, and **Conclusion** so
  no stale headline survives.
- **Keep prose subtractive:** Cut duplicated explanations and tighten dense
  paragraphs while applying fixes—never bolt defensive sub-clauses onto
  already-long sentences.
- **Re-verify examples and receipts:** Any edited `.fab` / code listing must be
  re-executed on the pinned toolchain and its edge cases re-tested.

### 3. Camera-Ready Mechanical & Visual Audit
Run all automated and visual checks on the revised manuscript:
1. Full verified build (`./scripta/build` or repo equivalent) — zero compiler
   warnings, verbatim output match, PDF round-trip check, zero missing glyphs,
   zero undefined citations/references.
2. Deterministic manuscript lint:
   ```bash
   python3 <skill-dir>/scripts/paper-lint.py --paper-dir <path/to/paper> --log <build.log>
   ```
   Confirm **zero** `Overfull \hbox` and zero blocking lint errors.
3. Repo public-hygiene check (e.g., `./scripta/check-public-hygiene`).
4. **Mandatory Page-by-Page Visual PNG Inspection:** Do **not** rely on
   `pdftotext` or `0 Overfull \hbox` alone. Render **every** page of the final
   compiled PDF to an external scratch directory outside the git worktree:
   ```bash
   pdftoppm -png -r 130 <paper>.pdf <external-scratch-dir>/page
   ```
   Visually inspect every rendered page image and fix any defect before
   shipping:
   - Unscaled, comfortably readable table font sizes across all portrait and
     landscape tables (zero `\adjustbox`/`\resizebox` micro-scaling; tables
     flush with captions and footnotes).
   - Zero multi-inch blank whitespace voids above or below floats.
   - Zero orphaned section headings at page bottoms (`\needspace` if needed),
     zero `Overfull \vbox` or page-number collisions, clean landscape page
     styling, crisp figures, and no 2–4 line trailing orphan final pages.

### 4. Short Delta Shepherd Check
Run one focused high-end delta check verifying *only* that:
- Every `Blocking` item in the disposition matrix is genuinely resolved in the
  compiled PDF/LaTeX.
- No revision introduced a new contradiction between the Abstract, tables, and
  Limitations section.

### 5. Scrub, Archive Reviews & Ship
1. Archive both independent reviews under `papers/<slug>/reviews/` as
   `YYYY-MM-DD-review-01.md` and `YYYY-MM-DD-review-02.md`:
   - **Scrub:** Strip absolute local paths, `file://` URIs, agent tool logs,
     private commit SHAs, internal hostnames, and private repo internals.
     Normalize paths to repo-relative form.
   - **Preserve candor:** Keep hard criticisms and counter-evidence intact, and
     note in the header which revision was reviewed and which PRs addressed the
     findings.
2. Synchronize the series index (`papers/README.md`) with the published title,
   version tag, date, and PDF link (never commit built PDFs if Pages builds
   them from LaTeX).
3. Re-run public hygiene, mark the PR ready, merge when checks are green, and
   close the parent `charter` epic.

## Done When

- [ ] Every `Blocking` finding from both `t0` reviews is resolved or explicitly
      dispositioned with operator sign-off.
- [ ] Verified build, `paper-lint.py`, public hygiene, and mandatory
      page-by-page PNG visual audit are all green.
- [ ] Short delta shepherd pass confirms zero lingering blockers or
      abstract/body contradictions.
- [ ] Both reviews are scrubbed and archived under `reviews/`; series index is
      updated; PR is merged and parent epic is closed.
