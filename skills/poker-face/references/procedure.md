# Poker-Face Procedure

Detailed mechanics for [poker-face](../SKILL.md). Blocking/deferral rules live
in [factory's Verdicts and Severity](../../factory/SKILL.md#verdicts-and-severity).

## 1. Reconstruct the Target Cold

Read the full linked GitHub issue (`gh issue view <n> --comments`), including
every `**Ruling:**` comment and any approved `delivery` plan comment, *before*
reading the PR author's description or summary. Note whether the PR claims
`Fixes #<n>` (full closure) or `Refs #<n>` (honest partial progress).

## 2. Build the Requirement Checklist

Convert the target into an explicit checklist before inspecting the PR:

- every `Done when` item verbatim (never drop or merge items);
- user-visible and required internal behaviors, rulings, named files/APIs/tests/
  migrations/docs, and explicit non-goals.

## 3. Inspect Actual Evidence

Check live PR diff (`gh pr diff`) and checkout state for every item: code
paths, tests, configs, schemas, CLI outputs, and executed validation/CI
(`gh pr checks`). Confirm an approved plan was followed or any departure is
explicitly justified by code evidence. Cite exact evidence, not just changed
filenames.

## 4. Run the Independent Audit

Use an independent evaluator subagent when available. Without subagents, run a
**self-contained cold pass** (build the checklist from the issue before reading
the PR summary, then inspect the diff against it) and report
`Evaluator mode: self-contained cold pass`.

### Evaluator Prompt Shape

Keep the prompt factual — never argue that the PR is complete:

1. Supply the full issue body, `**Ruling:**` comments, approved plan, and
   non-goals.
2. Supply the PR diff, `Done when` checklist, and CI/validation results.
3. Instruct the evaluator to act as a fresh session judging requirement truth
   only (ignore style unless blocking a requirement).
4. Request: checklist with `SATISFIED | PARTIAL | MISSING | UNVERIFIED |
   NOT APPLICABLE` per item; every `HIGH`/`MEDIUM`/`LOW` miss with evidence;
   secondary `Completion estimate: NN%`; 1–2 line summary.

## 5. Score the Result

- Any `HIGH` miss, unapproved `MEDIUM` miss (or any `MEDIUM` miss breaking a
  `Done when` item under `Fixes #<n>`), or `UNVERIFIED` core requirement →
  `NOT CLEARED`.
- Only `LOW` misses or approved deferrals (filed as follow-up issues) →
  `CLEARED`. (If secondary estimate < 95% with zero H/M misses, explain why
  it clears or route to rework.)

## 6. Rework and Rerun

When `NOT CLEARED`: route missing items to rework commits on the PR branch
([slicer](../../slicer/SKILL.md) rework inside factory), rerun verification
over touched packages/CI, and rerun `poker-face` against the **original issue
and rulings** (re-judging missing/affected items and confirming no regression
on satisfied items; accepted polish commits are not re-judged). Respect
factory's 2-cycle PR gate cap ([PR Gate](../../factory/references/loop.md#pr-gate)).
