# Red-Green Workflow

Step-by-step mechanics for [red-green](../SKILL.md). Mode selection, hard rules,
and clearance definitions live in `SKILL.md`; factory slice integration lives in
[red-green-mode](../../factory/references/red-green-mode.md).

## 1. Audit Current Test Coverage

Build a factual `Coverage Baseline` before editing:

- **Broad:** map the subsystem/package and identify major blind spots.
- **Incremental:** map the changed surface and immediate neighboring tests.

Check runners, coverage tooling, tested vs untested critical paths, and whether
existing coverage data is trustworthy (infer from repo layout if none exists).
Record: current test surface, blind spots, candidate modules, and baseline
failures or ambient uncertainty.

## 2. Audit Decomposition and Testability

Inspect structure blocking clean unit tests: hidden mutable state;
singletons/globals; embedded time, randomness, I/O, process, or network calls;
oversized functions mixing orchestration and decisions; heavy constructors;
branches reachable only through heroic fixtures.

Produce a concrete decomposition plan (`Testability Findings`) separating pure
logic from effects, injecting dependencies, and isolating state transitions.

## 3. Wave 1: Author Aggressive Unit Tests

Define `Wave 1 Ownership Map` with disjoint file/module boundaries (smallest
agent count preserving independence in Incremental mode). Each worker:

- owns a clear module/package/file set (never overlapping seams);
- adds deterministic unit tests covering success paths, invalid inputs,
  boundaries, nil/null, empty/degenerate collections, ordering sensitivity,
  error propagation, and locally unit-testable retry/timeout/fallback paths;
- notes behavioral ambiguities inline;
- does not run tests standalone (inside factory, tests run at slice sign-off).

## 4. Wave 2: Verify Wave 1

Independent reviewers (never auditing their own surface; without delegation, a
self-contained cold pass reporting `Evaluator mode: self-contained cold pass` in
`Wave 2 Audit Notes`) inspect Wave 1 tests against the behavior contract — no
test execution standalone:

- catch invented behavior, brittle or shallow assertions, and unreachable setup;
- tighten naming/structure and fix malformed tests;
- keep scope local in Incremental mode unless drift was introduced.

## 5. Run Tests and Record Failures

Execute tests after both waves (inside factory, targeted tests ran at slice
sign-off and this step widens at the phase gate).

For new behavior or bug fixes, confirm the test fails against unfixed code for
the stated reason first (stubbing interfaces for brand-new modules); if it
passes or fails for the wrong reason, fix the test before touching production
code. Then run narrowly first and widen by mode:

1. targeted tests for changed surfaces;
2. cheap adjacent package/module tests;
3. broader relevant suite (Broad: subsystem/suite; Incremental: proportional to
   risk).

Record in `Failure Ledger`: exact command, pre-fix red failure and reason (when
applicable), pass/fail counts, and whether each failure is pre-existing,
newly introduced, or ambiguous.

## 6. Loop Until Honestly Resolved

Classify every failure — truth over momentum (wrong green tests are worse than
red ones):

- Test contradicts contract → fix test.
- Implementation contradicts contract → fix implementation.
- Contract cannot be tested cleanly → decompose the seam first.
- Contract unknown → mark ambiguity explicitly.
- Pre-existing/environment breakage → separate and document.

Update `Failure Ledger` on each iteration (failing test, classification, action,
rerun scope, outcome). Stop when the relevant suite is green, remaining failures
are proven pre-existing, or a scope boundary blocks progress.

## Output Format

1. **Mode and Target Surface** — broad or incremental; named surface
2. **Coverage Audit** — surface, blind spots, candidate modules, baseline
3. **Decomposition Audit** — testability blockers and seams
4. **Wave 1** — agents, owned surfaces, tests added
5. **Wave 2** — evaluator mode/agents, findings, test repairs
6. **Test Run** — commands, pass/fail, notable failures
7. **Loop Result** — fixes applied and remaining blockers
8. **Clearance Decision** — `CLEARED` | `NOT CLEARED` | `BLOCKED` + short reason
