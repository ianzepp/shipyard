# Production

Phase-candidate selection inside `factory` after [vision](vision.md) clears.
Turns a roadmap, milestone list, campaign stage list, or epic set into
phase-sized outcomes (one delivery spec and one factory phase each). Does not
compile implementation specs ([delivery](../../delivery/SKILL.md)) or execute
them ([loop](loop.md)).

## Question

> What is the next phase candidate factory should compile and execute?

Inputs: vision readiness record, roadmap/milestone/campaign/issue sources, repo
ownership and worktree state, existing delivery specs and accepted work, and
deferred findings from prior phases.

## Production Ledger Section

Kept inside the run's single ledger file ([loop](loop.md#ledger-file)):
`Vision Source`, `Roadmap Units`, `Phase Candidates`, `Generated Delivery Specs`
(one per phase), `Current Candidate`, `Completed / Pending / Blocked Candidates`,
`Dependency Notes`, `Repo Boundaries`, `Deferred Findings / Future Work`, and
`User Decisions Needed`.

## Candidate Selection

Pick one candidate at a time by priority: (1) explicit user instruction, (2)
first unblocked roadmap unit, (3) next dependency-unblocked milestone/stage/epic,
(4) largest coherent batch passing one meaningful checkpoint without crossing a
split boundary.

A valid candidate names: one coherent outcome, one primary repo (or justified
cross-repo boundary), inputs and expected outputs, acceptance signals,
dependencies, validation path, and why it is neither too large for one delivery
spec nor too small to justify a factory loop.

## Split or Batch

Batch by default once an implementation pattern (route, model, API, test,
migration, or doc) is proven. Splitting requires a named boundary, not multiple
checklist items.

- **Split when** the candidate crosses unrelated repos/services, mixes
  contracts/migrations/UI/ops without a convergence checkpoint, has unrelated
  acceptance targets, cannot validate as one outcome, needs broad speculative
  refactoring first, or carries unresolved architecture/product decisions.
- **Do not split when** the candidate repeats a proven pattern across files,
  variants, commands, fixtures, or tests; is mechanical propagation with local
  variations; shares one targeted validation set; or would turn the phase mostly
  into ceremony.

## Handoff to Delivery

When a candidate lacks a spec, invoke [delivery](../../delivery/SKILL.md)
directly instead of asking the user to write a plan. Ask the user only when
product intent is materially ambiguous, an authority/security/deploy/data
decision is required, acceptance criteria would be invented, or repo evidence
contradicts the roadmap.

Pass `delivery` one phase: `Phase Name`, `Phase Goal`, `Vision Boundary`,
`Source Evidence`, `Target Repo(s)`, `Expected Outputs`, `Known Dependencies`,
`Out Of Scope`, `Checkpoint Target`, and `Open Questions`. Record the generated
spec in the ledger before starting the loop.
