---
name: campaign
description: Coordinate several related goals, bugs, features, or delivery tracks through one durable routing artifact. Use when one goal, delivery spec, or factory run is too narrow.
---

# Campaign

Completion contract and routing control plane for multiple related tracks.
Orders campaign stages and lowers them into `delivery` or `factory`; never
implements product work directly.

Flow: `campaign → delivery → slicer → factory`.

## Modes and Artifacts

State the mode before substantive work (a filename containing `CAMPAIGN` does
not decide mode):

- **Draft or maintain:** create, review, revise, or validate the campaign
  artifact only. Default for new or underspecified initiatives.
- **Run:** use an existing campaign as the control plane and lower its next
  eligible stage. Default for an existing campaign with an execution objective.
  Local downstream execution is authorized unless the campaign, repo rules, or
  user reserve a gate; production changes, deployments, payments, credentials,
  destructive data changes, and outbound effects still require stated authority.

Default path: `docs/campaigns/<campaign-name>/CAMPAIGN.md` (short kebab-case;
repo convention wins; record path used). Leave the artifact in place; factory
intake records it per [factory's Workflow](../factory/SKILL.md#workflow) and
keeps `ledger.md` beside it when running the campaign.

## Ground Truth and Scope Closure

Verify every material status claim against live code, tests, test output,
ledgers, and Git history. Docs state intent; missing or weak evidence means
incomplete. Identify: desired end state, all admitted items/deliverables, stage
status and evidence, dependencies/gates/stop conditions, first incomplete
unblocked stage, and external-effect boundaries.

**Scope closure:** every admitted item is mandatory through implementation and
verification. Sequencing may split work but may never discard, downgrade, or
evict admitted scope; out-of-contract work goes to separate intake. Changing the
contract requires an explicit amendment naming what is replaced and what
replaces it; a narrow single-turn request never silently narrows the campaign.

## Draft or Maintain

Produce one artifact letting a later agent pick the next stage without rereading
all source docs. Include:

1. Summary and desired end state.
2. Scope and explicit exclusions.
3. Ground truth inspected and source authority.
4. Current track states and next actions.
5. Ordered stages (status, source, dependency/gate, lowering target `delivery` /
   `factory` / both, full stage scope, and batching/splitting/discovery rules).
6. Dependencies, gates, and stop conditions.
7. Validation and closeout conditions.
8. Open routing decisions.

Do not invent implementation acceptance criteria from conceptual prose or embed
slice-level factory tasks in `CAMPAIGN.md`.

## Run Loop

1. Read the campaign and authoritative sources; reconstruct admitted scope and
   desired end state.
2. Verify completed stages and gates from live evidence.
3. Select the first incomplete, unblocked stage; keep it as one coherent outcome
   unless evidence shows a concrete dependency, risk, ownership, validation,
   migration, or external-effect boundary.
4. Lower through `delivery` (one spec per factory phase) if a repo-aware spec is
   needed, then through `factory` (or named process) if execution-ready and
   authorized.
5. Validate with honest stage-scoped evidence.
6. Update `CAMPAIGN.md` and the owning goal's `## Status` immediately with
   evidence, routing changes, blockers, and next stage.
7. Continue while the next stage is clear, safe, and authorized.

Research and documentation campaigns follow the same admitted-scope and evidence
rules.

## Stop and Completion

Pause when authority is missing, sources conflict, a routing decision is
unresolved, or an effect crosses a reserved gate; name the exact boundary and
decision required.

Never call a campaign complete merely because the artifact is coherent, a next
stage or spec exists, or partial tests pass. Complete only when every admitted
item is implemented and verified, or the user explicitly amends the contract,
following [factory's Closeout](../factory/SKILL.md#closeout) (campaign
completion audit resolved per
[factory's After Audit](../factory/SKILL.md#after-audit), and no open
independent-review item unless accepted by the user by name in the ledger).

In draft mode, report whether the next stage is ready for `delivery`, ready for
`factory`, routing-only, or missing discovery. In run mode, lower the ready
stage instead of stopping at a label.
