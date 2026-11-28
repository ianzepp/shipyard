---
name: polish
description: Disciplined per-file improvement loop with a subtractive bias — correctness → cleanliness → housekeeping → tests → docs → commit. Use after a PR gate passes or on specific files.
---

# Polish

Per-file improvement loop with a subtractive bias: **one primary source file per
iteration**. Supporting edits are allowed only when directly coupled (matching
tests, fixtures/helpers, technical docs describing the file or its coverage,
contract-preserving caller/callee adjustments). Source comments belong to the
primary file. Stop and report if work escapes this boundary.

**Preconditions:** runs on a clean tree after a [factory](../factory/SKILL.md#order)
PR gate passes (as separate commits on the PR branch) or in a dedicated polish
PR on user-named files. Never fold foreign edits or bug fixes into polish
commits; obey factory's [git safety rule](../factory/SKILL.md#github-workflow).

## File List

Use the user's explicit list or the PR's changed primary source files (exclude
generated, vendored, lock, build, cache, fixture-only, and third-party files);
traverse in stable sorted serial order.

## Per-File Loop

| # | Step | Gate |
| --- | --- | --- |
| 0 | Confirm target has no foreign edits and PR gate (if in factory) passed | Clean target; else stop and report |
| 1 | Read file, nearby tests, related docs, surrounding context | Contract understood |
| 2 | `correctness` check → bugs, invariant breaks, races, data loss | No silent regressions (see bug rule below) |
| 3 | `cleanliness` lens on this file → **subtractive first** (dead code, redundant abstractions, unused fields/imports/helpers), then naming/structure/complexity; no behavior change or aesthetic-only churn | Maintainability ↑; every survivor defended |
| 4 | `housekeeping` lens → stale patterns, test/prod boundary (per repo convention), convention drift | Hygiene aligned |
| 5 | Create/update directly matching tests | Useful coverage for changed behavior |
| 6 | Review source presentation per repo policy; update directly related technical docs | Charter/rationale/contract grounded |
| 7 | Targeted validation only: exact test filter, single-package test, linter, focused typecheck with short timeout (no full suite per file; broaden once at cycle end) | Targeted checks green |
| 8 | Inspect diff for scope leakage | Only this unit touched |
| 9 | Commit per file (see [Recording](#recording)) | Next file |

If a file needs no useful change, skip it — never force an edit or empty commit.

**Bug discovered in Step 2:** never mix a bug fix into a polish commit. Pause
polish, commit any finished polish edits first, land the fix as a separate
repair commit (with `red_first: yes`), rerun affected PR gate checks
([factory's Polish reopen](../factory/references/loop.md#polish)), then resume.
Standalone, report the bug or file an issue.

## Design Taste

Treat absence as the default and make every survivor defend itself:

- **Subtractive first:** ask what can leave before adding anything; default
  answer to "add X" is "no, unless."
- **Defended survivors:** every retained dependency, field, public symbol, or
  abstraction needs evidence of a caller, contract, or invariant (analysis gate,
  not a demand for comments).
- **Don't unify different masters:** split within-file types/helpers serving
  different constraints (wire vs in-memory, request vs response, config vs
  runtime); file an issue for cross-file false unifications rather than crossing
  the file boundary.
- **Make bad states unconstructable:** replace validate-after checks with
  construct-correct types/constructors when behavior stays identical.
- **Grounded comments only:** keep comments for non-obvious constraints,
  rejected alternatives, invariants, safety, recovery, or supported history;
  delete narration/paraphrase; never invent rationale.
- **Leave a ratchet:** when hardening a rule (e.g. no bare `.unwrap()`, no
  silent `let _ =`), add or tighten a shrink-only budget test where supported.

**Load-bearing guard:** before deleting non-obvious code (defensive sync,
fallbacks, validation), distinguish *load-bearing absence* from *deferred dirt*.
If evidence is insufficient, preserve it and note the candidate.

## Source Presentation

Follow repo source-documentation policy after correctness and structure settle:
keep/refine stable file charters; add charters only when policy requires and
evidence supports; delete narration, volatile inventories, and movable
numbering; update external docs only when the file edit makes their contract
stale. Claim strength must never exceed inspected evidence. A doc-only
improvement to the primary file is valid polish; repo-wide doc retrofits are
out of bounds.

## Recording

One commit per changed primary file (primary + coupled supporting files; stage
only those; never run parallel git lock operations):

- Subject: `polish(<scope>): <concise improvement>`
- `Polish-Primary: <path>` *(exactly one — used by `suggest-polish-files.py`)*
- `Polish-Supporting: <path>` *(optional)*

## Candidate Ranking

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
`.polishignore` or `--exclude <glob>`. Scores are routing hints, not quality
verdicts (high churn + high pressure = strong per-file candidate; high pressure
+ low churn = deliberate `cleanliness` issue).

## Reporting

Keep progress terse: per-file one-line status (file, supporting files, targeted
check, commit hash or skipped), and a cycle-end summary (broader check run,
polished files, skipped files, boundary issues filed).

## Anti-patterns

Skipping correctness for cleanliness; folding bug fixes into polish commits;
running full suites per file; forcing edits on clean files; leaking edits
beyond one primary unit; deleting unconfirmed load-bearing code; inventing
rationale; parallel git mutations; treating churn scores as quality verdicts.
