# Redirect Patterns

Example redirects that drive a rough idea into a structured corpus, plus the
compact ledger template for multi-turn runs.

## Useful Redirects

| Redirect | Use when | Example prompt |
| --- | --- | --- |
| **Scope correction** | Wrong medium or scale | *"Timeout. This is docs/design/research only for now."* |
| **Coherence check** | After an initial scaffold | *"Do these docs accurately describe what I am trying to do?"* |
| **Cold-start handoff** | Corpus must stand alone for another model | *"Update this so another LLM can warm up without me re-explaining."* |
| **Artifact inventory** | Operating loop lacks a document set | *"What core docs, records, or skills does this lifecycle require?"* |
| **Collection over monolith** | One long doc hides structure | *"Make this a directory with phases and per-phase docs/skills. Show an example."* |
| **Example before execution** | Shape is still uncertain | *"Show me the example shape first. If it lands, build it."* |
| **Naming and numbering** | Tree is right, ontology isn't | *"The tree is right, but names/order should encode the model better."* |
| **Human-gate elimination** | Automation-heavy idea | *"List every human-required step and how to eliminate or minimize it."* |
| **Pressure test** | Structured concept before commitment | *"Pressure test this: what breaks, what assumptions matter, cheapest validation?"* |
| **Pipeline capture** | Good process just ran manually | *"Distill the process we just ran into a reusable repo pipeline."* |
| **Stage addition** | Pipeline is missing a reusable step | *"Add `<stage-name>` next, producing `<artifact>`."* |
| **Extract to workspace** | Idea deserves its own corpus | *"Extracting this idea into a new project; read source and surrounding context first."* |
| **First hard constraint** | Scaffold needs reality pressure | *"Pause new phases. Research the first real-world bottleneck."* |
| **Goal-forge handoff** | One branch chosen, needs grounded goal | *"Lock this branch into one grounded `GOAL.md`."* |
| **Delivery handoff** | Branch ready for concrete plan | *"Turn this branch into a delivery spec with units, checkpoints, and gates."* |
| **Factory handoff** | Phase set ready for execution | *"Prepare the factory handoff and run it phase by phase with a settled workflow."* |

## Branch Ledger Template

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

## Artifacts
| Artifact | Purpose | Status |
|---|---|---|

## Handoff Read
Current mode: Big Bang / Goal-forge-ready / Delivery-ready / Factory-ready
Promotion trigger:
Stop or escalation condition:

## Next Redirects
1.
2.
3.
```
