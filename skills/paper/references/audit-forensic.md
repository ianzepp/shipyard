# Paper Subdomain: `audit-forensic` (Pre-Publication Receipt & Cross-Artifact Audit)

**Mode:** Forensic audit + surgical fix PR (or read-only audit report when requested).  
**Recommended tier:** `t1` / `t0` (followed by an independent read-only cold-diff PR review).  
**Goal:** Verify every prose number, derived ratio, repeat count, hardware field, toolchain version, and companion artifact (dataset cards, demo READMEs, external briefs) against raw immutable receipts before external publication, arXiv submission, or partner co-marketing.

> **Why this subdomain exists:** Automated table/plot checkers verify structured cells, and conceptual `review-technical` cold reads catch design/baseline flaws—neither exhaustively reconciles **prose rung pairings, rounding, unrecorded version tags, repeat-count disclosures, and companion dataset/demo drift**. Run `audit-forensic` right before external release or whenever an already-merged paper is about to be linked publicly.

---

## Phase 0: Build the Ground-Truth Ledger (Before Reading Prose)

Never audit prose against memory or earlier summaries. Start by generating a deterministic provenance and metadata ledger directly from all pinned JSON receipts (plus any cited historical archives and companion mirror directories):

```bash
python3 <skill-dir>/scripts/receipt-provenance-dump.py \
  --receipts <path/to/pinned-runs-dir> [<path/to/archive-runs-dir> ...] \
  [--mirror-dir <path/to/companion-demos-or-raw-dir>] \
  [--default-reps 3]
```

Inspect every section of the emitted ledger before opening the manuscript:
1. **Hardware inventory & exact SI/IEC capacities:** Confirm exact GPU/CPU SKU names (including single-card vs. multi-card variants, e.g., `PC` vs. `AC`), `memory.total [MiB]` converted to both binary (`GiB`/`TiB`) and decimal (`GB`/`TB`), `clocks.max.*`, `power.limit` (never mislabel a power limit as `TDP` unless the receipt records TDP), and `driver_version`.
2. **Recorded vs. `<UNRECORDED>` toolchain versions:** Note which fields are actually logged (`nvcc`, `torch_env`/`pytorch_version`, `triton`, container image tag, domain library wheels, `forcing_mode`) and which are `<UNRECORDED>`.
3. **Non-default repeat counts:** Note every workload/framework/case whose `reps` or sample count differs from `--default-reps`.
4. **Non-`ok` rows & verbatim errors:** Capture every `OOM`/`ERR` row and verbatim toolchain failure message (e.g., `ptxas fatal: ...`).
5. **Mirror parity:** Check SHA-256 equality and JSON key diffs against mirrored receipts in companion repos (e.g., `demos/` or dataset staging).

---

## Phase 1: Six-Axis Forensic Audit (Script-Driven, External Scratch Only)

Write a disposable Python audit script in an **external scratch directory outside the git worktree** (never inside the target repo) and systematically audit every `.tex` file (Abstract, Introduction, summary tables, Sections, Figure captions/TikZ data, Limitations, Conclusion, Appendices) plus companion artifacts across six axes:

