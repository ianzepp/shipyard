---
name: slicer
description: Split oversized GitHub issues into ordered child issues (one PR each), cut one PR-sized issue into ordered commit slices with exact write scopes, or cut rework slices from blocking PR reviews or CI failures. Planning only; writes no code.
---

# Slicer

Decomposes approved work against live code without writing product code. Operates
at two coarse levels:

1. **Issue split (`split-issue`):** splits an issue that exceeds one PR into
   ordered child issues (`gh issue create`, ≤ 6 parts, each 1 mergeable PR with
   `Part of #<n>` and `blocked-by` edges) and labels the parent as an epic.
2. **PR slice plan (`slice`):** cuts one PR-sized issue/plan into small,
   ordered commit slices (recorded as a terse comment on the issue or in the PR
   description — never as a repo markdown file).

Flow: `campaign (epic) → delivery (plan) → slicer (split / slice plan) → factory (PR) → review → (rework via slicer)`.

Skip `slicer` when an issue is already one clean commit.

## Modes

- **Split issue (`split-issue`):** input is an oversized issue (often from
  `delivery`'s `split` verdict). Create ≤ 6 ordered child issues (bigger scopes
  split into ≤ 6 coarser children that may split again). Each child gets: clear
  title, `Part of #<parent>`, `blocked-by #<m>` if ordered, concrete `Done when`
  items, and the relevant steps from the plan. Create children without trigger
  labels first, wire GitHub's native `sub_issues` (parent → child) and
  `dependencies/blocked_by` edges (for ordered parts) via the REST API, and only
  then apply the repo's epic label to the parent and ready/plan/triage labels to
  children per [factory's GitHub Workflow](../factory/SKILL.md#github-workflow).
- **Slice (`slice`):** cut one PR-sized issue into ordered commits (5–10 min
  each by default) with exact `write_scope`, `deps`, `red_first`, and a final
  tidy commit (`cleanliness`, no behavior change) unless docs-only.
- **Rework (`rework`):** turn blocking PR review findings, failing CI, a
  `blocked-scope` report, an out-of-slice follow-up, or a human `**Ruling:**`
  comment (quoted verbatim in the brief) into targeted rework slices on the PR
  branch. Never re-cut already-accepted commits or widen the issue.
- **Split slice (`split`):** when one slice fails sign-off twice or exceeds its
  brief, replace it with 2–4 smaller slices (`<old id>.1`, `<old id>.2`, …)
  inheriting only non-accepted `deps`. **One level only:** a replacement slice
  hitting the trigger again escalates/parks.

## Check the Code First

Read `AGENTS.md` / `CLAUDE.md` once and re-read live `main` (or the PR branch)
before cutting. Omit items already landed on `main` (note SHAs in one line).
Escalate/park if the issue and live code disagree in a way code cannot settle.

## Scope Rules

- **Size:** 5–10 minutes per commit slice (or repo target); 1 cohesive mergeable
  PR per child issue.
- **Disjoint parallel scopes:** parallel slices share no file; chain shared
  files with `deps` or merge them.
- **Renames travel with call sites:** never split a rename into "add new name"
  and "switch callers later" or leave stale aliases.
- **Foundation first, wide fan-out:** shared types, skeletons, and hot shared
  files (registries, dispatchers, CLI tables) go in an early foundation slice
  or fixed order.
- **Respect file size limits & visibility:** keep edits under project file-size
  limits (new helper file in `write_scope` + wiring line) and ensure all called
  symbols are visible/exported.
- **Tests travel with code:** include test files in `write_scope`; justify any
  test-free slice in its brief.
- **Tidy slice last:** every multi-slice PR touching source files ends with
  `<prefix>-tidy` (`deps`: all other slices, `red_first: no`, `write_scope`:
  union of changed files + new helper files under same dirs; applies
  [cleanliness](../cleanliness/SKILL.md) with zero behavior change). Omit for
  docs-only PRs and repair-only rework.
- **Single-repo slices:** no cross-repo `deps` (cross-repo release ordering is
  a separate issue/milestone edge, not a slice edge).

## Slice Fields and Brief

Keep the slice plan terse (see [references/format.md](references/format.md)):
each slice lists `id`, `title`, `write_scope`, `deps` (acyclic; omit already
committed slices), `red_first` (`yes` for new behavior/bug fixes; `no` for
mechanical edits, renames, docs, tidy), and a brief naming exact `path:line`,
failing input or requirement, change, assertion target (behavior/type/code,
never prose text), expected pre-fix failure reason when `red_first: yes`
(instructing interface stubbing for brand-new modules), narrow check, any
quoted `**Ruling:**`, and the strict `write_scope` rule.

## Escalate

Stop and park/return to the issue owner instead of slicing when:

- issue/plan and live code contradict irreconcilably;
- a cross-repo dependency is required;
- rework demands an unruled design change (a `**Ruling:**` comment settles it);
- a split-slice replacement hits the split trigger again.

Never return an empty slice list to skip work. Post the terse slice plan (or
child issue links) on the issue/PR and keep chat output to a one-line summary.
