---
name: goal-forge
description: Converge fuzzy intent into a grounded, agent-ready goal document for one focused target.
---

# Goal Forge

Conversational convergence for **one focused problem** before execution. Lock
the problem shape, desired architecture, and first useful milestone, verify
claims against live evidence, and write a single **goal artifact** (`GOAL.md`).
Does not implement product changes.

## Role and Boundaries

| Skill | Scope | Produces |
| --- | --- | --- |
| `goal-forge` | One focused problem (architecture & milestone level) | `docs/goals/<goal-name>/GOAL.md` |
| `goal-check` | Pre-implementation readiness verdict on an existing goal | Verdict in goal's `## Status` |
| `campaign` | Many related goals, bugs, features, or tracks | Multi-track `CAMPAIGN.md` |
| `delivery` | One stable phase/outcome | Repo-aware `phase-<n>.md` spec |
| `factory` | Multi-phase execution | Verified, accepted changes |

**Use when:** intent is fuzzy for one target; creating, refining, or splitting a
`GOAL.md`; turning a rough idea, PRD, issue, branch, or bug narrative into an
agent-ready goal.

**Do not use for:** multi-track coordination (`campaign`), tiny one-command
tasks, already-scoped direct implementation, delivery planning (`delivery`),
autonomous execution (`factory`), read-only readiness checks (`goal-check`), or
post-implementation gates (`poker-face`, `correctness`).

## Core Rules

- Edit only the goal artifact; never implement code, migrations, UI, scripts, or
  other docs.
- Leave the written goal in place and do not create or switch branches; factory
  intake records artifacts and manages branches per
  [factory's Workflow](../factory/SKILL.md#workflow).
- Never create a harness-native goal/task object unless the user explicitly
  requests one (asking for `GOAL.md`, a handoff, or a PRD section means a file
  artifact).
- Do not draft the final goal until the Problem Lock is accepted, unless the
  user explicitly asks for a rough draft.
- Treat conversation and docs as intent/claims, never ground truth — verify
  against code, data, logs, tests, PRs, schemas, or explicit user statements.
- Stay at the architecture and milestone level: write `First Implementation
  Path` for the first milestone only (where the first edit happens), leaving
  file-by-file sequencing and slice cuts to `delivery` and `slicer`.
- Ask one question at a time (unless a small related batch is clearly better),
  and only for preferences, authorization, or ambiguities not discoverable
  locally.

## Destination

Default path: `docs/goals/<goal-name>/GOAL.md` (short kebab-case `<goal-name>`,
e.g. `csv-export`; repo convention wins; record the path used). Inspect a
user-supplied path before overwriting; update a referenced existing goal in
place unless asked for a separate draft; choose the most local root when several
exist; output inline in chat only if asked or writes are blocked.

## Workflow

### 1. Discovery Conversation

Reconstruct intent in the user's words: pain/opportunity/failure, proposed
solution, explicit non-wants, named repos/files/docs/PRs/logs, constraints and
taste, and likely consumer (`factory`, `delivery`, `campaign`, direct agent,
human). Stay conversational while exploring.

**Exit:** desired outcome restated without inventing scope.

### 2. Evidence Gathering

Research everything discoverable before asking the user (record any substitution
if a source is unavailable):

- **Orientation:** repo layout, conventions, and validation commands.
- **Simplification:** first-principles check whether a simpler solution exists.
- **Gap analysis:** desired milestone vs current implementation.
- **Bug/regression starting point:** reproduce and trace read-only when fixing a
  failure.
- **Stale docs/PRDs:** verify claims against live code and authorized real data.
- **Blast radius:** run `consequences` for API, schema, migration, or security
  changes.

**Exit:** every major claim points to a file, command, query, or explicit user
statement.

### 3. Problem Lock

Present a concise lock for user confirmation or correction: `Actual problem`,
`Desired end state`, `Architecture direction` (boundary shape, data/control
flow, canonical ownership, clean-break choices — not a delivery spec), `Current
evidence`, `Real constraints`, `Non-goals`, `First useful milestone`, `Open
decisions`, and `Exit strategy` (kill switch, rollback, removal, opt-out,
monitoring).

**Exit:** user confirms or corrects the lock (unless a rough draft was
requested).

### 4. Pressure Test

Use [references/pressure-test-checklist.md](references/pressure-test-checklist.md)
for complex goals. Check: missing acceptance criteria, undefined terms, unstated
workflows, hidden data dependencies, migration assumptions, unresolved
architecture choices, security boundaries, validation gaps, rollout/rollback,
release posture, first milestone size, and whether an agent could declare
victory while the user cannot test the result. If multiple independent tracks
emerge, note `campaign` as the better next step.

**Exit:** ambiguities resolved, listed as open questions, or turned into user
questions.

### 5. Draft the Goal

Write using [references/goal-template.md](references/goal-template.md). Required
sections: `Summary`, `Problem`, `Goals`, `Non-goals`, `Ground Truth Researched`,
`Reference Packet`, `Constraints And Invariants`, `Architecture Direction`,
`Supporting Skills`, `Implementation Shape` (rough milestones, not a delivery
plan), `First Implementation Path` (first milestone only), `Release Posture`
(when user- or package-facing), `Exit Strategy` (when relevant), `Acceptance
Criteria`, `Validation`, `Open Questions`, `Stop Conditions`, and `Status`
(starts as `not started`; updated by `goal-check`, `factory`, and `campaign`).

**Exit:** a cold implementer understands problem, architecture, boundaries,
first milestone, evidence, and stop conditions without chat context.

### 6. Handoff Readiness

Verify the draft against user intent, problem lock, and evidence. Run
[goal-check](../goal-check/SKILL.md) when available (especially for a second
opinion): if `NOT READY`, fill its listed gaps and re-run `goal-check`. Never
report completion with material readiness gaps.

Report one label:

- **Ready for factory** — grounded boundary; factory
  [vision](../factory/references/vision.md) can admit it
- **Ready for delivery** — one stable unit ready for a delivery spec
- **Ready for campaign** — clear goal needing multi-track routing first
- **Ready for direct implementation** — small enough to build directly
- **Needs more discovery** — material problem, permission, evidence, or scope
  question remains

## Output Patterns

- **In progress:** `Problem Lock Draft`, `Evidence Used`, `Missing Context`,
  `Next Question`.
- **Completed:** artifact path, ground truth sources, exit strategy decision,
  unresolved user questions, handoff readiness label, `goal-check` verdict if
  run.
- **Blocked:** exact blocker, what was inspected, one next question/permission,
  what follows the answer.

## Anti-Rationalization

| Rationalization | Rebuttal |
| --- | --- |
| "User explained it; skip research." | Conversation is intent, not ground truth. Verify against code and data. |
| "The docs say how it works." | Docs are claims until proven against code and current data. |
| "Keep it broad; the agent will figure it out." | Broad goals wander. Define the first useful milestone or route to `campaign`. |
| "Add rollback later." | Decide exit strategy now or record it as out of scope. |
| "Validation can wait; this is just planning." | Goals without validation invite unverified victory declarations. |
| "Factory can clean this up later." | Factory executes phases; it should not rediscover the problem. |
| "Create the harness-native goal now." | Only when explicitly requested and grounded. |
