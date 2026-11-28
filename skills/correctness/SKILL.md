---
name: correctness
description: Hunt behavioral bugs, invariant breaks, races, and data-loss risks.
---

# Correctness

Deep behavioral correctness analysis and repair: wrong output, silent data loss,
corruption, races, hangs, API misuse, broken invariants, and unsafe boundaries.
Not general cleanup or style review.

| Skill | Question |
| --- | --- |
| `correctness` | Does the code behave correctly? |
| [poker-face](../poker-face/SKILL.md) | Does the work satisfy every promised requirement? |
| Read-only diagnosis | What caused the observed failure before any fix? |

A factory phase can satisfy requirements (`poker-face`) and still be
behaviorally wrong (`correctness`); both must clear before checkpoint.

## Modes and Factory Use

| Mode | Use when | Behavior |
| --- | --- | --- |
| **Read-only** | Review, audit, bug hunt, assessment, or "correctness pass" without an explicit fix request | Report findings by severity with root-cause fix direction (no patches, no file edits); non-mutating checks only |
| **Update** | Fix, patch, repair, or scoped failing tests | Analyze first; fix `CRITICAL` and `HIGH`; fix `MEDIUM` only when clearly surgical; never churn `LOW` unprompted; validate |

When wording is ambiguous: default to read-only for broad audits and update for
scoped bug reports or failing tests.

**Inside [factory](../factory/SKILL.md)** (canonical sequence in
[Order](../factory/SKILL.md#order)):

- **Slice sign-off read (read-only):** inspect the slice diff; any `CRITICAL` or
  `HIGH` (≈ `P0`/`P1`) returns the slice to its implementer; `MEDIUM` and `LOW`
  become ledger notes.
- **Phase gate review (read-only):** inspect the phase change set; blockers
  route to `slicer` rework mode (a).
- **Correctness-mode phases (update):** fixes still feed `slicer` and land as
  `red_first: yes` slices through sign-off, never ad-hoc edits. See
  [correctness-mode](../factory/references/correctness-mode.md).

## Shared Rules

- Fix root causes, not symptoms; preserve correct behavior; never trade one
  defect for silent error swallowing or hidden defaults.
- Use guard clauses and early returns over deep nesting; keep error paths
  meaningful and actionable.
- Do not widen into formatting, naming, dependency additions, or broad refactors
  unless required for an honest fix. If the root cause is a large design flaw,
  make the smallest safe corrective change or recommend `consequences`.
- **Hygiene ratchet awareness:** when a fix removes a tracked debt pattern in a
  repo with a hygiene ratchet test, lower the corresponding budget constant;
  never introduce new tracked debt or raise a budget.
- **Confidence calibration:** never hedge when code is concretely wrong, and
  never fabricate certainty when intent is unclear — separate confirmed bugs
  from plausible risks and name the missing context.

## Severity and Output Format

Severity aligns with factory's canonical scale
([Verdicts and Severity](../factory/SKILL.md#verdicts-and-severity)):

| Severity | Meaning | Update-mode action |
| --- | --- | --- |
| **CRITICAL** *(≈ P0)* | Data loss, crash, security breach, or silently wrong output | Fix |
| **HIGH** *(≈ P1)* | Incorrect behavior under realistic conditions | Fix |
| **MEDIUM** *(≈ P2)* | Correctness risk hinging on input/environment assumptions | Fix only when clearly surgical; else report/defer |
| **LOW** *(≈ P2)* | Fragile pattern increasing future bug risk | Report as note; do not churn |

For each finding report:

- **[SEVERITY] Summary** (`confirmed` | `likely` | `plausible`)
- **Location:** `path:line` or symbol
- **What's wrong:** precise defect description
- **Why it matters:** concrete failure sequence, not hand-waving
- **Fix direction** *(read-only)* / **Fix** *(update)*: root-cause direction or
  specific code change

## Domain Split

For broad project-wide passes, split into logical domains and run serially (or
parallel subagents per domain when available, reporting which mode was used):

- API boundaries, routing, auth, input validation
- Persistence, migrations, transactions, data integrity
- Concurrency, background jobs, lifecycle, cancellation, cleanup
- Domain invariants, state transitions, business rules
- Serialization, parsing, protocol compatibility, external integrations
- Tests, fixtures, mocks, validation gaps hiding regressions

Deduplicate findings by root cause across domains, promote only source-grounded
issues, apply fixes by severity in update mode, and report domain coverage.

## Workflow

1. **Orient:** detect language/toolchain from manifests; read `AGENTS.md` /
   `CLAUDE.md` / `README.md`; check for a hygiene ratchet test; inspect dirty
   state without trampling foreign work; state language, scope, mode, and
   validation plan before editing.
2. **Load language lens:**
   - Rust: [references/correctness-rs.md](references/correctness-rs.md)
   - TypeScript / JavaScript: [references/correctness-ts.md](references/correctness-ts.md)
   - Go: [references/correctness-go.md](references/correctness-go.md)
   - Python: [references/correctness-py.md](references/correctness-py.md)
   Apply per component in multi-language repos; run a narrower manual pass for
   other languages.
3. **Analyze before editing:** establish expected behavior from tests, callers,
   and nearby modules; check the dimensions in the loaded language lens.
4. **Fix** *(update mode only)*: apply root-cause fixes by severity and lower
   any reduced hygiene ratchet budgets.
5. **Validate:** run the narrowest repo-native checks that prove the change
   (widen at checkpoints). In read-only mode, run non-mutating checks only.
6. **Report:** mode, domain split (serial or subagents), findings/fixes,
   validation run, and remaining risks or blind spots (say plainly if zero
   actionable findings).
