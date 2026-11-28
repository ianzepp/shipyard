# Loop

Detailed execution mechanics for `factory`. Canonical order, workflow
requirements, checkpoints, severity mapping, audit disposition, and closeout
live in [factory/SKILL.md](../SKILL.md); this file owns the operational loop.

## Operating Model

Factory executes phase candidates from [production](production.md) compiled by
[delivery](../../delivery/SKILL.md). Keep real phase boundaries, unlock the next
phase only after the current one is accepted, and batch remaining homogeneous
work once the first pattern is proven.

```mermaid
flowchart TD
    A["Vision / Goal / Roadmap"] --> B["Vision Readiness"]
    B --> C["Production Selects Phase Candidate"]
    C --> D["Delivery Compiles Implementation Spec"]
    D --> E["Record Phase Plan Per Workflow"]
    E --> SL["Slicer Cuts Slice List"]
    SL --> PB["Record Slice File, Then Phase Base In Ledger"]
    PB --> F["Implement Slices In Deps Order"]
    F --> SO["Slice Sign-off + Accept (durable per workflow)"]
    SO --> TS["Tidy Slice: prefix-tidy (cleanliness, no behavior change)"]
    TS --> H["Phase Gate: Verification Over Phase Change Set"]
    H --> PF["Poker-face"]
    PF --> L["Read-only Review + Future-work Discovery"]
    L --> M["Record Deferred Findings"]
    M --> Q["Evaluate Checkpoint"]
    Q --> R{"Gate PASS?"}
    R -- "No" --> K["Slicer Rework (a): Repair Slices, Accepted Like Any Slice"]
    K --> F
    R -- "Needs review, or two failed cycles on one finding" --> S["Pause for user decision"]
    R -- "Yes" --> T["Phase Accepted And Durable (per workflow)"]
    T --> P["Polish Accepted Phase Files, No Slice In Progress"]
    P --> AU["Audit When A Risk Signal Makes One Due"]
    AU --> U{"More phases?"}
    U -- "Yes" --> HK["Housekeeping At Inflection Points, Clean Tree"]
    HK --> C
    U -- "No" --> V["Closeout: Housekeeping, Goal Audit, Integration, Then Final Summary"]
```

