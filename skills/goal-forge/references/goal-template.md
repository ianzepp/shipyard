# Goal Issue Template

Use for `gh issue create` / `gh issue edit` (delete sections that genuinely do
not apply; keep every item terse and verifiable).

```markdown
## Summary
<1–2 sentences describing the desired end state.>

## Problem
- <Concrete problem or failure observed, with `path:line` or repro.>

## Architecture Direction
- **Boundary / ownership:** <canonical modules, services, or layers.>
- **Flow:** <how data/control move.>
- **Clean-break / compatibility:** <what is removed vs preserved.>

## First Implementation Path
For the first milestone only (detailed step sequencing belongs to `delivery`).
- `<path>`: <first edit>

## Constraints & Non-Goals
- **Constraints / invariants:** <security, data, compatibility, or repo rules.>
- **Non-goals:** <tempting adjacent work explicitly excluded.>

## Ground Truth & References
- `<path:line, command, PR/issue, or data source>`: <what was verified>

## Done When
- [ ] <Objective, testable outcome 1 — verifiable by command or observable behavior>
- [ ] <Objective, testable outcome 2>

## Validation
- `<narrow command>` → <expected result>
- Manual / review check (if applicable): <exact path>

## Release & Exit Posture
- **Release:** `release-now` | `release-prep` | `defer-release` | `not-applicable`
- **Exit strategy:** <rollback / kill switch / opt-out, or `not needed`>

## Open Questions & Stop Conditions
- **Open:** <material decision still needed, or `none`>
- **Stop if:** <permission boundary, destructive/production write, or invalidated premise>
```
