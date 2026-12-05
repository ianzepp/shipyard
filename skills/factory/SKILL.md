---
name: factory
description: Execute issue-backed implementation work through repo-aware planning, sliced commits, pull request gates, review, polish, and closeout.
---

# Factory

Factory owns sustained implementation from an execution-ready GitHub issue (or
campaign tracking issue) to a verified, reviewed pull request. Git holds code;
GitHub issues, comments, labels, and pull requests hold process state.

```text
intake issue → plan & slice → branch & commits → open/update PR → PR gate (CI + poker-face + review) → polish → audit when due → ready for review / closeout
```

Use `delivery` when the user wants a plan comment without code, `campaign` when
multiple tracks need an epic/tracking issue, and read-only diagnosis when repair
was not requested. A trivial scoped change can skip Factory unless the user
wants the full lifecycle.

## Authority and Scope

Confirm the target repo, authoritative issue (plus its full comment thread and
any linked epic), base branch, and repo workflow rules before editing. Ask only
for material decisions that neither the repo nor the issue thread settles.

- **Scope is a contract:** every `Done when` item on the issue stays mandatory
  unless amended by a human `**Ruling:**` comment. Out-of-scope discoveries
  become separate issues (`gh issue create`), never silent scope expansion.
- **Assignee lock:** never take over an issue assigned to a human without their
  instruction.
- **Hard gates:** production changes, deployments, credentials, payments,
  destructive data operations, and outbound effects require explicit authority.

## Execution Loop

Run one issue (one phase / one PR) at a time:

1. **Intake:** read the issue in full (body, all comments, linked PRs/issues).
   Treat the latest `**Ruling:**` comment as governing over earlier prose or
   superseded plans. Verify the issue is grounded and ready (if vague or stale,
   route to `goal-check` or `goal-forge` rather than guessing).
2. **Plan if needed:** if no approved implementation plan comment exists and
   boundaries/validation are not already explicit, run `delivery` to post a
   terse plan comment (`Read at <sha>`). If the work exceeds one cohesive PR,
   split into ordered child issues (`slicer`) and mark the parent as an epic.
3. **Slice:** break multi-step work into an ordered slice plan in the issue or
   PR description (ending with a tidy commit unless docs-only).
