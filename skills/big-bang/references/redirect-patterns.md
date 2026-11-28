# Redirect Patterns

Example redirects that drive a rough idea into a structured local corpus before
filing GitHub issues, plus a compact local branch-ledger template.

## Useful Redirects

| Redirect | Use when | Example prompt |
| --- | --- | --- |
| **Scope correction** | Wrong medium or scale | *"Timeout. Docs/design/research only for now."* |
| **Coherence check** | After an initial scaffold | *"Do these notes accurately describe what I am trying to do?"* |
| **Cold-start handoff** | Corpus must stand alone | *"Update this so another LLM can warm up without me re-explaining."* |
| **Collection over monolith** | One long doc hides structure | *"Split this into a directory with per-branch notes."* |
| **Example before execution** | Shape is uncertain | *"Show me the example shape first. If it lands, build it."* |
| **Human-gate elimination** | Automation-heavy idea | *"List every human-required step and how to minimize it."* |
| **Pressure test** | Structured concept before commitment | *"Pressure test this: what breaks, what assumptions matter, cheapest validation?"* |
| **First hard constraint** | Needs reality pressure | *"Pause new branches. Research the first real-world bottleneck."* |
| **Goal-forge handoff** | One branch chosen | *"Promote this branch into a grounded GitHub issue via goal-forge."* |
| **Campaign handoff** | Multiple coupled tracks | *"Turn these tracks into a GitHub epic issue with ordered child issues."* |
| **Delivery / Factory handoff** | Ready to plan or build | *"Plan this issue with delivery, then run factory to open the PR."* |

## Local Branch Ledger Template

```markdown
# Big Bang Ledger

## Seed
Raw idea:
Current center:

## Branches
| Branch | Thesis | Status | Next Question |
|---|---|---|---|

## Pressure Tests
| Branch | Load-Bearing Assumption | Failure Mode | Cheapest Validation |
|---|---|---|---|

## Local Artifacts
| Artifact | Purpose | Status |
|---|---|---|

## Handoff Read
Current mode: Big Bang / Goal-forge-ready / Campaign-ready / Delivery-ready / Factory-ready
Promotion trigger:
Stop or escalation condition:

## Next Redirects
1.
2.
3.
```
