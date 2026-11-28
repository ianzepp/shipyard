# Red-Green Mode

Factory-specific delta when an issue's deliverable is serious testability
improvement or unit-coverage expansion. For mode selection (`Broad` vs
`Incremental`), entry conditions, audit steps, Wave 1/Wave 2 authorship and
verification, failure triage, and clearance criteria, load
[red-green](../../red-green/SKILL.md) and
[red-green workflow](../../red-green/references/workflow.md).

## Factory Integration

- **Commits on the PR branch:** authored test batches and testability refactors
  feed [slicer](../../slicer/SKILL.md) and land as disjoint slices through
  [slice sign-off](loop.md#running-slices).
- **Execution timing differs from standalone:** Wave 1 still authors and Wave 2
  still verifies independently (or runs a self-contained cold pass reporting
  `Evaluator mode: self-contained cold pass`), but the standalone "do not run
  tests during Wave 1 or Wave 2" rule does not apply inside factory — each
  slice's tests run at sign-off (with `red_first: yes` and interface stubbing
  for new modules when proving new behavior or bug fixes).
- **Validation widening:** targeted tests run at slice sign-off; step 5 widens
  to touched packages and CI at the PR gate
  ([Verification Scoping](loop.md#verification-scoping)).
- **PR reporting:** include concise `Coverage Baseline`, `Testability
  Findings`, `Failure Ledger`, and `Clearance Decision` (`CLEARED` | `NOT
  CLEARED` | `BLOCKED`) in the PR description or gate comment. Product bugs
  exposed by failing tests become repair commits before the PR passes its gate
  (or separate filed issues if out of scope).
