# Subagent

Rules for delegating bounded work inside `factory`. Subagents are optional;
without them, run the same work serially in the parent. Parent `factory` owns
GitHub mutations (issues, labels, PRs, comments), branch integration, gates,
and final verification.

Cut parallel implementation assignments with [slicer](../../slicer/SKILL.md) so
`write_scope`s are disjoint and run each in an isolated worktree or branch.

## Good vs Poor Subagent Jobs

- **Good:** implement one slice brief; inspect a focused subsystem; run a
  contained bug investigation; cold-review a plan or PR diff against an issue;
  review correctness, tests, or security on named files; compare design options.
- **Poor:** own issue/PR lifecycle or label transitions; browse unrelated issues
  in the tracker; make user-level product rulings; edit overlapping files in
  parallel; replace parent verification.

## Role Patterns

| Role | Tools | Key constraints |
| --- | --- | --- |
| **Implementer** | file + terminal (no GitHub writes) | Follow slice brief and `write_scope`; enforce `red_first: yes` when set; no unrelated cleanup; do not rebase/push shared branches; report changed files and executed checks in ≤5 lines. |
| **Investigator** | file + terminal (+ web if needed) | Read-only unless authorized; separate confirmed evidence from inference; cite `path:line` and commands; end with a short recommendation. |
| **Plan / PR reviewer** | file (+ terminal if needed) | Read-only; judge against full issue thread + `**Ruling:**` comments + approved plan + earlier review rounds; never re-block accepted items; classify `blocking` vs `non-blocking` (or canonical `P0`/`P1`/`P2`) with `path:line` evidence; count deleted/weakened tests. |
| **Verifier** | file + terminal | Run exact named commands; report pass/fail excerpts; call out skips; make no fixes unless asked. |

Give each role only the tools it needs (strip GitHub write tokens from worker
subagents when your harness supports it so workers stay focused on their brief).

## Parallelism Rules

- **Safe:** independent read-only investigations; multiple reviewers on the same
  frozen commit/PR; implementers on disjoint `write_scope`s in separate
  worktrees/branches.
- **Unsafe:** overlapping file edits; parallel git lock/index mutations in one
  working tree; concurrent formatters on shared trees; editing an API while a
  sibling builds against it.

When in doubt, serialize implementers and parallelize reviewers.

## Verification and Failure Handling

Subagent replies are claims, not proof. Before committing, pushing, or advancing
gates, the parent must inspect material diffs, verify key checks ran, and
confirm no out-of-scope or guarded files were modified. Reviewers inform gates;
the parent decides.

If a subagent stalls, exceeds scope, or returns vague output: keep verified
evidence, tighten the packet, and spawn a fresh bounded subagent (or finish in
the parent).

## Handoff Packet Template

```text
Role: <implementer | investigator | reviewer | verifier>
Goal: <one bounded outcome>
Issue / PR Context: <#n, relevant Ruling/plan excerpt>
Inputs: <paths, logs, commands, constraints>
Allowed Scope: <exact write_scope or read-only>
Out Of Scope: <explicit exclusions>
Verification: <narrow commands to run>
Expected Output: <terse patch/report/verdict/evidence>
Escalate Instead Of Guessing If: <stop conditions>
```
