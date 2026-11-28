# Shipyard

Agent skills for the engineering process: the planning, delivery, and review
work that turns an idea into shipped code.

You bring a rough idea or an unscoped feature. Shipyard gives your coding agent
(Claude Code, Codex, Cursor, or any harness that reads skill files) a
disciplined path to verified, accepted changes:

```text
idea → explore → goal → readiness check → campaign → spec → slices → build → phase gate → polish → audit when due → closeout → shipped
```

Each step is a skill with one job: read what the prior step left in the repo,
do its work, and write a durable artifact for the next. Enter at whatever step
fits your work today.

## Why

Coding agents write code quickly and stumble on the discipline around it. Left
alone, they tend to:

- start coding before anyone defines "done";
- keep plans in chat, losing them when context compacts;
- quietly drop hard requirements and still declare victory;
- trust stale docs instead of checking code and tests;
- weaken tests to manufacture a green run;
- treat a persuasive summary as proof.

Shipyard counters each failure mode with explicit contracts, file-backed state,
and honest gates: scope changes only by explicit amendment, status claims are
verified against live code and history, and focused review lenses run before
anything ships.

## The Pipeline

```text
                  ┌──────────────────────── planning ────────────────────────┐
  rough idea ──▶  big-bang ──▶ goal-forge ──▶ goal-check ──▶ campaign ──▶ delivery
                  (options)    (GOAL.md)      (READY?)       (many goals)  (spec)
                                                                              │
                  ┌──────────────────────── delivery ────────────────────────┘
                  ▼
                slicer ──▶ factory ──▶ phase gate ──▶ polish ──▶ auditor ──▶ closeout
               (slices)   (accepts)   (pass/fail)   (per file)  (when due)  (shipped)
                  ▲                       │                        │
                  └────── rework ◀────────┴────────────────────────┘
```

| Step | Skill | Question answered | Artifact |
| --- | --- | --- | --- |
| Explore | `big-bang` | What could this become, and which direction wins? | Branch records, decision ledger, handoff |
| Define | `goal-forge` | What are we building, in what architecture, and what proves it? | `GOAL.md` |
| Check | `goal-check` | Can a cold implementer start from this goal? | Verdict (`READY`, `NOT READY`, `NEEDS FURTHER REVIEW`) in `## Status` |
| Coordinate | `campaign` | How do related goals, bugs, and tracks land as one contract? | `CAMPAIGN.md` with ordered stages |
| Specify | `delivery` | What are the units, write scopes, dependencies, and gates for one phase? | Repo-aware spec (`phase-<n>.md`) |
| Slice | `slicer` | How do we cut the spec into small, independent edits? | Slice list (`phase-<n>.slices.md`) |
| Build | `factory` | How do we implement, gate, polish, audit, and close out phase by phase? | Accepted slices, `ledger.md`, status updates |
| Polish | `polish` | Can each changed file be leaner, clearer, and better tested? | Per-file polish edits + `.polish-inspected.json` |
| Audit | `auditor` | Is the change correct, safe, integrated, and honestly evidenced? | Ranked findings (`P0`–`P2`) + verdict |

The steps are entry points, not a rigid chain — skip what you do not need.

### Artifact Layout

State lives in files (repo conventions win; each skill records the path used):

```text
docs/goals/<goal-name>/
  GOAL.md                  goal artifact (short kebab-case name, e.g. csv-export)
  ledger.md                one factory ledger per run, with per-phase checkpoints
  phase-<n>.md             delivery spec for phase n (one spec per phase)
  phase-<n>.slices.md      slice list for phase n
  repair-<n>.slices.md     slice list for a repair phase after an audit
  audit.md, audit-<n>.md   audit reports (re-audits never overwrite)
docs/campaigns/<campaign-name>/
  CAMPAIGN.md              multi-track campaign contract
  ledger.md                when factory runs the campaign
```

Ad-hoc range audits use `audits/<base>..<head>.md`. `.polish-inspected.json`
stays at the repo root. All of these are **bookkeeping files**: excluded from
slice scope and clean-tree checks, and integrated alongside the work they
document unless the repo or you say otherwise.

## Where to Start

