# Goal Template

Use for `docs/goals/<goal-name>/GOAL.md`, handoff goals, PRD goal sections, or
harness-native goal prep notes. Delete empty sections only when they genuinely
do not apply.

```markdown
# Goal: <short name>

## Summary
<One short paragraph describing the desired end state.>

## Problem
- <Concrete problem 1.>
- <Concrete problem 2, if any.>

## Goals
- <Required outcome, behavior, artifact, or user-facing capability.>

## Non-goals
- <Explicitly excluded or tempting adjacent work.>

## Ground Truth Researched
- `<path, command, query, or source>`: <what was learned>

## Reference Packet
Before editing, inspect:
- `<path, command, or read-only data source>`: <why it matters / what it verifies>

## Constraints And Invariants
- <Security, data, product, UX, architecture, compatibility, permission, or repo rule.>

## Architecture Direction
- Boundary shape: <modules, services, or layers and their boundaries.>
- Data and control flow: <how data and control move.>
- Ownership: <canonical owner per responsibility.>
- Clean-break choices: <what is removed/replaced instead of kept for compatibility.>

## Supporting Skills
- `<skill>`: <when the implementing or validating agent should use it>

## Implementation Shape
- Milestone 1: <smallest useful milestone>
- Milestone 2: <follow-up milestone, if known>
- Later: <deferred work, if useful>

## First Implementation Path
For the first milestone only (full sequencing belongs to delivery and slicer).
- `<module, file, or service>`: <first edit>
- `<module, file, or service>`: <immediate follow-on, if needed>

## Release Posture
Decision: <release-now | release-prep | defer-release | not-applicable>
- <Version bump, changelog, release notes, tag, deploy, migration, or operator notice.>
- <Publication/deployment authorization gate, if any.>

## Exit Strategy
Decision: <included | not included | ask user before implementation>
- <Kill switch, rollback, removal plan, opt-out, or monitoring threshold.>

## Acceptance Criteria
- <Objective done check.>

## Validation
- `<command>` → <expected result>
- Manual flow: <local/user-facing test path>
- Review check: <what to inspect before calling it done>

## Open Questions
- <Question that can materially change implementation.>

## Stop Conditions
- Stop if <assumption/evidence gap, permission boundary, destructive/production write, or unapproved exit-strategy decision>.

## Status
not started

<!-- Updated by goal-check (verdict, evaluator mode, date, gaps) and by factory/campaign (milestone, accepted refs, validation evidence). -->
```
