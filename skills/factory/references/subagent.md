# Subagent

Rules for delegating bounded work inside `factory`. Subagents are optional;
without them, run the same work serially in the parent. Parent `factory` always
owns global state, phase boundaries, ledgers, gates, durability, and final
verification.

Cut multi-worker implementation assignments with [slicer](../../slicer/SKILL.md)
so write scopes are disjoint.

## Good vs Poor Subagent Jobs

- **Good:** implement one slice brief; inspect a focused subsystem; run a
  contained bug investigation; review a diff against a spec; review quality,
  tests, or security on named files; compare two approaches and recommend one.
- **Poor:** own the phase lifecycle; choose phase boundaries or checkpoints;
  make user-level product calls; edit overlapping files in parallel; run
  unbounded repo exploration; replace parent verification.

## Role Patterns

| Role | Tools | Key constraints |
| --- | --- | --- |
| **Implementer** | file + terminal | Scope to slice brief and `write_scope`; enforce `red_first: yes` (fail before fix, include failing-output summary) when set; forbid unrelated cleanup; commit/record only inside an assigned slice branch if the workflow grants one; report changed files and checks run. |
| **Investigator** | file + terminal (+ web if needed) | Read-only unless authorized; separate confirmed evidence from inference; cite exact files, symbols, commands; end with a short recommendation. |
| **Spec reviewer** | file (+ terminal if needed) | Judge against supplied spec excerpt; return `PASS` or specific gaps; separate missing requirements from optional improvements; no style commentary unless spec-relevant. |
| **Quality reviewer** | file (+ terminal if needed) | Run after spec clears; use canonical `P0`/`P1`/`P2` scale ([Verdicts and Severity](../SKILL.md#verdicts-and-severity)); focus on bugs, maintainability, security, tests, conventions with file:line evidence; return `PASS` (no `P0`/`P1`; `P2` deferred) or `FAIL`. |
| **Verifier** | file + terminal | Run exact named commands; report pass/fail with excerpts; call out skipped checks and why; make no fixes unless asked. |

Give each role only the tools it needs (e.g. file-only for doc review).

## Parallelism Rules

- **Safe:** independent read-only investigations; multiple reviewers on the same
  frozen diff; implementers on disjoint `write_scope`s in an isolating workflow;
  read-only research tasks.
- **Unsafe:** overlapping file edits; parallel git index mutations or commits in
  one working tree; concurrent formatters on shared trees; editing an API while
  a sibling builds against it; depending on unaccepted results.

When in doubt, serialize implementers and parallelize reviewers.

## Verification and Failure Handling

Subagent summaries are claims, not proof. Before advancing gates or accepting
work, the parent must inspect material diffs, review or rerun key verification
commands, verify expected artifact paths, and confirm the worker made no
disallowed git/workflow mutations. Reviewers inform gates; the parent decides.

If a subagent fails, returns vague output, exceeds scope, or blocks: preserve
useful evidence, tighten the handoff packet, and spawn a fresh bounded subagent
(or resume in the parent). Never let one subagent context sprawl across changed
goals.

## Handoff Packet Template

Package the exact context instead of telling a subagent to rediscover the repo
(for an implementer, the slice brief supplies scope and criteria):

```text
Role: <implementer | investigator | spec reviewer | quality reviewer | verifier>
Goal: <one bounded outcome>
Phase Context: <current phase and why this job exists>
Inputs: <spec excerpt, paths, logs, commands, constraints>
Allowed Scope: <files/dirs/actions allowed>
Out Of Scope: <explicit exclusions>
Verification: <commands/checks to run or inspect>
Expected Output: <patch/report/verdict/evidence/questions>
Escalate Instead Of Guessing If: <stop conditions>
```
