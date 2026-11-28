# Factory and Delivery Bridge

`big-bang` decides *where* to go (in local scratch docs); `goal-forge` files one
grounded GitHub goal issue; `campaign` files an epic tracking issue; `delivery`
posts a terse repo-aware implementation plan on an issue; `factory` turns an
issue into a reviewed PR. Never write code or file speculative GitHub issues
while still exploring in `big-bang`.

## Promotion Rules

| Next move | When |
| --- | --- |
| **Stay in `big-bang`** | Branch choice unclear; pressure tests missing; next step is research/shaping; branch point can be explored provisionally |
| **Promote to `goal-forge`** | One branch is chosen (or ready for approval) and needs a grounded GitHub goal issue (`#<n>`) |
| **Promote to `campaign`** | Exploration exposed multiple coupled tracks that need an epic issue linking ordered child issues |
| **Promote to `delivery`** | A GitHub goal issue already exists (or is filed at handoff) and needs a repo-aware implementation plan comment |
| **Promote to `factory`** | An execution-ready GitHub issue (or epic) exists and the user wants implementation PRs |

## Handoff Packets

### Goal-Forge / Campaign Handoff

```markdown
## Issue Handoff
Chosen branch:
Why this branch:
Evidence (local docs, files, data, user statements):
Rejected or parked branches:
Known constraints and non-goals:
Single goal issue or multi-track campaign:
Open decisions:
```

### Delivery / Factory Handoff

```markdown
## Delivery / Factory Handoff
Target Repo:
Issue / Epic URL (or draft title + Done when to file):
Selected Branch Rationale:
Known Constraints & Non-Goals:
Validation & Gate Expectations:
Open Questions / Stop Conditions:
```
