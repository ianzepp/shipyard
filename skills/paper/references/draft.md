# Paper Subdomain: `draft`

**Mode:** Write (creates the manuscript PR branch, LaTeX sources, verified
examples, BibTeX, and reproducible build driver).  
**Recommended tier:** `t2` / `t1`.  
**Goal:** Synthesize the locked `charter` and completed `research-*` evidence
reports into a clean, compiling, verified draft PR that passes the mechanical
pre-review gate *before* dispatching `t0` reviewers.

## Hard Rules

1. **Strictly evidence-bound:** Every technical claim, metric, table number,
   equation, listing output, and peer comparison must trace directly to a
   completed `research-*` report (or live verified receipt). Never invent
   benchmarks, unverified claims, or citations from memory. If a needed fact is
   missing, record it explicitly in the PR body under `Evidence Gaps` rather
   than fabricating prose.
2. **Write for publication, not as a changelog:** Organize around concepts,
   mechanisms, and empirical findings—never release-notes dumps or commit
   history narration.
3. **External-reader lens (public boundary):**
   - Zero private repository paths, internal hostnames, private issue/PR
     numbers, internal CI flags, or workspace slang.
   - Replace internal struct/enum/crate names with the clean public terms mapped
     in `research-codebase`.
   - Define every non-standard shorthand, glyph, notation, and acronym on first
     use; never visually overload a prose math symbol with a language operator.
4. **Honest boundaries and internal consistency:**
   - State open-core/licensing boundaries, unshipped features, losing regimes,
     and threats to validity plainly in both the abstract/intro and dedicated
     limitations sections.
   - Never contradict a table or limitations section with an overbroad abstract
     headline ("zero ambiguity", "beats X at every scale" when a row loses).
   - Verify every announced count matches its list ("four constructs" = 4
     bullets).
5. **Prose economy & scannability:**
   - Keep paragraphs focused (avoid `> 250`-word multi-topic walls).
   - Keep table cells crisp (1–2 lines) and never duplicate whole paragraphs
     across sections.
   - Quote listing outputs verbatim from `research-examples` and assert them in
     the build script where possible.

## Mandatory Pre-Review Mechanical Gate

Before opening or marking the draft PR ready for `t0` reviews, **all** of the
following must pass and be recorded in the PR body:

1. **Verified build:** Run the paper's reproducible build driver (checking &
   executing all listings, verifying PDF text round-trip, checking zero
   `Missing character` and zero undefined citations/references).
2. **Deterministic manuscript lint:**
   ```bash
   python3 <skill-dir>/scripts/paper-lint.py --paper-dir <path/to/paper> [--log <build.log>] [--jargon-file <patterns.txt>]
   ```
   Resolve every error (`Overfull \hbox`, missing glyphs, undefined refs,
   `TODO`/`TBD` markers, BibTeX errors, jargon leaks) and audit every warning
   (bullet-count mismatches, mega-paragraphs, overclaim phrases).
3. **Repo hygiene gate:** Run any repository public-hygiene checker (e.g.,
   `./scripta/check-public-hygiene`). Ensure no scratch evidence files,
   charter notes, or local build logs sit inside the git worktree (store
   scratch artifacts outside the repository checkout).
4. **Claim-vs.-Receipt spot check:** Confirm every headline number in the
   abstract, tables, and captions matches the raw receipt / evidence report
   exactly (and check that units `GB` vs. `GiB` are consistent). Also verify
   every `Figure`/`Listing` caption label matches its prose reference (`Listing`
   vs. `Figure`).

## PR Handoff & Explicit Draft-Issue Closeout

Opening a PR with `Refs #<draft-issue>` does **not** close `#<draft-issue>`,
which would leave the downstream `review-*` children permanently blocked until
merge. Complete the handoff in three explicit steps once the mechanical gate is
green:

1. **Open the frozen manuscript PR** (draft or review-ready per repo policy)
   linking `Part of #<epic>` and `Refs #<draft-issue>` (never `Fixes`, since
   the manuscript PR stays open through `review-*` and `polish`), containing:
   - Pinned source SHA & toolchain version.
   - Executed verification summary (`build`, `paper-lint.py`, public hygiene,
     page count).
   - Explicit list of any remaining `Evidence Gaps` or `Open Decisions`.
2. **Close `#<draft-issue>` without merging the PR:** Post a terse handoff
   comment on `#<draft-issue>` recording the manuscript PR URL, exact frozen
   `head` SHA, and executed verification results, then close `#<draft-issue>`
   (`gh issue close #<draft-issue> --reason completed`) so the `blocked_by`
   edges on both `review-*` issues clear immediately.
3. **Hand off Wave 3 (`review-technical` and `review-community`) for two
   distinct `t0` model families:** Comment the manuscript PR URL and frozen
   `head` SHA onto both review child issues, and label **both** review issues
   `needs:human` so the operator or multi-model harness launches two
   independent read-only `t0` sessions—checked out to that exact frozen PR head
   SHA—on two distinct model families (or invokes a repo-owned review workflow
   that checks out the frozen SHA and explicitly selects each lens and model
   family). *(Never apply `needs:auditor` to Wave 3: Shipyard's built-in
   auditor checks out `main` rather than the unmerged PR branch, treats issue
   text as untrusted data rather than instructions, and uses one fixed role.
   Never apply `status:pick`, which dispatches implementation agents.)*

## Done When

- [ ] Complete manuscript, verified examples, BibTeX, and reproducible build
      driver committed on the PR branch.
- [ ] Every claim, number, and citation traces to `research-*` evidence reports.
- [ ] Full verified build, `paper-lint.py`, and repo public-hygiene check pass
      with zero blocking mechanical errors.
- [ ] Manuscript PR opened with `Refs #<draft-issue>` at a frozen head SHA,
      `#<draft-issue>` closed with handoff evidence, and both `review-*` child
      issues annotated with the PR URL + SHA and routed per the charter's
      dual-family Wave 3 rule.
