---
name: poker-face
description: Audit completed work against promised requirements and missed items.
---

# Poker Face

Post-implementation completion gate for **requirement truth** (not behavioral
correctness, style, or architecture critique — see
[correctness](../correctness/SKILL.md) and
[cleanliness](../cleanliness/SKILL.md)). Compares actual repository state
against the original plan rather than trusting the implementer's summary.

| Skill | Question |
| --- | --- |
| `delivery` | Is there an implementation-ready spec? |
| `correctness` | Does the code behave correctly? |
| `poker-face` | Does the work satisfy every promised requirement? |
| `cleanliness` | Is complexity shaped into maintainable structure? |
| `factory` | Did the phase pass its checkpoint gate? |

## When To Use

Use when an implementation pass reaches a stopping point and a written target
exists (goal, issue, delivery spec, acceptance criteria, checkpoint target, or
audit findings' done-when in a repair phase).

Do not use when scope is still changing, no concrete requirement exists, work
has not reached a stopping point, or the request is for behavioral bug hunting,
root-cause diagnosis, or architecture review.

## Factory Phase Use

Mandatory at the phase gate inside [factory](../factory/SKILL.md#order)
whenever a goal, spec, or acceptance criteria exist (equally usable standalone).
Skip **only** when none exist, recording the reason in the ledger's Checkpoint.
Unavailable delegation is never a skip reason: run a self-contained cold pass
and report `Evaluator mode: self-contained cold pass`.

- Runs over the phase change set (phase base to current accepted state) after
  verification and before review.
- In a repair phase (`repair-<n>.slices.md`), judges repairs against the audit
  findings' `done_when`.
- Verdict mapping (`CLEARED` / `NOT CLEARED`) and `HIGH` / `MEDIUM` / `LOW`
  blocking and deferral rules are canonical in
  [factory's Verdicts and Severity](../factory/SKILL.md#verdicts-and-severity).
- Blocking misses route to [slicer](../slicer/SKILL.md) rework mode (a) inside
  factory (standalone: return to implementation). After repair slices are
  accepted, rerun verification (full phase change set), `poker-face` (re-judge
  missing/affected items against the original target and confirm no regression
  on prior items; accepted polish is not re-judged), and review per
  [factory's Phase Gate](../factory/references/loop.md#phase-gate).

## Hard Rules

- Require the original plan, issue, spec, acceptance criteria, or checkpoint
  target before starting; it is the sole source of truth (implementer
  summaries, commit messages, and changed-file lists are claims, not authority).
- Reconstruct a complete checklist of promised behaviors, files, commands,
  workflows, migrations, tests, docs, and explicit non-goals *before* reading
  summaries or judging implementation.
- Inspect live repo state directly for every item (code, tests, configs,
  schemas, routes, CLI output, generated artifacts); changed files are clues,
  not proof.
- Mark every item: `SATISFIED`, `PARTIAL`, `MISSING`, `UNVERIFIED`, or
  `NOT APPLICABLE`.
- Classify every `PARTIAL`, `MISSING`, and `UNVERIFIED` item:
  - **HIGH:** core promised outcome absent, broken, misplaced, or unverified
    where verification was required.
  - **MEDIUM:** supporting behavior, edge case, test, doc, integration, or
    cleanup absent enough that a fresh reviewer would call the work incomplete.
  - **LOW:** minor wording, polish, or non-blocking gap.
- List every miss individually (never collapse into "largest miss").
- **Miss classification is authoritative:** completion percentage is secondary
  and never clears a gate with blocking `HIGH` or unapproved `MEDIUM` misses
  (nor any `MEDIUM` miss breaking an acceptance criterion).

## Audit Packet

Assemble before evaluation so a cold reader can rerun it (mark unavailable
fields unknown, never invent evidence): `Original Target`, `Delivery Spec` (or
audit report in a repair phase), `Acceptance Criteria`, `Out Of Scope`,
`Requirement Checklist`, `Repo State` (phase change set, changed files,
`git status`), `Validation` (commands, results, skips), `Known Residual Risks`,
`Follow-Ups Already Accepted`.

## Procedure

Run the 6-step procedure in [references/procedure.md](references/procedure.md):
1. Reconstruct target cold → 2. Build checklist → 3. Inspect evidence → 4. Run
independent (or cold-pass) audit → 5. Score misses → 6. Rework and rerun if
required.

## Output Format

1. **Poker Face** — evaluator mode; high/medium/low/unverified counts;
   secondary completion estimate
2. **Verdict** — `CLEARED` or `NOT CLEARED` (+ blocking reason)
3. **Why** — one short paragraph
4. **Requirement Checklist** — compact checklist with status markers
5. **Missing Work** — every high and medium miss; low misses worth tracking
6. **Next Step** — checkpoint, rework (`slicer` rework mode (a) in factory;
   implementation standalone), or pause for a blocking decision
