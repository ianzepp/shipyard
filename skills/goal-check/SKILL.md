---
name: goal-check
description: Verify whether a goal document is defined enough to begin using as an implementation target.
---

# Goal Check

Pre-implementation readiness gate for an **existing goal artifact** (`GOAL.md`,
PRD goal section, or handoff packet). Judges whether a competent implementer who
was not in the conversation can start without inventing hidden scope, choosing
the architecture, or guessing the first files to change.

Not a post-implementation completion gate (that is
[poker-face](../poker-face/SKILL.md)). Goal-check holds a stricter handoff bar
than `goal-forge`. It **never edits the goal's content** — it only records its
verdict in `## Status` (or the ledger) and lists exact gaps for `goal-forge` or
the user to fill.

## Primary Use Cases

- **Stale pickup:** re-reading an older `GOAL.md` after time away — check
  material claims against today's code, tests, and docs.
- **Second opinion:** cold-reading a goal drafted by another agent/model — read
  the goal artifact before the drafter's summary (summaries are evidence, not
  authority). Prefer a separate agent/model when delegation allows; otherwise
  run an explicit cold pass and report `Evaluator mode: self-contained cold
  pass`.

Do not use for: writing goals (`goal-forge`), delivery specs (`delivery`),
execution (`factory`), post-implementation audits (`poker-face`, `correctness`),
campaign routing (`campaign`, unless pointed at one goal-shaped section), or
exhaustive repo audits.

## Hard Constraints

- Time-box context gathering; supporting docs are evidence, not a license to
  redesign the goal.
- Do not require line-by-line edits, final code shapes, or mechanical task
  lists.
- Do require all material architecture decisions (canonical ownership,
  data/control flow, API/schema shape where relevant, integration boundaries,
  migration and compatibility posture) plus the first milestone's starting path
  (`First Implementation Path`) through concrete files/modules/services when
  discoverable.
- Deferral to `delivery` or `factory` is acceptable only when explicit,
  non-material to the starting architecture, and not forcing a choice between
  incompatible approaches.
- Never approve a goal you do not understand; escalate instead of bluffing.

## Method

### 1. Reconstruct and Check

Identify the intended outcome, next consumer (`factory`, `delivery`, `campaign`,
direct implementation, or human review), authoritative vs supporting docs, and
evaluate these dimensions (preferring concrete blockers over style notes):

| Category | Check |
| --- | --- |
| Desired end state | Concrete outcome named, not just activity |
| Grounding | Claims cite files, docs, data, commands, or user statements |
| Architecture decisions | Ownership, boundaries, flow, API/schema, compatibility, and migration decided where material |
| Boundaries | Scope, non-goals, constraints, permissions, and stop conditions explicit |
| Acceptance criteria | Objective enough to judge without chat context |
| Validation | Practical commands, manual flows, or review steps named for risky/user-visible outcomes |
| Implementation handoff | First milestone's starting path, touchpoints, sequencing, and intentional deferrals are clear |
| Open questions | Listed; blocking only when they materially alter implementation |
| Staleness *(stale pickup)* | Material claims still match current repo state |

### 2. Issue Verdict

- **`READY`:** all categories above pass; an implementer can start without
  guessing end state, architecture, permissions, data shape, order, excluded
  scope, or first touchpoints; no material stale claims.
- **`NOT READY`:** any material gap in end state, architecture, implementation
  path, boundaries/constraints, acceptance criteria, validation, unflagged
  blocking open questions, or stale repo contradictions. Name each exact gap
  without fixing it.
- **`NEEDS FURTHER REVIEW`:** goal remains unclear after reasonable effort,
  packet is too large/contradictory for a bounded check, or readiness hinges on
  domain/security/architecture/data/product judgment you cannot verify quickly.

### 3. Record the Verdict

Write verdict, evaluator mode, date, and blocking gaps into the goal's
`## Status` section (or the run's ledger when one exists, see
[factory's Ledger File](../factory/references/loop.md#ledger-file)). Touch no
other section; leave the edit in place for factory intake to record per
[factory's Workflow](../factory/SKILL.md#workflow).

## Handoffs

| Verdict | Next step |
| --- | --- |
| `READY` → `factory` | Factory ([vision](../factory/references/vision.md) validates entry) |
| `READY` → `delivery` | Compile one phase into a delivery spec |
| `READY` → direct | Begin scoped implementation |
| `READY` → `campaign` | Multi-track routing map if review exposed multiple tracks |
| `NOT READY` | `goal-forge` (or user) fills exact gaps, then re-run `goal-check` |
| `NEEDS FURTHER REVIEW` | Escalate to human/specialist decision |

## Output Format

Be concrete — name exact gaps rather than vague "some concerns":

1. **Goal Check Summary** — artifact, evaluator mode (`independent` |
   `self-contained cold pass`), next consumer, verdict
2. **Reasoning** — one short paragraph
3. **Key Points** — flat bullets covering readiness, architecture, and
   starting-path clarity
4. **Blocking Gaps** — *(only when `NOT READY`)*
5. **Escalation Reason** — *(only when `NEEDS FURTHER REVIEW`)*
6. **Recorded in** — file path (`Status` section or ledger)
7. **Recommended Next Step** — `factory`, `delivery`, `campaign`, `goal-forge`
   (fill gaps then re-check), or direct implementation