| Situation | Start with |
| --- | --- |
| Vague idea with several directions | `big-bang` |
| One problem you need pinned down | `goal-forge` |
| An existing `GOAL.md` you want vetted before building | `goal-check` |
| Related goals, bugs, and features that must all land | `campaign` |
| One clear outcome needing a repo-aware plan | `delivery` |
| An approved plan to cut into small parallel briefs | `slicer` |
| A grounded goal or spec to build end to end | `factory` |
| A branch, diff, or commit range to verify before trusting | `auditor` |
| Working files that could be leaner, clearer, or better tested | `polish` |
| A proposed change whose blast radius you want mapped first | `consequences` |
| One small, clear change | Just make it — skip `factory` unless you want the full lifecycle |

## Workflow

Shipyard does not dictate your version control. At intake, `factory` settles
the **workflow** (how changes are isolated, made durable, and integrated) and
records it in `ledger.md`'s `## Workflow` section (including any mapping from
local terms like "task" or "story" onto slice and phase).

**Precedence:** repo instructions (`AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING`,
branch protection, existing practice) → your preference → agent choice below.

**Five workflow requirements:**

1. Accepted work is durable before anything depending on it starts.
2. Each slice's changes can be isolated for sign-off, untracked files included
   (otherwise slices run serially with recorded start/end path lists).
3. Each phase has a recorded base and reviewable change set for the phase gate.
4. Audits receive a frozen ref or range that nobody mutates during the audit.
5. Polish and housekeeping run only on accepted work with no slice in progress.

**Git safety (hard rule):** never destroy or overwrite foreign work, never
rewrite accepted, integrated, or shared history, and never force-push a shared
branch — fix forward. Planning skills only write their artifacts in place and
never create or switch branches; factory intake records them per the workflow.

**Suggested structures** (adapt as needed):

- **A. Branch per slice** *(multi-slice / multi-day work)*:
  ```text
  main
  └── <prefix>/main                         optional integration branch
      └── <prefix>/<feature>/main           feature branch; accepted slices merge here
          └── <prefix>/<feature>/<slice-id> sibling slice branch (Git forbids a/b + a/b/c)
  ```
  Sign-off diffs each slice branch against its base; acceptance merges it into
  the feature branch (new tip = `<ref>`). Disjoint slices run in parallel.
- **B. One feature branch, commit per slice** *(small / medium work)*: slices
  run serially; acceptance is the commit (`<ref>` = commit hash).
- **C. Agent does not commit** *(you integrate)*: slices run serially using
  **checkpoints** — saved tree snapshots that touch no branch, index, or working
  file:
  ```bash
  idx="$(git rev-parse --git-dir)/shipyard-index"
  rm -f "$idx" && GIT_INDEX_FILE="$idx" git add -A && GIT_INDEX_FILE="$idx" git write-tree
  ```
  Recorded as `accepted tree:<id>` (with changed-path lists kept in the ledger
  as GC fallback). Slice diffs and audits diff checkpoints directly; you commit
  whenever you like without blocking the agent.

In committing workflows, the suggested slice commit format is
`<type>(<scope>): <slice title>` with a `Slice: <id>` trailer for `git log`
resumption.

## Walkthrough

One feature moving end to end: *add per-tenant rate limiting to an HTTP API.*

1. **Explore *(optional)*:** Skip `big-bang` here because the direction is
   already clear (use it when choosing between rate limits, quotas, or billing
   tiers).
2. **Define:** `goal-forge` talks through the problem one question at a time,
   checks middleware wiring and tenant identity in live code, and writes
   `docs/goals/rate-limiting/GOAL.md` (end state, architecture direction,
   non-goals, acceptance criteria, first milestone, first edit path).
3. **Check:** `goal-check` cold-reads `GOAL.md`. Any open store or over-limit
   behavior yields `NOT READY` with exact gaps recorded in `## Status` (no
   other edits). `goal-forge` fills them and `goal-check` re-runs.
4. **Coordinate *(when needed)*:** One goal needs no campaign; if rate limiting
   had to land with quota billing and an admin UI, `campaign` would track all
   three under one completion contract.
5. **Specify:** `delivery` grounds the goal in the repo and writes
   `phase-1.md`: logical units (limiter core, middleware, config, metrics),
   write scopes, named first edits, done-when criteria, and gates.
