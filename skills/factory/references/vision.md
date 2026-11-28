# Vision

Entry readiness check inside `factory` before [production](production.md).
Imports and validates the goal boundary without replacing
[goal-forge](../../goal-forge/SKILL.md); if intent is still fuzzy, route back to
`goal-forge` instead of inventing requirements.

## Question

> Is this goal, roadmap, or vision packet grounded enough for factory execution?

Inputs: `GOAL.md`, PRDs, design/roadmap docs, milestones, issues, transcripts,
explicit user instructions, repo evidence (code, tests, schemas, logs), and
prior specs or ledgers.

## Readiness Check

Extract and record in the ledger:

- `Goal Boundary` — outcome factory may pursue
- `Non-goals` — tempting adjacent work to exclude
- `Ground Truth` — files, docs, commands, data, or user statements verified
- `Invariants` — architecture, security, data, compatibility, or ops rules
- `Acceptance Signals` — how completion is judged
- `Stop Conditions` — what forces factory to pause
- `Initial Production Inputs` — roadmap units, milestones, campaign stages, or
  first targets

Classify gaps:

- `Inferable` — resolvable from repo evidence or source docs
- `Blocking` — material product, authority, permission, or acceptance ambiguity
- `Deferred` — real future work not needed to start

## Gate

Proceed to [production](production.md) only when:

- the goal boundary prevents hidden scope invention;
- at least one production input or first useful milestone exists;
- acceptance signals and stop conditions are concrete enough for review;
- every `Blocking` gap is resolved, or the user explicitly accepts proceeding
  with each named gap recorded in the ledger.

Otherwise pause and recommend `goal-forge` with the exact missing problem-lock
fields. Never use factory to discover the user's goal while implementing it.