This diagram mirrors [factory's Order](../SKILL.md#order); edit it there first.

## Ledger File

Default artifact layout and bookkeeping rules live in
[factory's Workflow](../SKILL.md#workflow). Keep one ledger per run (`ledger.md`
in the goal or campaign directory), never only in chat.

**Run-level sections:**

- `## Workflow`: source, branch layout (if any), slice isolation, durability
  mechanism, integration points, who records changes, artifact paths in use, and
  vocabulary mapping for local repo terms.
- `## Run State`: vision source and readiness, target repo, production roadmap /
  candidates, current/completed/pending/blocked phases, release posture, open
  questions.
- `## Deferred Findings / Future Work`: every deferred item with type, evidence,
  why deferred, suggested handling, owner, done-when, and priority.
- `## Audits`: audit report paths, verdicts, and independent-review items
  accepted by the user by name at closeout.
- `## Integration`: recorded at closeout (branch, merge, PR, final ref).

**Per-phase entry:**

- Spec path and slice-file path (slice status lives only in the slice file).
- `Phase Base`, recorded after plan artifacts are written.
- `Accepted Refs` (commits: short hash + subject; checkpoints: `tree:<id>` plus
  each slice's changed-path list as fallback).
- `Validation Evidence`, including failing-output summaries for `red_first: yes`
  slices.
- `### Checkpoint`: delivered outputs, slices accepted, tidy slice result,
  sign-off correctness notes, verification run, `poker-face` verdict or skip
  reason, evaluator modes, read-only review summary, deferred findings, gate
  result (`PASS` | `FAIL` | `NEEDS FURTHER REVIEW`), failed gates and cycle
  counts, residual risks, spec revisions, release decision, user decisions
  needed, **User Rulings** (single home for `NEEDS FURTHER REVIEW` rulings and
  risks accepted by name during the phase), **Accepted Polish** (refs made
  durable before a reopen), and next-phase readiness.

## Factory Intake

Before Phase 1:

1. Confirm inputs: vision boundary ([vision](vision.md)), production candidate
   ([production](production.md)), target repo, artifact paths, and checkpoint
   target. If the candidate is under-bounded, split it in production first.
2. Create `ledger.md` and settle `## Workflow` by precedence
   ([factory's Workflow](../SKILL.md#workflow)).
3. Record planning artifacts already left in place by upstream planning skills
   (commit on the feature branch in structures A/B — factory creates/switches
   branches here — or take a checkpoint in structure C).
4. Add each slice file path to the ledger once `slicer` writes it.

## Workflow Structures

Suggestions when neither repo instructions nor user preference settle the
workflow:

**A. Branch per slice** (multi-slice or multi-day work):

```text
main
└── <prefix>/main                         optional integration branch
    └── <prefix>/<feature>/main           feature branch; accepted slices merge here
        └── <prefix>/<feature>/<slice-id> one branch per slice (sibling of .../main)
```

Feature and slice branches are siblings because Git cannot hold both `a/b` and
`a/b/c`. Each slice branches from the feature branch; sign-off diffs it against
its base; acceptance merges it into the feature branch (new tip = `<ref>`).
Disjoint slices can run in parallel. Commit freely inside slice branches. On
acceptance, merge the feature branch into the integration branch and open a PR
to `main` if the workflow uses PRs.

**B. One feature branch, commit per accepted slice** (small/medium work): slices
run serially; a slice's diff is changes since the previous accepted slice
(untracked files included); acceptance is the commit (`<ref>` = commit hash).

**C. Agent does not commit** (user integrates): slices run serially in the
working tree and use [checkpoints](../SKILL.md#checkpoints). Acceptance takes a
checkpoint, writes `accepted tree:<id>` in the slice file, logs changed paths in
the ledger, reports a suggested commit message
([factory's Commits](../SKILL.md#commits)), and continues without waiting for a
user commit.

## Phase Selection and Granularity

Select the next phase by priority: (1) explicit user instruction, (2) selected
candidate from production, (3) first incomplete phase in goal/campaign, (4) next
dependency-unblocked unit, (5) largest coherent batch that passes one meaningful
checkpoint without crossing a split boundary. Do not skip around production
order without a user request or dependency reason.

Define the phase boundary before invoking `delivery`: `Phase Name`, `Phase
Goal`, `Phase Candidate`, `Inputs`, `Expected Outputs`, `Out Of Scope`,
`Checkpoint Target`.

**Granularity:** phase size is not slice size (`slicer` keeps slices at 5–10
minutes; a phase is the batch whose gate is worth running together). Avoid both:

- **Too large:** multiple unrelated checkpoints, cross-cutting ownership
  boundaries, broad speculative refactoring before testable results, or hard to
  attribute a gate failure. Split before delivery.
- **Too small (long-tail splitting):** applying a proven pattern to one file,
  variant, command, or fixture while identical items remain, or where spec/gate
  ceremony exceeds implementation. Merge homogeneous work into one batch before
  delivery (or mid-phase with a short spec revision note).

## Delivery Handoff

Invoke [delivery](../../delivery/SKILL.md) for the selected phase (one spec per
phase, saved as `phase-<n>.md` unless repo convention differs; small
already-specified phases may use the existing issue or goal, keeping the
ledger). Record the spec per the workflow.

If the phase needs more than one slice, cut it with
[slicer](../../slicer/SKILL.md) into `phase-<n>.slices.md`, record the slice
file per the workflow, and then record `Phase Base` in the ledger. If
implementation reveals a materially wrong spec, add a short revision note to the
spec before continuing.

## Verification Scoping

Use the project's plain test runner unless a measured alternative is faster with
identical results. Scope narrowly and widen at gates:

- **Inner loop (implementer, slice sign-off, polish):** touched package, module,
  or test only (`cargo test -p <crate> --lib`, `go test ./pkg/...`,
  `pytest path/to/test_file.py::test_name`, `npm test -- path/to/file`).
- **Phase checkpoint:** every package touched by the phase (unit + integration).
- **Release gate / audit:** full suite. Reserve bare whole-repo runs (e.g.
  `cargo test` without `-p`) for checkpoints or audits.

## Running a Slice List

Run the saved slice list in `deps` order (`deps` wait for `accepted`). Run
disjoint slices in parallel only when subagents are available and the workflow
isolates each slice's changes; otherwise run serially.

- Give each implementer only the slice brief and repo instructions.
- Reject diffs outside `write_scope` (return to implementer, or file
  `blocked-scope` → `slicer` rework mode (b)). Route out-of-slice follow-ups to
  `slicer` rework mode (c).
- **Split trigger:** two sign-off failures on a slice, or implementer reports it
  exceeds its brief → `slicer` split mode (one level only; a split slice hitting
  the trigger again escalates to `NEEDS FURTHER REVIEW`).

**Slice diff:** the slice's isolated changes (untracked files included via
`git status --porcelain -uall`, bookkeeping excluded) — e.g. slice branch vs
base, diff since prior accepted slice, or `git diff <prev checkpoint> <new
checkpoint>`. Without isolation, run serially and diff recorded changed paths
between slice start and acceptance.

**Per-slice steps:**

1. Set status to `in-progress`; record the workflow's isolation start state.
2. Hand the implementer the slice brief.
3. If `red_first: yes`: write the test, run it, confirm it fails for the stated
   reason (for a brand-new module, stub its interface inside `write_scope` first
   so it fails on behavior, not missing import), and log a failing-output
   summary in the phase ledger. Only then implement.
4. Implement within `write_scope`.
5. Run slice sign-off (first failure returns to implementer; second hits split
   trigger).
6. Accept: make durable per the workflow and update slice status to
   `accepted <ref>`. (In committing workflows, record the commit hash on the
   next bookkeeping update; `git log` `Slice:` trailers break ties. In structure
   C, checkpoint ids in slice file and ledger are authoritative.)

**Slice sign-off passes when:**

1. Slice diff touches only `write_scope` (bookkeeping excluded).
2. Formatter, linter, and brief's narrow check pass on `write_scope`.
3. Brief's test exists and passes (with red-first failure recorded when
   `red_first: yes`), or brief justifies no test and existing tests covering
   `write_scope` pass.
4. Read-only `correctness` read of the slice diff finds no `CRITICAL` or `HIGH`
   (≈ `P0`/`P1`) issue (`MEDIUM`/`LOW` become ledger notes; update mode is only
   for correctness-mode phases).

Append rework and split cuts as new sections in the same slice file; never
rewrite accepted slices.

## Agent Policy

Explicitly invoking `factory` authorizes bounded subagents under this policy
without re-asking. Without subagents, run the same work serially in the parent.

- **Allowed:** read-only explorers (repo mapping, commands, call paths, contract
  checks, checkpoint evidence), read-only reviewers / future-work discovery, and
  bounded implementers (one per slice; parallel only on disjoint `slicer` write
  scopes in an isolating workflow).
- **Supervision:** factory owns diff review, integration, validation, gates, and
  durability. Tell implementers they are not alone in the tree and must not
  revert foreign changes; require changed-file and verification reports; sanity
  check explorer claims against the live repo; serialize git writes in a shared
  tree. See [subagent.md](subagent.md) for prompt packets and role constraints.

## Tidy Slice

In-phase structural cleanup runs as `<prefix>-tidy`, the final slice in a phase
cut ([slicer's Tidy Slice](../../slicer/SKILL.md#the-tidy-slice),
[cleanliness Factory Phase Use](../../cleanliness/SKILL.md#factory-phase-use)).
It applies `cleanliness` to the phase's changed files with no behavior change
and is signed off and accepted like any slice. Out-of-phase structural debt is
logged under `Deferred Findings / Future Work` (`Type: cleanliness`). If nothing
needs changing, sign off with status `accepted -` ("no changes") and note it in
the Checkpoint.

## Phase Gate

Runs over the **phase change set** (from `Phase Base` to current accepted state)
after every slice, including `<prefix>-tidy`, is accepted:

1. **Verification:** run phase-checkpoint verification
   ([Verification Scoping](#verification-scoping)) and log commands and results.
2. **Poker-face:** run [poker-face](../../poker-face/SKILL.md) whenever a goal,
   spec, or acceptance criteria exist (skip only when none exist; unavailable
   delegation uses a self-contained cold pass). Apply blocking/deferral rules
   from [Verdicts and Severity](../SKILL.md#verdicts-and-severity).
3. **Review and future-work discovery (mandatory, read-only):** inspect changed
   files, adjacent code, docs, and validation with code-review and local
   readability lenses (sloppy/fragile code, deduplication, size/complexity
   exceedances — label as heuristic if no repo metric exists, stale docs or
   operator notes, test/lint/observability gaps, non-blocking bugs). Classify
   every finding as:
   - `phase-blocking` → fails gate → `slicer` rework mode (a).
   - `deferred` → record under `Deferred Findings / Future Work` with `Type`
     (`bug`, `duplication`, `refactor`, `future-work`, `cleanliness`,
     `size-metric`, `docs`, `test-gap`, `validation-gap`, `other`), `Evidence`,
     `Why Deferred`, `Suggested Handling`, `Owner`, `Done-when`, and `Priority`
     ([Verdicts and Severity](../SKILL.md#verdicts-and-severity)). Surface
     deferred items after the checkpoint and in the final summary (or explicitly
     state none found).
4. **Checkpoint:** evaluate the delivery spec's checkpoint and write the phase's
   `### Checkpoint` ledger section (`PASS` | `FAIL` | `NEEDS FURTHER REVIEW`).

On `FAIL`: log failure and cycle count, route blocking findings to `slicer`
rework mode (a), accept repair slices through sign-off, and rerun affected gate
checks over the updated phase change set. Fix forward; never mark a failed phase
complete. On `NEEDS FURTHER REVIEW` (or two failed cycles on one finding), pause
and present the options in
[Resumption and Failure](../SKILL.md#resumption-and-failure).

## Phase Completion

A phase is complete only when: its plan and ledger are saved and current; every
slice is accepted (or replaced by accepted split/rework slices); tidy slice is
accepted (or omitted for docs-only with reason); verification ran (or skips
documented); `poker-face` cleared (or validly skipped); read-only review ran
with deferred items recorded; checkpoint passed (or explicitly overridden); and
the phase change set contains only phase slices plus bookkeeping. Keep phases
identifiable in history when the workflow allows (squash workflows record the
phase in the ledger).

## Polish

After the phase gate passes (work durable, no slice in progress), run
[polish](../../polish/SKILL.md) over the phase's accepted primary source files
(excluding generated, vendored, lock, build, cache, fixture-only, and
third-party files unless intentionally changed as primary work). In repair
phases, polish runs only if requested.

**If polish discovers a bug or unresolved correctness/boundary/validation issue
after the gate passed:**

1. Polish pauses; log the finding and make no fix in a polish edit.
2. Make finished polish edits durable per the workflow (or checkpoint) and list
   their refs under `Accepted Polish` in the phase's Checkpoint.
3. Route the finding to `slicer` rework mode (a) for a repair slice in the same
   phase starting from that state.
4. Mark the phase's Checkpoint as reopened with its cycle count.
5. Run the repair slice through sign-off to acceptance.
6. Rerun verification → `poker-face` → review for the **affected scope**:
   `poker-face` and review cover the repair slices' changes (re-checking
   affected/missing items against the original target); verification runs over
   the whole phase change set; `Accepted Polish` refs are not re-reviewed as
   phase work.
7. Once the checkpoint passes again, resume polish.

Record inspected files in `.polish-inspected.json` at pass end (stale timestamps
after user commits in non-committing workflows merely re-suggest files, which is
harmless). Out-of-phase discoveries go to `Deferred Findings / Future Work`.

After polish, run a mid-goal audit if a risk signal makes one due
([After Audit](../SKILL.md#after-audit)).

## Housekeeping Between Phases

Run [housekeeping](../../housekeeping/SKILL.md) only between phases at
inflection points, or at [Closeout](../SKILL.md#closeout) before the
goal-completion audit — never during an active phase or with an in-progress
slice, and only on a clean tree (bookkeeping excluded).

## Release and Version Checkpoints

After each accepted phase, decide whether user-visible behavior, CLI/API/schema
contracts, migrations, deployment shape, operator docs, or accumulated
checkpoints call for a release step:

- `release-now` — add/run a release phase following repo conventions and
  explicit authorization gates (never publish, deploy, push registries, alter
  DNS/payments, or run destructive migrations without authorization).
- `release-prep` — update version metadata, changelog, release notes, or
  migration docs; stop before external publication if authorization is needed.
- `defer-release` — continue; record why and the next checkpoint to reconsider.
- `not-applicable` — no release surface affected.

## Iteration Control

After a phase is accepted, polished, and audited when due:

- execute release work if `release-now`;
- run `housekeeping` if at an inflection point on a clean tree;
- continue to the next unblocked phase (merging adjacent homogeneous phases when
  a proven pattern applies, or revising the phase list if dependencies shifted);
- promote deferred findings into a follow-up phase or separate plan if the user
  chooses;
- pause if the next phase requires a user decision;
- run [Closeout](../SKILL.md#closeout) once all phases are accepted.

Each new phase starts fresh at `Phase Selection` with its own delivery spec,
slice file, and phase base, sharing the run's single ledger.