4. **Branch and implement:** branch from base (`agent/issue-<n>` or repo
   convention). Implement slices in `deps` order as clean commits on the PR
   branch, passing [slice sign-off](references/loop.md#running-slices) on each
   (`red_first: yes` for new behavior or bug fixes).
5. **Open or update PR:** push the branch and open (or update) one PR carrying
   the verbatim `Done when` checklist with one-line executed evidence per item:
   - `Fixes #<n>` only when **every** item is met with executed evidence;
   - `Refs #<n>` for honest, cohesive partial progress (builds, tests pass,
     nothing half-built reachable) so the issue stays open for the next pass.
6. **PR gate:** wait for required CI checks, run `poker-face` against the issue
   + `**Ruling:**` + approved plan, and run read-only review (correctness, test
   integrity, scope). Post one terse gate comment; route blockers to rework
   commits on the PR branch.
7. **Polish:** once the PR gate passes, run `polish` over the PR's changed
   primary source files as separate commits (`Polish-Primary:` trailer).
8. **Audit when due:** run `auditor` before merge for high-risk or release-gate
   PRs, or rely on post-merge holistic auditing per [After Audit](#after-audit).
9. **Closeout:** file deferred findings as new issues, record the release
   decision, mark the PR ready for review, and update labels per
   [Closeout](#closeout).

## Order

Canonical sequence for one issue/PR (other skills point here rather than
restating it):

```text
per slice (deps order): implement → slice sign-off → commit on PR branch
tidy commit (cleanliness, no behavior change) when source files changed
PR gate: narrow/CI verification → poker-face → read-only review
gate passes → polish (separate commits on PR branch)
pre-merge audit when high-risk / release-gate (else post-merge holistic audit)
housekeeping only in a dedicated maintenance PR on a clean tree
closeout → ready for review (merge only when authorized) → post-merge audit when due
```

- **Tidy commit:** in-phase structural cleanup (`cleanliness`, no behavior
  change) runs as the final implementation commit before the PR gate.
- **Housekeeping:** never mixed into feature PRs; runs in its own maintenance
  PR on a clean tree between features or before a release.
- **Polish:** runs after the PR gate passes, in separate commits. A bug found
  during polish pauses polish, lands as a repair commit, and reruns the
  affected PR gate checks ([loop](references/loop.md#polish)).
- **Poker-face:** mandatory at the PR gate whenever the issue has acceptance
  criteria or a plan; unavailable delegation uses a self-contained cold pass
  (`Evaluator mode: self-contained cold pass`), never a skip.

## GitHub Workflow

State lives in GitHub, not in repo bookkeeping files (no `docs/goals/`,
`ledger.md`, or slice files).

- **Labels (adaptive):** inspect `AGENTS.md` / `CLAUDE.md` and `gh label list`
  first. Apply the repo's appropriate label for each state (triage, planning,
  ready, parked/blocked, epic/parent, audited, deferred/cleanliness) — never
  hardcode label names when the repo already has conventions. Create a missing
  label only if repo policy permits. Agents mutate labels directly by default;
  if repo instructions state that a reconciler or CI owns label transitions,
  post the repo's structured outcome marker instead.
- **Dependencies & ordering (native GitHub edges):** whenever creating
  interdependent issues or epic children, wire GitHub's native dependency graph
  instead of relying on markdown text alone:
  - `blocked_by`: `gh api repos/<owner>/<repo>/issues/<n>/dependencies/blocked_by -X POST -F issue_id=<blocker_db_id>` (pass the blocker's numeric REST `.id`, not its issue number).
  - `sub_issues`: `gh api repos/<owner>/<repo>/issues/<parent>/sub_issues -X POST -F sub_issue_id=<child_db_id>`.
  - **Create → wire edges → apply trigger labels:** create the issue without
    automation trigger labels (`status:triage`, `status:ready`, `status:pick`,
    `status:auto`) first, wire its `sub_issues` and `dependencies/blocked_by`
    edges, and only then add trigger labels so schedulers cannot race ahead of
    the dependency graph.
- **Comments (air traffic control):** keep comments terse — fields and one-line
  bullets, no narrative prose, no restating the issue. Edit one status comment
  in place (`<!-- agent-status -->`) for progress; append concise verdict
  comments for plans, gates, and pauses.
- **`**Ruling:**` comments:** a human comment starting with `**Ruling:**`
  supersedes conflicting prose in the issue body or earlier plans.
- **Git & PR safety (hard rule):** never destroy or overwrite foreign work;
  never rebase or force-push a shared or reviewed PR branch — merge base or fix
  forward. Guard out-of-scope paths (e.g. `.github/`, local benchmark receipts)
  unless explicitly named by the issue.
- **Self-review guard:** GitHub rejects `--approve` and `--request-changes`
  from the PR author's own account. Post structured `COMMENT` reviews (or PR
  comments) with explicit `Evaluator mode: independent | self-audit |
  self-contained cold pass`.
- **Merge authority:** stop at a **green, ready-for-review PR** by default.
  Merge (preferring squash pinned to the reviewed head SHA) only when repo
  policy or the user explicitly authorizes it.

## Verdicts and Severity

| Skill | Verdicts | Maps to PR gate |
| --- | --- | --- |
| `goal-check` | `READY` / `NOT READY` / `NEEDS FURTHER REVIEW` | Ready / Plan or Triage / Parked |
| `poker-face` | `CLEARED` / `NOT CLEARED` | `PASS` / `FAIL` |
| `red-green` | `CLEARED` / `NOT CLEARED` / `BLOCKED` | `PASS` / `FAIL` / `NEEDS FURTHER REVIEW` |
| `auditor` | `clean_pass` / `residual` / `block_ship` | `PASS` / `PASS` with filed issues / `FAIL` |

**Severity:** `auditor`'s `P0` / `P1` / `P2` is canonical (`correctness`
`CRITICAL` ≈ `P0`, `HIGH` ≈ `P1`, `MEDIUM`/`LOW` ≈ `P2`).

- **Slice sign-off:** `CRITICAL`/`HIGH` returns the slice to its implementer;
  `MEDIUM`/`LOW` are noted.
- **Poker-face:** `HIGH` misses and any `MEDIUM` miss breaking a `Done when`
  item always block. Other `MEDIUM` misses block unless the user approves
  deferring them (filed as a follow-up issue) or the issue/plan already defers
  them. `LOW` misses are noted.
- **Deferred findings:** `P0`/`P1` are never deferred without explicit human
  risk acceptance (`**Ruling:**`). Valid `P2` and out-of-scope findings are
  filed as new GitHub issues with owner/area label and `Done when` (never left
  to rot in comments).
- **Independent-review items** (self-audit trust-boundary cap or critical-risk
  security review): block merge/closeout until an independent reviewer signs
  off or the user explicitly accepts the named surface in a `**Ruling:**`
  comment.

## After Audit

**Audit triggers:** release gates, user request, post-merge continuous audit,
or risk signals (**auth, permissions, tenancy, data migration, persistence,
money or destructive-data paths, concurrency, public API or schema change,
security-sensitive input**).

- **Pre-merge audit** (high-risk PR or release gate): `block_ship` → rework
  commits on the PR branch → re-audit pinned to the new head SHA (two
  `block_ship` verdicts on the same finding park for human input). `residual` →
  file follow-up issues (or fix on the PR now; re-audit if a risk-signal
  surface changed). `clean_pass` → proceed to closeout.
- **Post-merge holistic audit** (merged PRs against live `main`): zero nits;
  checks cross-PR interactions and `**Ruling:**` compliance. Substantive
  findings become new sanitized triage issues (escaping `@mentions` and
  replacing `Fixes #n` with `relates to #n`); comment on the PR only when
  findings are filed; apply the repo's audited label.

## Closeout

Close out an issue/PR in order:

1. All planned slices and tidy commit are on the PR branch; `Done when`
   checklist is complete and honest (`Fixes #<n>` or `Refs #<n>`).
2. Required CI checks, `poker-face`, and read-only review are green.
3. Polish is complete (if applicable) and any required pre-merge audit is
   resolved (including any independent-review items).
4. Deferred findings are filed as linked GitHub issues; release posture
   (`release-now`, `release-prep`, `defer-release`, `not-applicable`) is noted
   in the PR summary.
5. Mark the PR **ready for review** (remove draft). Merge only if explicitly
   authorized by repo policy or the user; otherwise hand off cleanly.
6. Update issue/epic labels appropriately (or emit the repo's outcome marker
   when a reconciler owns transitions).

## Resumption and Failure

Resume from GitHub and Git state (`gh issue view --comments`, `gh pr view
--comments`, `gh pr checks`, `git log`) — never from chat history.

- **Two sign-off failures** on a slice (or a slice exceeding its brief) →
  one-level `slicer` split; a split slice hitting the trigger again escalates.
- **Two failed PR gate cycles** on the same finding (or two `block_ship`
  audits on it) → **park the issue**: apply the repo's parked/needs-review
  label, remove ready label, assign the human owner, and post one terse comment
  with the PR link, failure summary, and options:
  1. accept the named risk (`**Ruling:**`);
  2. amend scope/design (`**Ruling:**` or issue edit);
  3. give direction for another rework attempt (resets that finding's count);
  4. close or stop.

Unassigning and moving the issue back to ready/plan resumes the loop.

## Completion Report

Keep chat output to a short pointer (do not paste diffs or full specs): PR URL,
linked issue (`Fixes` vs `Refs`), `Done when` summary, verification/CI and
review/audit verdicts, filed follow-up issues, release decision, and merge or
parked status.

## References

- [references/loop.md](references/loop.md) — intake, issue/PR granularity,
  slice runner, `Done when` verification, PR gate, polish reopen, release
  decisions
- [references/subagent.md](references/subagent.md) — delegating bounded work or
  independent reviews
- [references/correctness-mode.md](references/correctness-mode.md) — factory
  delta for bug-fix / hardening issues
- [references/red-green-mode.md](references/red-green-mode.md) — factory delta
  for testability / coverage issues
- Sibling skills: [goal-check](../goal-check/SKILL.md),
  [campaign](../campaign/SKILL.md), [delivery](../delivery/SKILL.md),
  [slicer](../slicer/SKILL.md), [correctness](../correctness/SKILL.md),
  [cleanliness](../cleanliness/SKILL.md), [poker-face](../poker-face/SKILL.md),
  [polish](../polish/SKILL.md), [housekeeping](../housekeeping/SKILL.md),
  [red-green](../red-green/SKILL.md), [auditor](../auditor/SKILL.md)
