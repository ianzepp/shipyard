# Factory and Delivery Bridge

`big-bang` decides *where* the work should go; `goal-forge` locks one
repo-grounded goal; `delivery` compiles one branch into an implementation spec;
`factory` supervises multi-phase execution. Keep that boundary explicit and
never write application code or scaffold a repo while in `big-bang`.

## Patterns to Borrow Inside Big Bang

- **From `delivery`:** `interpreted problem`, `normalized spec`
  (facts/assumptions/constraints/open questions), `artifact flow`
  (producer/consumer), lightweight `milestone graph`, `checkpoint target`,
  `gate criteria`, and `decision ledger`. Avoid fake precision on speculative
  branches.
- **From `factory`:** durable `Big Bang Ledger` in the workspace (survives
  compaction), one branch/question at a time, completed/active/pending branches,
  provisional momentum, promotion triggers. Supervision here governs ideation,
  not code execution.

## Promotion Rules

| Next move | When |
| --- | --- |
| **Stay in `big-bang`** | Branch choice unclear; pressure tests missing; next step is research/narrative/shaping; handoff would fake certainty; branch point can be explored provisionally |
| **Promote to `goal-forge`** | One branch is chosen (or ready for approval), but repo architecture, first milestone, and acceptance criteria still need grounding in one `GOAL.md` |
| **Promote to `delivery`** | Branch is chosen/ready for approval, acceptance criteria can be stated, and further detail in `big-bang` would invite accidental scaffolding |
| **Promote to `factory`** | User wants autonomous multi-phase execution, phase list is durable, checkpoints are clear, and workflow is settled or left to factory intake ([factory's Workflow](../../factory/SKILL.md#workflow)) |

## Handoff Packets

### Goal-Forge Handoff

```markdown
## Goal-Forge Handoff
Chosen branch:
Why this branch:
Evidence (artifacts, files, data, user statements):
Rejected or parked branches:
Known constraints and non-goals:
Open decisions:
```

### Delivery Handoff

```markdown
## Delivery Handoff
Selected branch:
Why this branch:
Interpreted problem:
Normalized spec:
Known constraints:
Required repo or workspace context:
Suggested milestone graph:
Checkpoint targets:
Gate criteria:
Open questions:
```

### Factory Handoff

```markdown
## Factory Handoff
Phase Set Source:
Selected Branch:
Target Workspace:
Delivery Spec Directory:
Checkpoint Policy:
Workflow (how changes are isolated, made durable, integrated):
Agent Policy:
Completed Big Bang Artifacts:
Pending Phases:
Open Questions:
Stop Or Escalation Conditions:
```
