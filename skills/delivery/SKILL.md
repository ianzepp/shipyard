---
name: delivery
description: Turn one bounded but messy unit of work into a durable, repo-aware implementation specification. Use for planning only; use factory when implementation is requested.
---

# Delivery

Compiles one coherent outcome (from a campaign stage or grounded goal, ideally
`READY` from `goal-check`) into a durable, repo-aware implementation
specification for `slicer` and `factory`. Planning only: writes only its own
spec artifact, never product code, and leaves it in place for factory intake to
record per [factory's Workflow](../factory/SKILL.md#workflow).

Use `campaign` first when multiple tracks need one routing contract; skip
`delivery` for simple already-ready scoped changes.

## Contract

A delivery spec must:

- preserve all scope admitted by its input (may split at logical-change
  boundaries, never narrow a campaign contract; return overly broad/unstable
  targets for amendment or define a mandatory discovery unit first);
- resolve requirements against live code, tests, config, history, ownership
  boundaries, migrations, and deployment shape (docs are claims until verified);
- separate evidence, inference, and unresolved decisions;
- produce units starting at a named edit, not more architectural discovery;
- name dependencies, write scopes, validation, integration gates, and stop
  conditions;
- record later revisions explicitly rather than silently rewriting decisions.

## Planning Pipeline

Run in order, feeding each output to the next:

1. **Interpret:** intended outcome, requirements, constraints, non-goals,
   contradictions, unresolved decisions.
2. **Normalize:** one stable unit description and concrete completion criteria.
3. **Resolve against repo:** verify live code, tests, config, history,
   boundaries, migrations, conventions.
4. **Lower to unit graph:** implementation units, dependencies, integration
   points.
5. **Assign implementation work:** per-unit write scope, named edit, done-when,
   optional narrow sanity check.
6. **Define checkpoints and gates:** separate unit sanity from integration,
   suite, migration, release, and external-effect gates.

## Unit Sizing

One delivery spec covers one factory phase by default; multi-phase goals get one
spec (`phase-<n>.md`) and one slice file per phase.

One implementation unit is one logical change: one behavior family on one
primary surface (with tests when useful), small enough not to own project-wide
gates, large enough to outweigh process overhead, and independently integrable
(or explicitly merge-gated when atomic). Batch homogeneous work into one spec,
not automatically into one worker. Parallelize only disjoint write surfaces;
explicitly serialize shared hot modules, migrations, generated outputs, and
atomic authority shifts.

## Artifact

Default path: `docs/goals/<goal-name>/phase-<n>.md` (standalone without a goal:
`docs/goals/<name>/phase-1.md`; repo convention wins; record path used; ask only
when destination choice is material).

Required sections:

1. `Interpreted Unit`
2. `Normalized Spec`
3. `Repo-Aware Baseline`
4. `Unit Graph`
5. `Implementation Work`
6. `Checkpoints And Gates`
7. `Validation`
8. `Review Lenses` — name which lenses apply (`correctness`, `cleanliness`,
   `housekeeping` between phases only, `consequences` before risky
   design/migration, `red-green` for testability/coverage programs, `poker-face`
   at phase gate) following [factory's Order](../factory/SKILL.md#order).
   (Ordinary red-first proof is already enforced at slice sign-off.)
9. `Open Questions`

Express each unit assignment as a short pointer:

```text
delivery: <spec path>
unit: <id>
write_scope: <paths>
edit: <named seam or behavior>
done_when: <unit outcome>
sanity: <optional narrow check>
```

State the release posture (`release-now`, `release-prep`, `defer-release`, or
`not-applicable`) with supporting evidence or repo convention.

## Ready

Implementation-ready only when an implementer can begin the named edit without
rediscovering architecture, every admitted requirement is covered by a mandatory
unit or gate, dependencies are explicit, and validation proves the outcome.

Next step: [slicer](../slicer/SKILL.md) cuts units into small self-contained
slices against live code just before implementation. End with a short response
pointing to the saved spec and listing only blocking open questions; do not
paste the full spec into chat.
