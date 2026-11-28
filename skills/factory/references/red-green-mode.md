# Red-Green Mode

Factory-specific rules when a phase's deliverable is serious testability
improvement or unit-coverage expansion. For mode selection (`Broad` vs
`Incremental`), entry conditions, audit steps, Wave 1/Wave 2 authorship and
verification, failure triage, and clearance criteria, load
[red-green](../../red-green/SKILL.md) and
[red-green workflow](../../red-green/references/workflow.md).

## Factory Integration

- **Slices, not ad-hoc edits:** authored tests and testability refactors feed
  [slicer](../../slicer/SKILL.md) and run as slices with disjoint write scopes,
  accepted per the [workflow](../SKILL.md#workflow).
- **Execution timing differs from standalone:** Wave 1 still authors and Wave 2
  still verifies independently (or runs a self-contained cold pass reporting
  `Evaluator mode: self-contained cold pass` without delegation), but the
  standalone "do not run tests during Wave 1 or Wave 2" rule does not apply
  inside factory. Each slice's tests run at
  [slice sign-off](loop.md#running-a-slice-list) (with `red_first: yes` and
  interface stubbing for new modules when proving new behavior or bug fixes).
- **Validation widening:** targeted tests run at each slice's sign-off; step 5
  in the red-green loop widens to adjacent packages and the phase suite at the
  [phase gate](loop.md#verification-scoping).
- **Clearance and ledger:** record `Coverage Baseline`, `Testability Findings`,
  `Failure Ledger`, and the `Clearance Decision` (`CLEARED`, `NOT CLEARED`, or
  `BLOCKED`, mapped to the factory gate in
  [Verdicts and Severity](../SKILL.md#verdicts-and-severity)) in the phase
  ledger. Real product bugs exposed by failing tests become repair slices before
  the phase can pass.
