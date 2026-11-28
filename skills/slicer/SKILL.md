---
name: slicer
description: Cut an approved plan (a delivery spec, a factory phase, or a settled issue) into small self-contained implementation slices with exact write scopes and a dependency graph. Also re-cuts work after a failed review or check (rework) and replaces a slice that failed sign-off twice or proved larger than its brief (split). Use between delivery and implementation, or when factory needs bounded worker assignments. Planning only; writes no code.
---

# Slicer

Cuts an approved plan into **slices**: small, self-contained changes an
implementer can finish from the brief alone, in parallel where write scopes
allow. Re-reads live code before cutting; never plans, judges the plan, or
writes product code.

Flow: `campaign → delivery → slicer → factory → review → (rework via slicer)`.

Use `delivery` first when the outcome is not yet specified; skip `slicer` when
the entire change is already one slice.

## Units, Phases, and Slices

- **Delivery unit:** one logical change.
- **Factory phase:** unit of verification (one spec and one slice file per phase
  by default).
- **Slice:** unit of implementation inside a phase.

Slices cut the plan and never widen it. Factory owns slice sign-off,
verification, review, and the [workflow](../factory/SKILL.md#workflow). A slice
is **accepted** when it passes
[slice sign-off](../factory/references/loop.md#running-a-slice-list) and becomes
durable per the workflow; `deps` wait for `accepted`.

## Modes

Each request runs one mode over one plan:

- **Slice:** cut the full remaining plan from the spec, target repos, and size
  target.
- **Rework:** cut repair or replacement slices from one or more of:
  - **(a)** review findings and failing check output (given accepted slices);
  - **(b)** a `blocked-scope` report (slice, requested paths, reason, and
    current write scopes in the run);
  - **(c)** an out-of-slice follow-up reported by an implementer (slice inside
    this plan or escalate as new intake);
  - **(d)** the user's recorded ruling after `NEEDS FURTHER REVIEW` (in the
    phase Checkpoint of the ledger) — settles the design for that finding; quote
    its exact words in the slice briefs.

  Inputs (b) and (c) come from factory's slice runner. A **repair phase**
  (rework of a `block_ship` audit or a residual fixed now) is also a rework cut,
  written to its own `repair-<n>.slices.md` file. Emit replacement slices
  (`<old id>.<n>`, taking over the old slice's non-accepted deps) or extra
  slices (`<prefix>-<n>`, unused ids). Never re-cut accepted work or widen the
  plan.
- **Split:** triggered when a slice fails sign-off twice or the implementer
  reports it exceeds its brief. Replace it with 2–4 smaller slices
  (`<old id>.1`, `<old id>.2`, …) in the same repo that inherit its non-accepted
  deps and replace it in downstream `deps`. **One level only:** a replacement
  slice hitting the split trigger escalates instead of splitting again.

## Check the Code First

Read project instructions (`AGENTS.md`, `CLAUDE.md`, `README.md`) once; every
brief must obey them. Re-read live code before cutting because paths, line
numbers, and symbols drift. Omit already-delivered plan items and note them in
one line under `Notes`. If the plan and code disagree in a way code cannot
settle, escalate.

## Scope Rules

- **Size:** default 5–10 minutes for a mid-level implementer (or the project's
  target) — e.g. one defect + test or one mechanical edit across 1–2 files. When
  in doubt, cut smaller and chain with `deps`.
- **Disjoint parallel scopes:** parallel slices share no file; chain overlapping
  slices via `deps` or merge them.
- **Renames travel with call sites:** never split a rename into "add new name" +
  "switch callers later" or leave aliases. If large, make the rename its own
  early slice and chain dependents after it.
- **Foundation first, wide fan-out:** put shared types, skeletons, new imported
  files, and registry hooks in an early slice or short chain; keep the longest
  chain as short as the plan allows.
- **Hot shared files:** edit once in the foundation (with hook points) or chain
  in a fixed order; never let siblings race on registries, dispatchers, or CLI
  tables.
- **Respect file size limits:** when an edit would breach a project file-size
  limit, place new logic in a new file within `write_scope` and add only the
  wiring line to the existing file.
- **Reachable symbols:** everything a slice calls must be visible/exported; put
  visibility edits in the slice (if uncontested) or foundation.
- **Tests travel with code:** include test files in `write_scope` per repo
  layout. Any test-free slice must justify why in its brief.
- **Tidy slice last:** every phase cut ends with `<prefix>-tidy` (see
  [The Tidy Slice](#the-tidy-slice)).
- **Single-repo slices:** no cross-repo `deps` (cross-repo release ordering is
  an escalation, not a slice edge).

## Slice Fields

- `id`: `<prefix>-<n>` for slice-mode and extra rework slices; `<old id>.<n>`
  for rework replacements and splits; `repair<n>-<k>` for repair phases.
- `title`: under 100 characters.
- `repo`: only when the plan spans multiple repositories.
- `write_scope`: exact files (including tests and regenerated outputs, naming
  the generator command in the brief); directory only when files cannot be known.
- `deps`: slice ids that must be accepted first (`none` if none). Acyclic. In
  rework and split, omit any slice that is already accepted (it is already in
  the tree).
- `red_first`: `yes` for new behavior or bug fixes; `no` for mechanical edits,
  renames, docs, and `<prefix>-tidy`.
- `status`: slicer writes `pending`; factory updates it per
  [factory's Workflow](../factory/SKILL.md#workflow). Status lives only in the
  slice file.
- `brief`: self-contained plain paragraphs (below).

## The Tidy Slice

Every phase cut ends with `<prefix>-tidy` (`deps`: every other slice in the cut;
`red_first: no`; `write_scope`: union of the other slices' write scopes plus new
files under the same directories for extracted helpers).

Its brief applies [cleanliness](../cleanliness/SKILL.md) with **no behavior
change** (may restructure tests without altering assertions; adds no new tests),
names the narrow check, requires existing tests to pass unchanged, and directs
any discovered behavior bug to a rework follow-up rather than an edit. If
nothing needs changing, status becomes `accepted -` ("no changes").

Omit `<prefix>-tidy` only for docs-only phases (explain in `Notes`) and repair
phases. Rework/split cuts add no new tidy slice; if `<prefix>-tidy` is not yet
accepted, add the new slices to its `deps` and note it.

## The Brief

The implementer never sees the full plan. Every brief must:

- name exact files, functions, and current line numbers;
- state what is wrong (with a concrete failing input) or what is missing, and
  what to change;
- name the test to add and what it asserts (stable error type, code, or
  observable result — never prose message text);
- state `red_first`, and when `yes`, the exact failure reason expected before
  the change (and, for brand-new modules, instruct stubbing the interface first
  so the test fails on behavior rather than missing import);
- quote any settled decision or user ruling verbatim;
- list binding rules from project instructions;
- name the narrow build/test check (advice while coding; enforced at sign-off);
- end with the scope rule: edit only `write_scope` (otherwise change nothing and
  report `blocked-scope` with paths and reason); report outside work as a
  follow-up; never destroy foreign work or rewrite accepted/shared history.

## Escalate

Stop and return to the plan owner (spec, campaign, or user) instead of slicing
when:

- plan and code disagree and code cannot settle it;
- a cross-repo dependency is required;
- work cannot fit the size target;
- rework requires a design choice the plan did not settle (input (d) is settled
  by the user's ruling);
- rework has nothing left to cut;
- split targets a slice already created by a split.

Never return an empty slice list to skip work. State what disagrees and the
decision needed.

## Output and Ready

Save next to the plan: default `docs/goals/<goal-name>/phase-<n>.slices.md`
(`repair-<n>.slices.md` for repair phases; repo convention wins; record path in
header). Append rework/split cuts as new sections; never rewrite accepted
slices. Leave the file in place for factory intake to record per
[factory's Workflow](../factory/SKILL.md#workflow). See
[references/format.md](references/format.md) for layout and examples.

Ready only when: every remaining plan item is in exactly one slice (or noted
already delivered); parallel slices share no file; `deps` are acyclic with
minimal longest chain; every brief cites live checkout code; every slice sets
`red_first` and carries a test (or justifies none); and slice-mode cuts end with
`<prefix>-tidy` (or note why not).

Finish with a short summary: slice-file path, slice count, longest chain, and
any escalation. Do not paste the slice list into chat.
