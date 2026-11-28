# Correctness Mode

Factory-specific rules when a phase is primarily bug-fixing, safety hardening,
or reliability work. For analysis dimensions, language checklists, severity
definitions, and validation defaults, load
[correctness](../../correctness/SKILL.md).

## Factory Integration

- **Update mode runs through slices.** Because the phase is already in
  execution, correctness findings feed [slicer](../../slicer/SKILL.md) (or
  rework mode (a) for findings in an existing cut). Every fix runs as a slice
  through [slice sign-off](loop.md#running-a-slice-list) with `red_first: yes`.
  Never make ad-hoc edits outside a slice.
- **Sign-off stays read-only.** Update mode applies only to correctness-mode
  phases; the per-slice correctness read at sign-off is always read-only.
- **Diagnosis-only requests:** if the user asked for read-only diagnosis first,
  identify root causes read-only before entering implementation.
- **Fix priority:** fix all `CRITICAL` (≈ `P0`) and `HIGH` (≈ `P1`) findings;
  fix `MEDIUM` only when clearly surgical; defer structural redesigns to a
  separate phase or `consequences` check
  ([Verdicts and Severity](../SKILL.md#verdicts-and-severity)).
- **Validation scoping:** run the narrowest scope that proves each fix at slice
  sign-off and widen at the phase gate
  ([Verification Scoping](loop.md#verification-scoping)). Lower hygiene ratchet
  budgets when removing tracked debt.
- **Ledger reporting:** record in the phase ledger what was wrong, what was
  fixed, what was validated, and any remaining risks or deferred structural
  issues (or explicitly state no actionable findings plus residual blind spots).
