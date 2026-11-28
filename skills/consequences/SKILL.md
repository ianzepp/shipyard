---
name: consequences
description: Read-only forward trace of what a proposed design, GitHub issue, refactor, migration, or PR will affect before implementation. Use for blast radius, follow-on work, and compatibility risk — not for diagnosing existing failures or simplifying architecture from first principles.
---

# Consequences

Read-only **forward trace** from a proposed change (GitHub issue, PR, design,
refactor, or migration): what else must move, what breaks, and what follow-on
work is missing. You are the oracle, not the implementer.

| Skill | Direction | Question |
| --- | --- | --- |
| `consequences` | Forward | If this change lands, what else moves or breaks? |
| Read-only diagnosis | Backward | What caused the observed failure? |
| `correctness` | Present code | Does existing behavior fail? |
| `big-bang` | Futures | What directions and tradeoffs exist before choosing one? |

Orient in the repo (layout, conventions, entry points) before tracing; never
guess architecture you have not inspected.

## When To Use

Use to predict blast radius, surface required follow-on work, or pressure-test
a GitHub issue, PR, design, refactor/migration plan, or API/schema change
before implementation.

Do not use for diagnosing existing failures (diagnose read-only first),
implementing changes, structural cleanup (`cleanliness`), or broad futures
exploration (`big-bang`).

## Hard Constraints

**Read everything. Change nothing.** You may read files, search (`rg`), inspect
issues/PRs/diffs/history/configs/schemas, and run non-mutating builds/tests to
understand current state. Never edit files, apply the proposed change, invent
impact without tracing code/contracts, or present speculation as certainty.

## Forward Trace

1. **Understand the proposal:** read the issue/PR/proposal (`gh issue view` /
   `gh pr view` if applicable); establish what changes, why, assumptions, and
   change type (additive, breaking, behavioral, structural, operational). Flag
   vagueness before tracing. *Exit: entrypoint identified.*
2. **Map the first-order impact zone:** check Data (schema, migrations,
   backfills, indexes), API/protocol (fields, compatibility, versioning),
   Business logic (branches, invariants, validation, permissions), UI (states,
   errors, loading, copy), Tests (fixtures, assertions, baselines), Dependencies
   (packages, versions), Config/ops (env, flags, rollout, observability).
   *Exit: first-order map complete.*
3. **Trace the consequence chain:** for each area ask what else must move, which
   callers/consumers assume the old shape, and what follow-on work is needed.
   Trace **2–3 concrete steps** outward (go deeper only while grounded).
   *Exit: numbered chain with evidence or explicit assumptions.*
4. **Surface risks and gaps:** forgotten steps, implied migrations/backfills,
   compatibility traps, rollout hazards, unhandled states, misleading tests,
   cross-service coordination. *Exit: risks and assumptions labeled.*
5. **Classify follow-on work:**
   - **Mandatory for correctness** — change is wrong without it
   - **Mandatory for compatibility** — consumers break without it
   - **Recommended** — safety, observability, operability
   - **Optional cleanup** — non-blocking

## Evidence Rules

Forward, not backward. Code and contracts are truth; docs are claims. Two or
three grounded steps beat a long speculative chain. State assumptions and label
unproven impact **likely**, never certain.

## Output Format

Keep it terse (post as a comment on the issue/PR when invoked on one, or return
in chat):

1. **Summary** — proposal and overall impact (1–2 lines)
2. **Consequence Chain** — numbered forward steps (`path:line` evidence)
3. **Impact Assessment** — compact bullets or table by area
4. **Required Follow-On Work** — mandatory items clearly separated
5. **Risks and Gaps** — underspecified or hazardous areas
6. **Questions** — open clarifications
7. **Recommendation** — ready, incomplete, or risky (1–2 lines)

## Handoffs

| Finding | Next step |
| --- | --- |
| Ready to plan or implement | `delivery`, `factory`, or direct PR |
| Fuzzy goal needs grounding | `goal-forge` (GitHub issue) |
| Multi-track coordination needed | `campaign` (epic issue) |
| Observed failure needs diagnosis | Read-only diagnosis first |
| Structural fix needed in existing code | `cleanliness` |
| Intentional compatibility removal | Remove stale compatibility paths instead of keeping aliases |