### Axis 1: Metric-to-Configuration (Rung) Pairing
- Verify every headline number in the **Abstract**, **overview table**, **captions**, and **Conclusion** is bound to its exact `(hardware, P, shape/rung, precision, timing_scope)` tuple.
- Hunt specifically for **silent cross-rung pairing**:
  - Peak isolated kernel metric from one configuration paired in the same clause with end-to-end throughput, memory footprint, or parameter count from a different configuration.
  - Cross-hardware speedup ratios computed from mismatched rungs (e.g., comparing Device A's max rung against Device B's larger rung under a clause scoped to Device A's memory limit).

### Axis 2: Derived Arithmetic & Rounding
- Recompute **every** derived number in prose directly from raw receipt floats:
  - Ratios, speedups, scaling multipliers, parallel efficiency %, `% of baseline`, trailing %, VRAM savings %, and effective bandwidths.
  - SI vs. IEC memory capacities (`MiB × 1024^2 / 10^9` vs. `MiB / 1024`) and timer-proxy gaps (`gpu_ms_median` vs. `wall_ms_median`).
  - Domain conversions (e.g., simulated days per wall day, wall days per simulated day, step budgets, cost math).
- Flag any rounding error (e.g., `1.0348` written as `1.04`, `2.307 TB` truncated to `2.30 TB`) or inconsistent decimal precision across paired ranges.

### Axis 3: Timing Scope & Baseline Framing Discipline
- Keep isolated device kernel timings strictly separated from end-to-end wall/step timings in both prose clauses and table headers (never place an `exec` number inside an "isolated kernel compute" parenthetical, or label a table column `loop_gpu` when rows report `gpu_busy_per_part`).
- Verify every comparative claim (`vs nvcc`, `vs PyTorch eager`, `vs torch.compile`, `vs library X`) states its exact scope and caveat cleanly—never write `"only X fits"` if a compiled baseline also fits while only the eager baseline OOMs.
- Verify every baseline asymmetry (omitted setup/clear/transfer costs, static vs. dynamic step size, forcing-mode provenance) is disclosed consistently across methodology, tables, and limitations.

### Axis 4: Recorded vs. Unrecorded Toolchain & Hardware Provenance
- **Strict attribution rule:** Never assert a software version, wheel tag, or container image as pinned on a run whose receipt omitted it—even if an earlier receipt on the same host logged that version. Mark the pinned receipt's field as unrecorded and attribute the earlier version tag strictly to the earlier receipt.
- Quote logged failure messages verbatim (never paraphrase CLI flags that were not logged) and explicitly disclose whenever sub-component versions (such as bundled Triton semver or container tags) were not captured in the receipt.
- Match exact hardware telemetry field semantics (`max SM clock` vs. `current SM clock`, `power limit` vs. `TDP`, distinct card SKUs across single-card vs. multi-card runs).

### Axis 5: Source-to-Prose Census
- Programmatically recount every source-code figure cited in prose:
  - Total and per-workload LOC counts from live source files.
  - Buffer/tensor allocation counts, per-element byte breakdowns, and specific file/line references (e.g., single-line precision toggles).
  - Exact repeat counts per framework and case (verifying statements like `"2 repeats on X"` do not omit another framework that also ran 2 repeats).

### Axis 6: Companion Artifact Parity & Public Hygiene
- **Dataset cards & exports (`datasets/<slug>/`):** Cross-check title, hardware/CUDA versions, SI/IEC capacities, co-equal timing scopes in highlight tables, and run `export.py --check`, `dataset-lint.py`, and `--stage` verification.
- **Companion demo/repro repos:** Check README headline tables, receipt SHA-256 parity, binary/decimal capacity labels, version distinctions (frozen older releases vs. current paper revision), and partner/brand spelling (respecting each repo's public-hygiene policy).
- **Public-repo hygiene:** Confirm zero private paths, internal hostnames, private repo internals, or forbidden vendor strings leak into public manuscripts or commits.

---

## Phase 2: Surgical Fixes, Verified Rebuild & Visual Audit

When operating in audit+fix mode:
1. Create a clean isolated worktree off `origin/main` (never edit directly on `main`).
2. Apply minimal, surgical fixes propagating every correction consistently across Abstract, Table 1, body sections, captions, Limitations, Conclusion, Appendices, and companion dataset cards.
3. Run **all** mechanical verification gates:
   - Full verified paper build (`./scripta/build` or repo equivalent) with the exact pinned toolchain, receipt cross-check script, zero `Overfull \hbox`, zero missing glyphs, zero undefined citations/references.
   - `python3 <skill-dir>/scripts/paper-lint.py --paper-dir <path/to/paper> --log <build.log>`
   - Companion dataset checks (`export.py --check`, `dataset-lint.py`, staged bundle lint) when dataset files are touched.
   - Repository public-hygiene check (e.g., `./scripta/check-public-hygiene`).
4. Render every modified PDF page via `pdftoppm -png -r 140` into external scratch and visually inspect all edited pages for layout/wrapping regressions.

---

## Phase 3: Cold-Diff PR Gate

1. Commit explicitly staged files with a clean public-facing message, push a `peer/<topic>` branch, and open a non-draft PR targeting `main`.
2. Let an independent read-only cold-diff PR reviewer audit the exact diff against the raw receipts.
3. Fix every valid blocking finding, re-run the verified build, push, and merge only when all CI and review checks are green. Clean up the temporary worktree afterward.

---

## Phase 4: Required Handoff Deliverable (Canonical Verified Fact Sheet)

Conclude every `audit-forensic` pass with a concise **Handoff Report** so downstream authors (blog posts, social threads, spec sheets, demo READMEs, partner reviews) stay in lockstep with the published paper:

```markdown
## 1. Confirmed Issues Found & Fixed
| File & Line | Before | After | Receipt / Math Basis |
| --- | --- | --- | --- |

## 2. Companion Repo / Downstream Sync Checklist
- [ ] Dataset Hub re-upload (if Dataset Card changed)
- [ ] Companion demos/READMEs (brand spelling, SI/IEC units, receipt metadata diffs)

## 3. Canonical Verified Fact Sheet (<paper-id>, <toolchain-version>)
### Hardware & Toolchain Provenance
- Exact recorded versions vs. explicitly unrecorded fields

### Per-Workload Verified Tuples
- Exact matched (hardware, P, shape/rung, precision, timing_scope) numbers
- Explicit "Do Not Pair / Do Not Claim" guardrails
```

---

## Anti-Rationalization

| Rationalization | Rebuttal |
| --- | --- |
| "Tables and plots already pass `verify-receipts.py`." | Automated table checks do not catch prose rung swaps, rounding drift, misstated repeat counts, hardware field mislabels, or dataset-card drift. |
| "The host had version X in yesterday's receipt, so list X on today's pinned run." | If the pinned receipt omitted a wheel or compiler version, mark it unrecorded and attribute X strictly to the receipt that logged it. |
| "Skip checking companion dataset cards and demo READMEs." | External partners and readers audit the dataset card and demo README alongside the paper; drift there undermines the entire release. |
| "It's just small wording edits—skip the cold-diff PR review." | Editing authors carry blind spots; independent cold-diff review consistently catches leftover unpinned tags and parenthetical scope leaks. |

## Done When

- [ ] `receipt-provenance-dump.py` ledger has been generated and reconciled against every prose section, table, caption, and appendix.
- [ ] All six audit axes (rung pairing, derived arithmetic/rounding, timing scope, recorded vs. unrecorded provenance, source census, companion artifact parity) have been checked programmatically via external scratch scripts.
- [ ] Every confirmed issue is fixed, rebuilt in verified mode, visually inspected as rendered PNGs, and passes `paper-lint.py` + repo hygiene checks.
- [ ] PR has passed independent cold-diff review and CI checks and is merged (or read-only audit report is delivered if run in read-only mode).
- [ ] A **Canonical Verified Fact Sheet** and downstream sync checklist are delivered for lockstep updates.
