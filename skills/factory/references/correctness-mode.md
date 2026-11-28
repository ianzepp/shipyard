# Correctness Mode

Factory-specific delta when an issue is primarily bug-fixing, safety hardening,
or reliability work. For analysis dimensions, language checklists, severity
definitions, and validation defaults, load
[correctness](../../correctness/SKILL.md).

## Factory Integration

- **Fixes land as sliced commits on the PR branch:** correctness findings feed
  [slicer](../../slicer/SKILL.md) (or rework commits on an open PR). Every bug
  fix runs through [slice sign-off](loop.md#running-slices) with `red_first:
  yes`.
- **Sign-off and PR gate reviews stay read-only:** update mode applies only to
  correctness-mode issues; per-slice sign-off and PR review reads never edit
  files.
- **Diagnosis-only requests:** identify root causes read-only and post a terse
  comment on the issue before making any code edits.
- **Fix priority:** fix all `CRITICAL` (≈ `P0`) and `HIGH` (≈ `P1`) defects;
  fix `MEDIUM` only when clearly surgical; file larger structural redesigns as
  separate GitHub issues (or run `consequences` first).
- **Validation & PR summary:** run narrow checks at slice sign-off, widen at
  the PR gate ([Verification Scoping](loop.md#verification-scoping)), lower any
  reduced hygiene ratchet budgets, and summarize root cause, fix, validation,
  and residual risks concisely in the PR description.
