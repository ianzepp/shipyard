# Paper Subdomain: `charter`

**Mode:** Planning only (creates/updates GitHub tracking issues; edits zero
manuscript files).  
**Recommended tier:** `t0` or interactive operator session.  
**Goal:** Pre-register the paper's thesis, scope, non-claims, measurement rules,
and parallel research workstreams *before* any research sub-agent or benchmark
run starts.

## Why This Gate Exists

Empirical and PL papers fail most expensively when metric definitions, baseline
fairness, or non-claims are invented *during* drafting. Locking a 1-page charter
upfront prevents apples-to-oranges timings, cherry-picked baselines, and scope
drift across parallel sub-agents.

## Required Charter Sections (Epic Body)

Create one GitHub tracking epic issue (carrying the repo's epic/tracking label,
never an implementation-ready trigger label) containing:

1. **Identity & Pinned Snapshot:**
   - Paper number / slug, working title, target audience (e.g., PL/compiler
     engineers, GPU systems engineers), target page budget, and kind (*living
     overview* vs. *pinned point-in-time report*).
   - **Pinned source ref & toolchain:** exact `origin/main` commit SHA(s) and
     compiler/runtime version tag all research sub-agents must use.
2. **Thesis & Research Questions (RQs):**
   - 2–4 sentence falsifiable thesis.
   - 3–5 concrete RQs the paper will answer with evidence.
3. **Explicit Non-Claims & Boundaries:**
   - What the paper intentionally does **not** prove or measure (e.g., deferred
     to a sibling paper number, unshipped features, hardware tiers omitted).
4. **Measurement & Baseline Protocol** *(mandatory for empirical papers; omit or
   mark N/A for pure design papers)*:
   - Exact definition of every primary and secondary metric (e.g., end-to-end
     wall time vs. isolated kernel time; never equate metrics measuring
     different scopes).
   - **Baseline fairness contract:** every external baseline must use idiomatic
     memory allocation, comparable compiler optimization flags, and equal
     verification oracles; benchmark harness bugs count as blockers.
   - **Timing discipline:** warmup count, repetition count, summary statistic
     (median/geomean + variance), idle-host load ceiling, and **strict
     serialization** of live timing runs.
5. **Planned Section Outline & Page Budget:**
   - Ordered section list with 1-line purpose and rough page allocation.
6. **Ordered Child Issues (Checklist):**
   - Research fan-out children (`research-codebase`, `research-examples`,
     `research-prior-art`, and `research-baselines` when empirical).
   - `draft` child issue (blocked by all research children).
   - Two cold-read review children (`review-technical` on Model A,
     `review-community` on Model B — blocked by `draft` PR).
   - `polish` closeout child (`needs:human` — blocked by both reviews).

## Wiring Child Issues and Wave Dispatch in GitHub

1. Create each child issue **without** automation trigger labels first.
2. Include in every child issue body:
   - Exact subdomain instruction: ``Load `$paper` and follow `references/<subdomain>.md` only.``
   - Link to the parent epic (`Part of #<epic>`) and the pinned SHA/toolchain.
   - Concrete scope slice and verbatim `Done when` checklist.
3. Link every child to the epic via GitHub's native `sub_issues` API.
4. Wire native `dependencies/blocked_by` edges:
   - `draft` blocked by all `research-*` children.
   - `review-technical` and `review-community` blocked by `draft`.
   - `polish` blocked by both `review-*` children.
5. Apply stage-appropriate dispatch labels **after** all `blocked_by` edges are
   wired so every downstream wave has a concrete wake mechanism:
   - **Wave 1 (`research-*`, unblocked):** Apply `needs:auditor` to read-only
     research issues (fires immediately on label) or `status:pick` to any
     research issue that opens a branch/PR (e.g., `research-examples`).
   - **Wave 2 (`draft`, blocked by Wave 1):** Apply `status:pick` (do **not**
     leave unlabeled—`shipyard-status-pick.yml` skips blocked `status:pick`
     issues and wakes `draft` automatically once every `research-*` child
     closes).
   - **Wave 3 (`review-technical`, `review-community`, blocked by Wave 2):**
     Keep unlabeled until `draft` closes `#<draft-issue>` with the frozen PR
     head SHA. Because Shipyard's built-in `needs:auditor` workflow runs a
     single configured auditor role (accepting only `issue`, not a model route)
     and `status:pick` dispatches implementation work rather than read-only
     model selection, choose one of two supported dual-family patterns in the
     charter:
     - *Hybrid automated + second family:* `draft` applies `needs:auditor` to
       **one** review issue (Lens A or B on the repo's configured auditor
       family) and labels the **other** review issue `needs:human` so it is
       explicitly run on a different `t0` model family (never apply
       `needs:auditor` to both unless a repo-owned workflow routes them to
       distinct model families).
     - *Dual harness/operator dispatch:* `draft` labels both review issues
       `needs:human` so the operator or multi-model harness spawns two
       independent read-only `t0` sessions on distinct model families.
     *(Never apply `needs:auditor` before `draft` completes, because
     `needs:auditor` fires immediately on label without waiting for
     `blocked_by`.)*
   - **Wave 4 (`polish`, blocked by Wave 3):** Apply `needs:human` so automated
     orchestration parks cleanly for the interactive manual closeout session.

## Charter Quality Gate (Stop Conditions)

Pause and ask the operator before releasing child issues if:
- Two headline metrics are not directly comparable across systems.
- Required external baselines or hardware tiers are missing without an explicit
  non-claim.
- The scope duplicates or contradicts a sibling paper in the series index.
- The pinned toolchain or `origin/main` snapshot is ambiguous.

## Done When

- [ ] Epic issue filed with pinned SHA/toolchain, thesis, RQs, non-claims,
      measurement protocol (if empirical), and section outline.
- [ ] All child issues created, linked via `sub_issues`, and dependency-ordered
      via `dependencies/blocked_by`.
- [ ] Dispatch labels match each wave's wake mechanism (`needs:auditor` /
      `status:pick` on Wave 1, `status:pick` queued on `draft`, Wave 3 left
      unlabeled for `draft`'s explicit SHA handoff, `needs:human` on `polish`).
