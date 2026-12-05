---
name: campaign
description: Coordinate several related goals, bugs, features, or delivery tracks through one durable GitHub epic/tracking issue. Use when one issue or PR is too narrow.
---

# Campaign

Completion contract and routing control plane for multiple related tracks,
stored as one **GitHub tracking / epic issue** (optionally paired with a GitHub
Milestone). Orders stages as linked child issues and lowers them into
`delivery` or `factory`; never implements product work directly.

Flow: `campaign (epic issue) → delivery (plan) → slicer (split/slices) → factory (PRs)`.

## Modes

State the mode before substantive work:

- **Draft or maintain:** create, revise, or audit the tracking issue and its
  child issue links only. Default for new or underspecified initiatives.
- **Run:** use an existing tracking issue as the control plane, verify live
  state, and lower the next incomplete, unblocked child issue into `delivery`
  or `factory`. Local downstream execution is authorized unless the epic, repo
  rules, or user reserve a gate; production, deploys, credentials, payments,
  destructive data ops, and outbound effects still require stated authority.

Inspect `gh label list` and apply the repo's appropriate epic/tracking label
per [factory's GitHub Workflow](../factory/SKILL.md#github-workflow) (never
mark an epic as ready for single-PR implementation). When creating or admitting
child issues, link each child to the epic via GitHub's native `sub_issues` API
and wire native `dependencies/blocked_by` edges between ordered stages before
applying automation trigger labels.

## Ground Truth and Scope Closure

Verify every stage's status from live GitHub + repo evidence (merged PRs,
closed issues, live code, tests) — unchecked boxes or stale prose never override
the repo, and a closed issue without verified code is still incomplete.

**Scope closure:** every admitted child issue / requirement is mandatory until
implemented and verified. Sequencing or splitting may reorganize stages, never
quietly drop admitted items; out-of-contract work goes into separate issues
outside the epic. Changing the campaign contract requires an explicit
`**Ruling:**` amendment comment naming what is replaced; a narrow single-turn
request never silently narrows the campaign.

## Tracking Issue Format

Keep the epic body scannable so a cold agent can pick the next stage without
reading every child thread:

1. **End State:** 2–3 lines defining campaign completion.
2. **Scope & Exclusions:** admitted tracks and explicit non-goals.
3. **Stages (ordered checklist):**
   - `- [ ] #<n> — <outcome> (depends on: <none | #m>; next: delivery | factory)`
4. **Gates & Stop Conditions:** shared validation, external-effect boundaries,
   release posture.
5. **Open Routing Decisions:** unresolved cross-track decisions (or `none`).

Do not embed slice-level tasks in the epic body — those belong on each child
issue/PR.

## Run Loop

1. Read the epic issue, all `**Ruling:**` comments, and child issue states.
2. Reconcile checklist state against merged PRs and live `main`.
3. Select the first incomplete, unblocked child issue (respecting `blocked-by`
   edges and explicit user/P0 priority). Keep one coherent stage intact unless
   evidence reveals a real dependency, risk, ownership, migration, or
   external-effect boundary.
4. Lower to `delivery` if it needs a repo-aware plan comment, or directly to
   `factory` if execution-ready and authorized.
5. Update the epic's checklist and post a one-line progress note when a stage
   lands or blocks.
6. Continue while the next stage is clear, safe, and authorized.

## Stop and Completion

Pause when authority is missing, sources conflict, a cross-track routing
decision is unresolved, or an effect crosses a reserved gate; label/assign the
epic or blocking child appropriately and name the exact decision needed.

Never close a campaign merely because child issues exist, plans are written, or
partial PRs merged. Close only when **every** admitted child issue is closed
with verified evidence (or amended by `**Ruling:**`), required closeout audits
are resolved, and no independent-review item remains open without explicit user
acceptance.

In draft mode, report the epic URL and which child issue is ready next. In run
mode, lower the ready child rather than stopping at a label.
