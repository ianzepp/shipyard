---
name: polish
description: Disciplined per-file improvement loop with a subtractive bias — correctness → cleanliness → housekeeping → tests → docs → record. Use for polish, polish pass, polish loop, or polishing specific files.
---

# Polish

Per-file improvement loop with a subtractive bias: **one primary source file per
iteration**. Supporting edits are allowed only when directly coupled (matching
tests, fixtures/helpers, technical docs describing the file or its test
coverage, contract-preserving caller/callee adjustments). Source comments belong
to the primary file. Stop and report if work escapes this boundary.

**Preconditions:** runs only on accepted work when no slice is in progress
(after a [factory](../factory/SKILL.md#order) phase gate passes, or on
user-named files). Keep polish edits separate from slice work. If a target file
has foreign changes, stop and report. Obey factory's
[git safety rule](../factory/SKILL.md#workflow).

## File List

Use the user's explicit list or derive via repo conventions; exclude generated,
vendored, lock, build, cache, fixture-only, and third-party files; traverse in
stable sorted serial order.

## Per-File Loop

| # | Step | Gate |
| --- | --- | --- |
| 0 | Confirm target is accepted, no slice in progress, no foreign edits | Clean target; else stop and report |
| 1 | Read file, nearby tests, related docs, surrounding context | Contract understood |
| 2 | `correctness` check → bugs, invariant breaks, races, data loss | No silent regressions (see bug rule below) |
| 3 | `cleanliness` lens on this file → **subtractive first** (remove dead code, redundant abstractions, unused fields/imports/helpers), then naming/structure/complexity; no behavior change or aesthetic-only churn | Maintainability ↑; every survivor defended |
| 4 | `housekeeping` lens → stale patterns, test/prod boundary (per repo convention), convention drift | Hygiene aligned |
| 5 | Create/update directly matching tests | Useful coverage for changed behavior |
| 6 | Review source presentation per repo policy; update directly related technical docs | Charter/rationale/contract grounded |
| 7 | Targeted validation only: exact test filter, single-package test, linter, focused typecheck with short explicit timeout (no full suite per file; broaden once at cycle end or report why if shared infra demands it) | Targeted checks green |
| 8 | Inspect diff for scope leakage | Only this unit touched |
| 9 | Record change per workflow (see [Recording](#recording)) | Next file |

If a file needs no useful change, record it as inspected and skip (never force
an edit or commit).

**Bug discovered in Step 2:** never mix a bug fix into a polish edit. Pause
polish, make already-finished polish edits durable per the workflow (or a
checkpoint), and route the bug to `slicer` rework mode (a) — inside factory this
reopens the phase gate per [factory's Polish reopen
sequence](../factory/references/loop.md#polish) before polish resumes;
standalone, report the finding to the user.

## Design Taste

Treat absence as the default and make every survivor defend itself:

- **Subtractive first:** ask what can leave before adding anything; default
  answer to "add X" is "no, unless."
- **Defended survivors:** every retained dependency, field, public symbol, or
  abstraction needs evidence of a caller, contract, or invariant (analysis gate,
  not a demand for comments).
- **Don't unify different masters:** split within-file types/helpers serving
  different constraints (wire vs in-memory, request vs response, config vs
  runtime); report cross-file false unifications instead of crossing the file
  boundary.
- **Make bad states unconstructable:** replace validate-after checks with
  construct-correct types/constructors when behavior stays identical.
- **Grounded comments only:** keep comments for non-obvious constraints,
  rejected alternatives, invariants, safety, recovery, or supported history;
  delete narration/paraphrase; never invent rationale.
- **Leave a ratchet:** when hardening a rule (e.g. no bare `.unwrap()`, no
  silent `let _ =`), add or tighten a shrink-only budget test where supported.

**Load-bearing guard:** before deleting non-obvious code (defensive sync,
fallbacks, validation), distinguish *load-bearing absence* from *deferred dirt*.
If evidence is insufficient, preserve it and report the candidate.

## Source Presentation

Follow repo source-documentation policy after correctness and structure settle:
keep/refine stable file charters; add charters only when policy requires and
evidence supports; use section headings only when they aid navigation; delete
narration, volatile inventories, and movable numbering; update external docs
only when the file edit makes their contract stale. Claim strength must never
exceed inspected evidence (escalate ambiguous ownership/history rather than
inventing prose). A doc-only improvement to the primary file is valid polish;
repo-wide doc retrofits or cross-module rewrites are out of bounds.

## Recording

Follow [factory's Workflow](../factory/SKILL.md#workflow).

- **Committing workflows:** recommended one commit per changed primary file
  (primary + coupled supporting files; stage only those; never run parallel git
  lock operations):
  - Subject *(suggested)*: `polish(<scope>): <concise improvement>`
  - `Polish-Primary: <path>` *(exactly one — used by `suggest-polish-files.py`;
    without it, ranking falls back to `.polish-inspected.json`)*
  - `Polish-Supporting: <path>` *(optional)*
- **Non-committing workflows:** leave edits per file for the workflow/user,
  report changed paths with a suggested commit message, and record changed and
  inspected files in `.polish-inspected.json`.

## Candidate Ranking and Inspection Tracking

`<skill-dir>` is this skill's install path (Claude Code plugin:
`${CLAUDE_PLUGIN_ROOT}/skills/polish`).

```bash
# Rank files by churn since last recognized polish commit
python3 <skill-dir>/scripts/suggest-polish-files.py --repo <repo-root> [--json --limit 15]

# Optional Rust structural pressure companion (keep churn and pressure signals separate)
python3 <skills-root>/cleanliness/scripts/rust-structure-census.py \
  --repo <repo-root> --path <source-root> --limit 30
```

Recognized polish commits: `polish(scope):…`, legacy `Polish …`, `<scope>:
polish …`, or any commit with `Polish-Primary:`. Exclude unpolishable paths via
repo-root `.polishignore` or `--exclude <glob>`. Scores are routing hints, not
quality gates (high churn + high pressure = strong per-file candidate; high
pressure + low churn = deliberate `cleanliness` work).

**Record every inspected file** (unchanged clean files, and changed files in
non-committing workflows) at pass end:

```bash
python3 <skill-dir>/scripts/polish-inspected.py --repo <repo-root> --files <paths...>
python3 <skill-dir>/scripts/polish-inspected.py --repo <repo-root> --prune   # remove modified entries
python3 <skill-dir>/scripts/polish-inspected.py --repo <repo-root> --list    # list current entries
```

`.polish-inspected.json` (at repo root) is a bookkeeping file excluded from
slice scope and clean-tree checks; record it per the workflow (e.g. folded into
the last polish commit, or `polish: record inspected files` with no
`Polish-Primary:` trailer).

## Progress Reporting

- **Per file:** primary file, supporting files, validation (ran/deferred/broadened
  + reason), commit hash+subject (or changed paths) or skip reason, boundary
  notes.
- **Cycle end:** run broader validation once; summarize polished,
  inspected-unchanged, skipped, validation coverage, and commits/paths.

## Anti-patterns

Skipping correctness for cleanliness; folding bug fixes into polish edits;
polishing during an active slice; running full suites per file; forcing commits
on clean files; leaking edits beyond one primary unit; deleting unconfirmed
load-bearing code; inventing rationale or rewriting cross-module charters;
parallel git mutations; treating churn scores as quality verdicts.