6. **Slice:** `slicer` re-reads live code and writes `phase-1.slices.md`: a
   foundation slice for shared types/config, parallel disjoint slices for
   middleware/metrics/tests, and a final `<prefix>-tidy` slice.
7. **Build:** `factory` settles the workflow at intake and logs `Phase Base` in
   `ledger.md`. Each slice runs `implement → sign-off → accept` (new behavior
   and bug fixes prove a failing test first via `red_first: yes`). Two sign-off
   failures trigger a one-level `slicer` split; a split failure escalates. Once
   all slices (including tidy) are accepted, the phase gate runs `verification →
   poker-face → read-only review → checkpoint`. Gate blockers route to `slicer`
   rework; two failed gate cycles on one finding pause with
   `NEEDS FURTHER REVIEW` for your ruling (accept risk, amend plan, give
   direction, or stop).
8. **Polish:** On accepted work with no active slice, `polish` improves each
   changed primary file one at a time (subtractive first, tests, grounded
   comments). A bug found during polish pauses polish, makes finished polish
   durable, reopens the phase gate for a repair slice, and resumes once the
   gate passes again.
9. **Audit:** Rate limiting touches a security-sensitive surface, so `auditor`
   reviews the frozen range. `block_ship` starts a repair phase
   (`repair-<n>.slices.md`) and re-audit (`audit-2.md`); `residual` defers
   findings with owner and done-when (or runs a repair phase if fixed now).
10. **Closeout:** Factory finishes in order: all phases accepted →
    `housekeeping` if due → goal-completion audit resolved (including any
    independent-review items) → integration per workflow → `GOAL.md` `## Status`
    set to `complete <ref>` → ledger closed and bookkeeping durable.

## The Skills

### Planning

- **[`big-bang`](skills/big-bang/SKILL.md):** Expands rough ideas into named
  branches, pressure tests, research briefs, and a decision ledger without
  writing code. Hands off to `goal-forge`, `delivery`, or `factory`.
- **[`goal-forge`](skills/goal-forge/SKILL.md):** Guided conversation that
  verifies claims against code/data and locks one problem into
  `docs/goals/<goal-name>/GOAL.md` at the architecture and milestone level.
- **[`goal-check`](skills/goal-check/SKILL.md):** Stricter pre-implementation
  readiness check (great for stale pickups or second opinions). Judges without
  editing content; records `READY`, `NOT READY`, or `NEEDS FURTHER REVIEW` in
  `## Status`.
- **[`campaign`](skills/campaign/SKILL.md):** Multi-track completion contract
  and routing artifact (`CAMPAIGN.md`). Admitted scope stays mandatory until
  verified or explicitly amended; lowers stages into `delivery` or `factory`.
- **[`delivery`](skills/delivery/SKILL.md):** Compiles one bounded phase into a
  repo-aware spec (`phase-<n>.md`) with logical units, write scopes, named
  edits, gates, review lenses, and release posture (`release-now`,
  `release-prep`, `defer-release`, `not-applicable`).

### Build and Review

- **[`slicer`](skills/slicer/SKILL.md):** Re-reads live code to cut a spec into
  5–10 minute self-contained slices (`phase-<n>.slices.md`) with disjoint
  parallel write scopes, `deps`, `red_first` flags, and a final `<prefix>-tidy`
  slice. Supports `slice`, `rework`, and one-level `split` modes.
