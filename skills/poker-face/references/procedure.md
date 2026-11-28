# Poker-Face Procedure

Detailed mechanics for [poker-face](../SKILL.md). Gate rules, factory placement,
and output format live in `SKILL.md`; severity/deferral policy lives in
[factory's Verdicts and Severity](../../factory/SKILL.md#verdicts-and-severity).

## 1. Reconstruct the Target Cold

Reread the original target (goal, issue, delivery spec, checkpoint target, or
audit findings' `done_when` in a repair phase) *before* reading the
implementer's summary. Write a concrete "done" statement a second reader can
compare against the diff.

## 2. Build the Requirement Checklist

Convert the target into an explicit checklist before judging code:

- user-visible behaviors promised;
- internal behaviors required to make those promises true;
- explicitly named files, modules, commands, docs, tests, configs, migrations,
  data, or generated artifacts;
- acceptance criteria and checkpoint conditions;
- non-goals and already-accepted follow-ups.

Never omit an item on the assumption it was probably handled.

## 3. Inspect Actual Evidence

Check live repository state for every item: read affected files and specs,
inspect `git status` and the phase change set, review or run validation, search
for named APIs/routes/flags/tests/fixtures/docs/migrations, and verify
generated outputs or runtime behavior where required. Cite exact evidence, not
just "file X changed."

## 4. Run the Independent Audit

Use an independent evaluator subagent when available. Without subagents, run a
**self-contained cold pass** (build the checklist from the plan before reading
summaries/ledgers/commits, then inspect the phase change set against it) and
report `Evaluator mode: self-contained cold pass` plus why no subagent was used.

### Evaluator Prompt Shape

Keep the prompt factual — never argue that the work is complete:

1. Supply the original target, spec, acceptance criteria, out-of-scope items,
   and already-accepted follow-ups.
2. Supply repo state pointers: phase change set, changed files, validation
   results, known residual risks.
3. Instruct the evaluator to act as a fresh session judging requirement
   completion only (ignore style/architecture unless blocking a requirement).
4. Request: reconstructed checklist with `SATISFIED | PARTIAL | MISSING |
   UNVERIFIED | NOT APPLICABLE` per item; every `HIGH`/`MEDIUM`/`LOW` miss with
   evidence; `Completion estimate: NN%` (secondary); `Reasoning: 2–4 sentences`.

## 5. Score the Result

Tally `High misses`, `Medium misses`, `Low misses`, `Unverified requirements`,
and secondary `Completion estimate`:

- Any `HIGH` miss, unapproved `MEDIUM` miss (or any `MEDIUM` miss breaking an
  acceptance criterion), or `UNVERIFIED` core requirement → `NOT CLEARED` →
  rework (step 6).
- Only `LOW` misses or approved deferrals → `CLEARED`. If the secondary
  completion estimate is below `95%`, explain why the gate still clears or route
  to rework.

## 6. Rework and Rerun

When misses block:

1. Hand missing checklist items to [slicer](../../slicer/SKILL.md) rework mode
   (a) inside factory (standalone: implement missing work directly).
2. Update/rerun validation (over the full phase change set inside factory).
3. Rerun `poker-face` against the **original target** (not the fix summary),
   re-judging every previously missing/affected item and confirming the repairs
   did not regress satisfied items; accepted polish refs are not re-judged.
4. Repeat until cleared or blocked on a user decision (respecting factory's
   2-cycle gate cap in [Phase Gate](../../factory/references/loop.md#phase-gate)).
