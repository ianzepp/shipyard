---
name: poker-face
description: Audit a pull request or completed work against the linked GitHub issue, rulings, and approved plan.
---

# Poker Face

Post-implementation completion gate for **requirement truth** (not behavioral
correctness, style, or architecture critique — see
[correctness](../correctness/SKILL.md) and
[cleanliness](../cleanliness/SKILL.md)). Compares the PR diff and live checkout
against the original GitHub issue, `**Ruling:**` comments, and approved plan
rather than trusting the PR author's summary.

| Skill | Question |
| --- | --- |
| `delivery` | Is there a sound, repo-grounded implementation plan? |
| `correctness` | Does the code behave correctly? |
| `poker-face` | Does the PR satisfy every promised requirement and `Done when` item? |
| `cleanliness` | Is complexity shaped into maintainable structure? |
| `factory` | Did the PR pass its gate? |

## When To Use

Use at a PR gate or whenever completed work has a written target (GitHub issue,
`**Ruling:**` comments, approved `delivery` plan, or audit findings). Do not
use when scope is still shifting, no written requirement exists, or the request
is for bug hunting, root-cause diagnosis, or architecture review.

## PR Gate Use (Inside Factory)

Mandatory at the [factory](../factory/SKILL.md#order) PR gate whenever the
linked issue has `Done when` items or a plan (equally usable standalone).
Unavailable delegation is never a skip reason: run a self-contained cold pass
(`Evaluator mode: self-contained cold pass`).

- Compares the PR diff and live code against the issue body, every human
  `**Ruling:**` comment, the approved plan comment (if any), and the PR's
  `Done when` checklist.
- **`Fixes #<n>` vs `Refs #<n>`:** under `Fixes #<n>`, every `Done when` item
  must be met with executed evidence (missing, dropped, shrunk, skipped, or
  unrun items block). Under `Refs #<n>`, partial delivery is valid when
  cohesive, green, nothing half-built is reachable, and open items remain
  honestly unchecked.
- Verdict mapping (`CLEARED` / `NOT CLEARED`) and `HIGH` / `MEDIUM` / `LOW`
  blocking and deferral rules are canonical in
  [factory's Verdicts and Severity](../factory/SKILL.md#verdicts-and-severity).
- Blocking misses route to rework commits on the PR branch (`slicer` rework);
  after repairs, rerun verification and re-judge missing/affected items against
  the original issue/rulings (confirming no regression on prior items; accepted
  polish commits are not re-judged).

## Hard Rules

- Read the full issue thread (`gh issue view <n> --comments`), `**Ruling:**`
  comments, and approved plan *before* reading the PR description or summary.
- Reconstruct the complete requirement checklist from the issue/plan before
  judging code.
- Verify live code, tests, configs, schemas, routes, CLI behavior, and executed
  command output directly — changed filenames are clues, not proof.
- Mark every item: `SATISFIED`, `PARTIAL`, `MISSING`, `UNVERIFIED`, or
  `NOT APPLICABLE`.
- Classify every `PARTIAL`, `MISSING`, and `UNVERIFIED` item:
  - **HIGH:** core promised outcome absent, broken, misplaced, violating a
    `**Ruling:**`, or unverified where verification was required.
  - **MEDIUM:** supporting behavior, edge case, test, doc, or integration gap
    that makes a fresh reviewer call the PR incomplete.
  - **LOW:** minor wording, polish, or non-blocking gap.
- List every miss individually; **miss classification is authoritative**
  (secondary completion % never overrides blocking `HIGH` or unapproved
  `MEDIUM` misses).

## Procedure and Terse PR Comment Format

Follow the 6-step procedure in [references/procedure.md](references/procedure.md).
Post one short, air-traffic-control PR comment:

```markdown
**Poker Face (`<CLEARED | NOT CLEARED>` · `<independent | self-contained cold pass>`):** <1–2 line summary; H/M/L/unverified counts; secondary NN%>

- [x] `<requirement>` — <concrete evidence>
- [ ] `<requirement>` — **[HIGH|MEDIUM|LOW · MISSING|PARTIAL|UNVERIFIED]** <what is missing>

**Next:** <proceed to review/polish | rework missing items on PR branch | pause for ruling>
```