- **[`factory`](skills/factory/SKILL.md):** Owns end-to-end multi-phase
  execution: settles workflow, runs slices through sign-off (scope, fmt/lint,
  narrow tests + red-first proof, read-only `correctness`), enforces phase
  gates, routes rework/splits/pauses, runs `polish` and due audits, tracks a
  resumable `ledger.md`, and executes ordered [Closeout](skills/factory/SKILL.md#closeout).
- **[`polish`](skills/polish/SKILL.md):** Subtractive per-file improvement loop
  (`correctness → cleanliness → housekeeping → tests → docs → record`) on
  accepted work. Includes `scripts/suggest-polish-files.py` (churn ranking) and
  `scripts/polish-inspected.py` (`.polish-inspected.json` tracking).
- **[`auditor`](skills/auditor/SKILL.md):** Read-only audit of a frozen range
  when due (goal/campaign completion, release gates, risk signals, or request).
  Checks behavior, invariants, data, concurrency, interfaces, config/deps, ops,
  test integrity (including weakened tests), security, and resources; emits
  `P0`–`P2` findings and `block_ship`, `residual`, or `clean_pass`.

### Review Lenses

Focused lenses invoked at set points by `factory`, `auditor`, and `polish`, or
run standalone:

| Lens | Focus | Notes |
| --- | --- | --- |
| [`correctness`](skills/correctness/SKILL.md) | Behavioral bugs, invariant breaks, races, data loss | Go, Python, Rust, and TypeScript lenses; supports domain splits |
| [`poker-face`](skills/poker-face/SKILL.md) | Requirement completion vs original plan | Mandatory at phase gate when a goal/spec/criteria exist; `HIGH` and unapproved `MEDIUM` misses block |
| [`cleanliness`](skills/cleanliness/SKILL.md) | Behavior-preserving structure, boundaries, complexity | Runs as `<prefix>-tidy` slice; includes read-only scanner mode and Rust census script |
| [`housekeeping`](skills/housekeeping/SKILL.md) | Inflection-point maintenance: mechanical block (never tests) → test boundaries → banned-pattern ratchet | Runs between phases or before closeout audit on a clean tree; Go/Python/Rust/TS ratchet templates |
| [`consequences`](skills/consequences/SKILL.md) | Read-only forward blast-radius trace | Run before risky designs, migrations, or API/schema changes |
| [`red-green`](skills/red-green/SKILL.md) | Testability decomposition and two-wave unit coverage loops | Broad and incremental modes; ends at a clearance gate |

## Principles

- **Repo is ground truth:** code, tests, and history beat docs and summaries.
- **Scope is a contract:** admitted items stay mandatory until verified or
  explicitly amended.
- **Plans end in edits:** specs are ready when work starts at a named edit, not
  more architectural discovery.
- **Tests prove the target:** new behavior and bug fixes prove a failing test
  first; never weaken tests or gates for green.
- **Accepted work is durable:** persist each accepted slice per the workflow
  before anything depends on it.
- **Git safety:** never overwrite foreign work, rewrite accepted/shared
  history, or force-push shared branches; fix forward.
- **Artifacts over chat:** state lives in `GOAL.md`, specs, slice files, and
  `ledger.md` so work survives compaction and handoffs.
- **Uncertainty escalates:** state what could not be verified and the decision
  required rather than bluffing.
- **Subtract first:** ask what can leave before asking what to add.

## One Agent or Many

Every skill works with one agent in one repository. When your harness supports
subagents, `goal-check` and `auditor` prefer an independent reviewer, `factory`
can parallelize disjoint slices, and `correctness` can split domains.

Without subagents, work runs serially without dropping honesty:

- `auditor` reports `Evaluator mode: self-audit`, rebuilds requirements before
  reading summaries, and cannot return `clean_pass` on trust-boundary changes
  (auth, permissions, tenancy, data migration, persistence formats, money or
  destructive-data paths, or security-sensitive input) — emitting `residual`
  with a `blocking-later` independent-review item that closeout waits on unless
  you accept it by name.
- `goal-check`, `poker-face`, and `red-green` Wave 2 run a self-contained cold
  pass (`Evaluator mode: self-contained cold pass`); unavailable delegation is
  never a reason to skip `poker-face`.

## Install

### Claude Code

```text
/plugin marketplace add ianzepp/shipyard
/plugin install shipyard@shipyard
```

Invoke naturally or by name (e.g. *"use goal-forge to pin down this feature"*).

### Codex and other harnesses

Clone the repo and symlink each skill directory:

```bash
git clone https://github.com/ianzepp/shipyard ~/shipyard
for s in ~/shipyard/skills/*/; do ln -s "$s" ~/.codex/skills/; done
```

Then invoke by name (e.g. `$goal-forge` or `$factory`).

## Repository Layout

```text
skills/<name>/
  SKILL.md            name, description, and procedure
  references/         detail loaded only when needed
  scripts/            deterministic helpers (polish, cleanliness)
  agents/openai.yaml  display metadata for compatible harnesses
.claude-plugin/       Claude Code plugin and marketplace manifests
```

## License

MIT
