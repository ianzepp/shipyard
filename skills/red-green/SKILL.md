---
name: red-green
description: Drive serious testability and coverage work through red-green loops.
---

# Red Green

Test-first tightening cycle for serious testability and unit-coverage work: map
the test surface, remove testability blockers, author and independently verify
tests in two waves, execute tests, and loop until every failure is honestly
classified and resolved.

Detailed step mechanics live in [references/workflow.md](references/workflow.md);
factory PR integration lives in
[red-green-mode](../factory/references/red-green-mode.md).

## When To Use and Modes

Use for broader/deeper automated unit coverage, logic entangled with state or
side effects, or aggressive happy/sad/edge unit testing with two-pass
verification.

Do not use for a single targeted test or routine new-behavior/bug-fix test
(already covered by `factory`'s `red_first: yes` slice sign-off), primarily
UI/E2E/integration work, untestable external setups, or repos too broken to
separate ambient failures.

Choose a mode before auditing:

- **Broad:** coverage push across a known subsystem or package.
- **Incremental:** bounded change, GitHub issue, PR diff, or failing surface.

## Hard Rules

- Complete coverage and decomposition audits before writing tests.
- **Two-wave independence:** Wave 1 authors tests (disjoint ownership); Wave 2
  verifies them against the contract without verifying its own surface. Without
  delegation, Wave 2 is a self-contained cold pass (set aside authoring notes
  and report `Evaluator mode: self-contained cold pass`).
- **Execution timing:** standalone, do *not* run tests during Wave 1 or Wave 2;
  execute after both passes. Inside [factory](../factory/SKILL.md), authored
  tests and testability refactors land as commits on the PR branch and run at
  [slice sign-off](../factory/references/loop.md#running-slices)
  ([red-green-mode](../factory/references/red-green-mode.md)).
- **Red first:** for new behavior or bug fixes, run the test before the fix (for
  new modules, stub the interface first so it fails on behavior, not missing
  import) and confirm it fails for the stated reason. A test never seen failing
  proves nothing.
- Treat testability blockers as real decomposition work.
- Classify every failure (test bug, implementation bug, design blocker, or
  ambient baseline) — never guess, never hide ambient failures, never declare
  success on unexecuted tests.

## Entry Conditions and Summary Fields

Establish before starting (stop or mark `BLOCKED` if missing/broken): named
`Target Surface`, intended behavior contract (or known limits), test runner and
command, and baseline status.

Track concisely (in the PR description/comment when working an issue/PR):
`Target Surface`, `Coverage Baseline`, `Testability Findings`, `Wave 1
Ownership`, `Wave 2 Audit`, `Failure Ledger`, and `Clearance Decision`.

## Workflow

Run [references/workflow.md](references/workflow.md):
1. Coverage audit → `Coverage Baseline`
2. Decomposition/testability audit → `Testability Findings`
3. Wave 1: author aggressive unit tests
4. Wave 2: verify and repair tests (no execution standalone)
5. Execute tests → `Failure Ledger`
6. Loop until honestly resolved

## Clearance Gate

| Decision | Meaning |
| --- | --- |
| `CLEARED` | Target surface honestly covered (Broad: material improvement across subsystem; Incremental: changed/failing surface covered with no unexplained regression); remaining failures classified |
| `NOT CLEARED` | Unresolved test, implementation, or testability defects remain in scope |
| `BLOCKED` | Ambiguity, broken environment, or boundary constraint prevents honest completion |
