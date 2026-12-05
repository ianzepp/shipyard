---
name: goal-forge
description: Converge fuzzy intent into a grounded, agent-ready GitHub issue for one focused target.
---

# Goal Forge

Conversational convergence for **one focused problem** before execution. Lock
the problem shape, architecture direction, and first useful milestone against
live repo evidence, then create or update one **GitHub issue** (`gh issue
create` / `gh issue edit`). Does not implement product changes or touch branches.

## Role and Boundaries

| Skill | Scope | Produces |
| --- | --- | --- |
| `goal-forge` | One focused problem (architecture & milestone level) | Grounded GitHub issue (`#<n>`) |
| `goal-check` | Pre-implementation readiness, triage, and stale-issue pickup | Terse verdict comment + appropriate label |
| `campaign` | Many related goals, bugs, or tracks | Epic / tracking issue linking child issues |
| `delivery` | Read-only implementation plan + cold plan review on an issue | Terse plan comment (`Read at <sha>`) |
| `factory` | Execution from issue to reviewed PR | Branch, commits, PR, closeout |

**Use when:** intent is fuzzy for one target; filing, refining, or splitting a
goal issue; turning a rough idea, PRD, bug narrative, or branch into an
agent-ready GitHub issue.

**Do not use for:** multi-track coordination (`campaign`), trivial one-line
fixes, already-scoped execution (`factory`), read-only readiness/triage checks
(`goal-check`), or post-implementation gates (`poker-face`, `correctness`).

## Core Rules

- Never edit product code, migrations, UI, scripts, or repo docs, and never
  create or switch git branches.
- Do not file or overwrite the issue until the Problem Lock is accepted (unless
  the user explicitly asks for a rough draft).
- Treat conversation and docs as intent/claims, never ground truth — verify
  against live code, tests, schemas, logs, git history, and existing open
  issues (`gh issue list`) to avoid duplicates.
- Stay at the architecture and milestone level: name `First Implementation
  Path` for the first milestone only, leaving detailed step-by-step plans and
  splits to `delivery` and `slicer`.
- Ask one question at a time (or a small related batch), only for preferences,
  authorization, or ambiguities not discoverable locally.
- Apply the repo's appropriate label from `gh label list` (e.g. ready, needs
  planning, or triage) per [factory's GitHub Workflow](../factory/SKILL.md#github-workflow);
  if updating an existing issue, preserve prior history or record settled
  decisions as a `**Ruling:**` comment rather than silently erasing context.

## Workflow

1. **Discovery conversation:** reconstruct intent in the user's words (pain,
   proposed direction, explicit non-wants, named files/issues/PRs/logs,
   constraints, likely next consumer). Stay conversational while exploring.
2. **Evidence gathering:** research everything discoverable first — repo layout
   and validation commands, first-principles simplification check, gap against
   current code, read-only root-cause trace (for bugs), stale-doc verification,
   open-issue dedup, and `consequences` for API/schema/migration/security
   changes. Every major claim must cite a file, command, query, or user
   statement.
3. **Problem lock:** present a concise lock for confirmation: `Actual problem`,
   `Desired end state`, `Architecture direction` (boundaries, data/control
   flow, canonical ownership, clean-break choices), `Current evidence`,
   `Real constraints`, `Non-goals`, `First useful milestone`, `Open decisions`,
   and `Exit strategy` (rollback/kill switch/opt-out if relevant).
4. **Pressure test:** use
   [references/pressure-test-checklist.md](references/pressure-test-checklist.md)
   for complex targets. If multiple independent tracks emerge, recommend
   `campaign` instead of stuffing them into one issue.
5. **File or update the issue:** draft using
   [references/goal-template.md](references/goal-template.md) (keep it tight —
   cold implementers read it under time pressure). Never invent a `## Status`
   section; status lives in GitHub labels, assignees, comments, and linked PRs.
   If the new issue depends on an open prerequisite issue (or belongs under an
   epic), create it without trigger labels first, wire GitHub's native
   `dependencies/blocked_by` (and `sub_issues`) edges per
   [factory's GitHub Workflow](../factory/SKILL.md#github-workflow), and only
   then add trigger labels. Output inline in chat only when asked or when `gh`
   is unavailable.
6. **Handoff readiness:** run [goal-check](../goal-check/SKILL.md) when a
   second opinion is helpful. Report the issue URL, ground truth sources,
   applied label, unresolved questions, and next step (`factory`, `delivery`,
   `campaign`, direct implementation, or more discovery).

## Anti-Rationalization

| Rationalization | Rebuttal |
| --- | --- |
| "User explained it; skip research." | Conversation is intent, not truth. Verify against live code and open issues. |
| "The docs say how it works." | Docs are claims until proven against code. |
| "Keep it broad; the agent will figure it out." | Broad issues wander or stall. Lock the first milestone or route to `campaign`. |
| "Add rollback later." | Decide exit strategy now or mark it out of scope. |
| "Validation can wait." | Issues without verifiable `Done when` items invite sham completions. |
| "Factory can discover the real problem." | Factory builds; it should not invent missing intent. |
