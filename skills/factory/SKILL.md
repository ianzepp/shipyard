---
name: factory
description: Execute multi-phase or correctness-heavy implementation work through scoped planning, implementation, verification, review, and integration.
---

# Factory

Factory owns sustained implementation from an execution-ready goal or campaign
stage through verified, accepted changes.

```text
confirm intent → settle workflow → select phase → compile delivery → slice → implement and accept → phase gate → polish → audit when due → continue → closeout
```

Use `delivery` when the user wants planning without implementation, `campaign`
when several tracks need a routing contract, and read-only diagnosis when the
user has not asked for repair. A simple scoped change can skip Factory unless
the user asks for the lifecycle.

## Authority and Scope

Establish target repo, authoritative goal or campaign, phase frontier, artifact
paths, [workflow](#workflow), and checkpoint from repo evidence and prior
instructions; ask only for material unresolved decisions.

Campaign scope is a completion contract: every admitted item stays mandatory
until implemented and verified. Phases sequence work; they never silently narrow
it. Out-of-scope discoveries go to separate intake. Preserve unrelated and
foreign work. Production effects, credentials, destructive data operations,
deployments, payments, and outbound actions remain behind explicit gates.

## Phase Loop

Run one coherent phase at a time:

1. **Intake.** Confirm goal readiness ([vision](references/vision.md)). Create
   the run's single ledger, settle the [workflow](#workflow) in `## Workflow`,
   and record existing planning artifacts per that workflow
   ([loop](references/loop.md#factory-intake)).
2. **Select phase.** Pick one phase candidate from the frontier
   ([production](references/production.md)).
3. **Specify.** Compile through `delivery` unless boundaries, dependencies, and
   validation are already explicit. One delivery spec is one factory phase by
   default; multi-phase goals get one spec and one slice file per phase. Small,
   already-specified phases may use the existing issue or goal as their plan;
   the ledger is still required. Record plan artifacts per the workflow.
4. **Slice.** Cut multi-slice phases with `slicer` (ending with `<prefix>-tidy`
   unless no source files change). Record the [phase base](#workflow) in the
   ledger after the spec and slice file are written.
5. **Implement and accept.** Run slices in `deps` order; sign off and accept
   each per the workflow ([loop](references/loop.md#running-a-slice-list)).
   Parallelize workers only on disjoint write scopes when the workflow isolates
   each slice's changes.
6. **Phase gate.** Over the phase change set, run verification → `poker-face` →
   read-only review and future-work discovery → checkpoint
   ([loop](references/loop.md#phase-gate)).
7. **Integrate phase.** Confirm accepted work is durable and integrate at any
   phase-end point the workflow names.
8. **Polish.** Run `polish` on accepted primary source files changed by the
   phase, with no slice in progress ([loop](references/loop.md#polish)).
9. **Mid-goal audit.** Run `auditor` if a risk signal makes one due, and resolve
   it per [After Audit](#after-audit). (The goal-completion audit runs in
   [Closeout](#closeout), after housekeeping.)
10. **Record and decide.** Update goal/campaign `## Status` and ledger with
    evidence per the workflow. Record the release decision
    ([loop](references/loop.md#release-and-version-checkpoints)).
11. **Continue or close.** Advance to the next eligible phase while scope,
    authority, and gates are clear; otherwise pause at the exact boundary. Once
    all phases are accepted, run [Closeout](#closeout).

## Order

Canonical sequence inside and around a phase (other skills point here rather
than restating it):

```text
per slice (deps order): implement → slice sign-off → accept (durable per workflow)
phase gate (phase change set): verification → poker-face → review → checkpoint
phase passes → polish (no slice in progress; edits separate from slice work)
mid-goal audit when a risk signal makes one due (After Audit)
housekeeping only between phases, at inflection points, on a clean tree
all phases accepted → closeout (housekeeping → goal-completion audit → integration)
```

- **Tidy slice:** in-phase structural cleanup is `<prefix>-tidy`, cut by
  `slicer` using `cleanliness` with no behavior change, accepted like any slice.
- **Housekeeping:** between phases or at closeout only, on a clean tree
  (bookkeeping excluded), never while a slice is in progress.
- **Polish:** accepted work only, no slice in progress, separate from slice
  work. A bug found after the gate passed reopens the checkpoint
  ([loop](references/loop.md#polish)).
- **Poker-face:** mandatory at the phase gate whenever a goal, spec, or
  acceptance criteria exist; skip only when none exist and record why. Without
  delegation, run a self-contained cold pass (`Evaluator mode: self-contained
  cold pass`); unavailable delegation is never a skip reason.
- **Skipping a lens:** requires a recorded reason.
- **Gate blockers:** route to `slicer` rework mode (a), accept the repair slices
  through sign-off, and rerun affected gate checks. Never stop at a plan when
  implementation was requested, and never mark a failed phase complete unless
  the user explicitly accepts the named risk.

## Workflow

The **workflow** defines how changes are isolated, made durable, and integrated.
Factory does not impose a VCS layout. Settle it at intake and record it in the
ledger's `## Workflow` section:

- source (repo instructions, user preference, or agent choice);
- branch layout, if any;
- how a slice's own changes are isolated for sign-off;
- durability mechanism (commit, merge, or [checkpoint](#checkpoints));
- integration points (merge, pull request);
- who records changes (agent or user);
- vocabulary mapping when repo instructions use local terms ("unit", "task",
  "story") for slice or phase.

**Precedence:** repo instructions (`AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING`,
branch protection, existing practice) → user preference → agent choice from
[Workflow Structures](references/loop.md#workflow-structures).

**Requirements:**

1. Accepted work is durable before anything depending on it starts.
2. Each slice's changes can be isolated for sign-off, including new untracked
   files (`git status --porcelain -uall` or equivalent). If not, run slices
   serially and record changed paths at slice start and acceptance.
3. Each phase has a recorded base and reviewable change set for the phase gate.
4. Audits receive a frozen ref or range that nobody mutates during the audit.
5. Polish and housekeeping run only on accepted work with no slice in progress.

**Git safety (hard rule):** never destroy or overwrite work you did not make
(`reset --hard`, `checkout -- .`, `restore`, `clean` over foreign changes);
never rewrite accepted, integrated, or shared history; never force-push a shared
branch. Fix forward. History edits on a private WIP branch are a workflow
choice.

**Accepted and slice status:** a slice is **accepted** once it passes
[sign-off](references/loop.md#running-a-slice-list) and becomes durable per the
workflow. Slice status lives only in the slice file; the ledger points to it:

```text
- status: pending | in-progress | accepted <ref> | blocked-scope | split into <ids> | reworked by <ids>
```

`<ref>` is a commit hash, feature-branch tip after merge, `tree:<id>` for a
checkpoint, or `-` when the workflow records none. `deps` wait for `accepted`.

**Bookkeeping files and default layout:** the goal, campaign, delivery spec,
slice file, ledger, audit reports, and `.polish-inspected.json`. Repo
conventions win; record the paths used. Default layout:

```text
docs/goals/<goal-name>/
  GOAL.md                   goal artifact (short kebab-case <goal-name>)
  ledger.md                 one ledger per run, with per-phase checkpoints
  phase-<n>.md              delivery spec for phase n
  phase-<n>.slices.md       slice list for phase n
  repair-<n>.slices.md      slice list for repair phase n (after audit)
  audit.md, audit-<n>.md    audit reports (re-audits never overwrite)
docs/campaigns/<campaign-name>/
  CAMPAIGN.md               campaign routing artifact
  ledger.md                 when factory runs the campaign
```

Ad-hoc audits without a goal use `audits/<base>..<head>.md`;
`.polish-inspected.json` stays at the repo root. Bookkeeping files are excluded
from slice scope checks and clean-tree checks, travel with the work they
document (unless repo or user says otherwise), and must be durable before
closeout ends.

**Clean tree:** no unaccepted changes outside bookkeeping files (in committing
workflows: nothing uncommitted except bookkeeping; in checkpoint workflows: no
changes since the latest accepted checkpoint).

**Phase base:** the ref or checkpoint recorded in the ledger after the phase's
plan artifacts are written. The **phase change set** runs from phase base to the
current accepted state.

### Checkpoints

In workflows where the agent does not commit (structure C in
[Workflow Structures](references/loop.md#workflow-structures)), a **checkpoint**
is a saved working-tree snapshot id (distinct from the phase gate's Checkpoint
ledger section). Suggested mechanism:

```bash
idx="$(git rev-parse --git-dir)/shipyard-index"
rm -f "$idx" && GIT_INDEX_FILE="$idx" git add -A && GIT_INDEX_FILE="$idx" git write-tree
```

This leaves the real index, branches, and working files untouched, includes
untracked non-ignored files, and prints a tree id recorded as `accepted
tree:<id>`.

- **Phase base:** checkpoint taken after writing the phase's plan artifacts.
- **Slice diff:** `git diff <previous checkpoint> <new checkpoint>`.
- **Commits:** the user may commit anytime; the agent never waits for a commit.
- **Resume & audits:** checkpoint ids in the slice file and ledger are
  authoritative and serve as audit `base` / `head`.
- **Lifetime:** unreferenced tree objects can be garbage-collected after a few
  weeks, so the ledger also stores each slice's changed-path list as fallback.

## Commits

Factory imposes no commit granularity or message format; repo conventions win.
In committing workflows, the suggested slice commit message is:

```text
<type>(<scope>): <slice title>

Slice: <id>
```

The `Slice:` trailer enables resumption from `git log`.

## Verdicts and Severity

| Skill | Verdicts | Maps to factory gate |
| --- | --- | --- |
| `goal-check` | `READY` / `NOT READY` / `NEEDS FURTHER REVIEW` | `PASS` / `FAIL` / `NEEDS FURTHER REVIEW` |
| `poker-face` | `CLEARED` / `NOT CLEARED` | `PASS` / `FAIL` |
| `red-green` | `CLEARED` / `NOT CLEARED` / `BLOCKED` | `PASS` / `FAIL` / `NEEDS FURTHER REVIEW` |
| `auditor` | `clean_pass` / `residual` / `block_ship` | `PASS` / `PASS` with deferred findings / `FAIL` |

**Severity:** `auditor`'s `P0` / `P1` / `P2` is canonical (`correctness`
`CRITICAL` ≈ `P0`, `HIGH` ≈ `P1`, `MEDIUM`/`LOW` ≈ `P2`). At slice sign-off,
`CRITICAL`/`HIGH` returns the slice to its implementer; `MEDIUM`/`LOW` become
ledger notes.

**Poker-face blocking rules:** `HIGH` misses always block. `MEDIUM` misses block
unless the user approves deferring them (surfaced before the gate passes and
recorded as deferred findings with owner and done-when) or the plan already
names them as deferred; a `MEDIUM` miss breaking an acceptance criterion is
never deferrable. `LOW` misses are noted.

**Deferred-finding priorities:**

- `P0` / `P1`: never deferred — fail the gate and go to rework unless the user
  explicitly accepts the named risk.
- `P2`: `important` by default; `blocking-later` when a named later phase,
  release, or closeout requires it.
- Noted-only (`poker-face` `LOW`, cosmetic `P2`): `opportunistic`.
- **Independent-review items** (self-audit or critical-risk security review):
  always `blocking-later` for release gates and goal/campaign closeout. Closeout
  waits until an independent reviewer signs off or the user accepts the item by
  name (recorded in the ledger).

## After Audit

**Audit-due triggers:** goal or campaign completion, release gates, user
request, or risk signals (**auth, permissions, tenancy, data migration,
persistence, money or destructive-data paths, concurrency, public API or schema
change, security-sensitive input**). Optional per phase otherwise.

Risk-signal audits run in the phase loop; the goal-completion audit runs in
[Closeout](#closeout) after housekeeping. Goal-level range runs from the first
phase's base to the integrated tip or final checkpoint. The auditor writes only
its report file (`audit.md`, then `audit-<n>.md` starting at 2; never
overwrites); factory records it per the workflow.

- `block_ship` → `slicer` rework → **repair phase** → re-audit original base to
  new head/checkpoint.
- `residual` → defer each finding to the ledger with owner and observable
  done-when (user decides when). Fixing a residual now runs as a repair phase;
  re-audit is due if the fix touches a risk-signal surface.
- `clean_pass` → record in ledger.

**Repair phase rules:** plan is the audit findings (no new delivery spec); slice
file is `repair-<n>.slices.md` with ids `repair<n>-<k>`; no tidy slice; polish
runs only if requested; `poker-face` checks against the findings' done-when; two
`block_ship` verdicts on the same finding pause with `NEEDS FURTHER REVIEW`.

## Closeout

Close a goal or campaign in order:

1. All phases accepted.
2. Run `housekeeping` if due (default scope: paths the goal changed), before the
   audit so the audit covers it; freeze the audit range afterward.
3. Resolve the goal-completion audit (`clean_pass`, or residuals deferred with
   owner and done-when; all independent-review items closed or accepted by the
   user by name in the ledger).
4. Integrate per the workflow (merge; open a PR only when the workflow or user
   asks).
5. Set `## Status` in `GOAL.md` to `complete <ref>` (integrated ref or final
   checkpoint).
6. Close the ledger with integration state recorded and make all bookkeeping
   durable per the workflow.

Factory is complete when closeout is done.

## Decomposition and Review Modes

Batch homogeneous work after proving the first pattern; split only at a named
dependency, risk, ownership, validation, migration, external-effect,
shared-write, or unresolved-design boundary. Avoid mega-phases mixing unrelated
gates and micro-phases where ceremony exceeds code.

Factory owns integration, phase validation, checkpoints, durability, and
reporting; workers own only their slice briefs and record changes only where the
workflow permits (e.g. inside their slice branch).

Use [correctness-mode](references/correctness-mode.md) for bug-fixing or
invariant-hardening phases and [red-green-mode](references/red-green-mode.md)
when testability or coverage is itself a deliverable. Inside factory, both feed
`slicer` and run through slice sign-off at narrow test scope, widening at
checkpoints. Treat worker and reviewer reports as evidence to challenge.

## Resumption and Failure

Resume from the ledger (including `## Workflow`), slice-file `status` lines, and
workflow history (`git log` `Slice:` trailers, or checkpoint ids in structure
C) — never from chat history.

On gate failure, preserve evidence, route blocking findings to `slicer` rework
mode (a), and continue unaffected work. Caps:

- **Two failed gate cycles** on the same finding (or two `block_ship` audits on
  it) → `NEEDS FURTHER REVIEW` and pause.
- **Split is one level only:** a replacement slice hitting the split trigger
  escalates to `NEEDS FURTHER REVIEW` rather than splitting again.
- Also pause only for missing authority, unavailable infrastructure, conflicting
  contracts, or material unresolved decisions.

**Resuming after `NEEDS FURTHER REVIEW`:** offer the user four options and
record the ruling once, in the phase's Checkpoint section of the ledger:

- accept the named risk;
- amend scope or plan (`goal-forge` or `delivery`);
- give direction for another rework attempt (resets that finding's cycle count;
  becomes `slicer` rework input (d) and settles the design for that finding);
- stop.

## Completion Report

Point to durable artifacts rather than pasting them into chat. Report: completed
phases and specs, behavior delivered, verification and review evidence, accepted
refs (for commits: count, short hash, subject), audit verdicts and disposition,
goal/campaign status updates, integration state, release decision, deferred
follow-ups, and pending phases or blockers.

## References

Load only when the situation arises:

- [references/loop.md](references/loop.md) — ledger schema, workflow structures,
  phase granularity, slice runner, phase gate, polish/reopen, release decisions
- [references/vision.md](references/vision.md) — entry readiness check
- [references/production.md](references/production.md) — selecting and
  sequencing phase candidates
- [references/subagent.md](references/subagent.md) — delegating bounded work or
  independent reviews
- [references/correctness-mode.md](references/correctness-mode.md) — factory
  delta for bug-fix / hardening phases
- [references/red-green-mode.md](references/red-green-mode.md) — factory delta
  for testability / coverage phases
- Sibling skills: [slicer](../slicer/SKILL.md),
  [correctness](../correctness/SKILL.md),
  [cleanliness](../cleanliness/SKILL.md),
  [poker-face](../poker-face/SKILL.md), [polish](../polish/SKILL.md),
  [housekeeping](../housekeeping/SKILL.md), [red-green](../red-green/SKILL.md),
  [auditor](../auditor/SKILL.md)
