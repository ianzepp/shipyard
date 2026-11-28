# Shipyard

Agent skills for the engineering process: turning a rough idea into tracked
GitHub issues, repo-grounded plans, reviewed pull requests, and shipped code.

Git holds code; **GitHub issues, comments, labels, and pull requests** hold
process state. Shipyard gives your coding agent (Claude Code, Codex, Cursor, or
any harness that reads skill files) a disciplined path using the `gh` CLI:

```text
idea → explore (local) → goal issue → triage/check → campaign (epic) → plan → slice/split → PR & gate → polish → audit → ready to merge
```

Each step is a skill with one job. Enter at whatever step fits your work today.

## Why

Coding agents write code quickly and stumble on the discipline around it. Left
alone, they tend to:

- start coding before anyone defines `Done when`;
- keep plans in chat, losing them when context compacts;
- quietly drop hard requirements and claim `Fixes #n` anyway;
- trust stale issue descriptions instead of checking live `main`;
- weaken tests to manufacture a green run;
- flood repos with process-bookkeeping markdown files or noisy comments.

Shipyard counters each failure mode with GitHub-native state, terse
air-traffic-control comments, and honest gates: scope changes only via explicit
`**Ruling:**` comments, every `Done when` item requires executed evidence, and
focused review lenses run before and after merge.

## The Pipeline

```text
                  ┌──────────────────────── planning ────────────────────────┐
  rough idea ──▶  big-bang ──▶ goal-forge ──▶ goal-check ──▶ campaign ──▶ delivery
                  (local)      (Issue #n)     (triage/check) (epic issue) (plan + review)
                                                                              │
                  ┌──────────────────────── delivery ────────────────────────┘
                  ▼
                slicer ──▶ factory ──▶ PR gate ──▶ polish ──▶ auditor ──▶ ready / merged
               (split /    (branch +   (CI + PF    (per file) (pre-merge /  (post-merge
                slices)     commits)   + review)               post-merge)   audit)
                  ▲                       │                        │
                  └────── rework ◀────────┴────────────────────────┘
```

| Step | Skill | Question answered | GitHub / Repo output |
| --- | --- | --- | --- |
| Explore | `big-bang` | What could this become, and which direction wins? | Local scratch docs + handoff (keeps discarded ideation off GitHub) |
| Define | `goal-forge` | What are we building, in what architecture, and what proves it? | Grounded GitHub issue (`#<n>`) |
| Check / Triage | `goal-check` | Is this issue current, valid, and ready for planning or building? | Terse verdict comment + appropriate label (or park/close) |
| Coordinate | `campaign` | How do related goals, bugs, and tracks land as one contract? | Epic tracking issue linking ordered child issues |
| Plan | `delivery` | How exactly should this issue be built and verified? | Terse plan comment (`Read at <sha>`) + cold plan review |
| Slice / Split | `slicer` | Should this split into child issues, or how do commits order inside 1 PR? | Ordered child issues (`Part of #<n>`) or terse PR slice plan |
| Build | `factory` | How do we implement, gate, polish, and close out one issue? | Branch, commits, PR (`Fixes`/`Refs` + `Done when`), ready for review |
| Polish | `polish` | Can each changed file be leaner, clearer, and better tested? | Separate per-file polish commits (`Polish-Primary:` trailer) |
| Audit | `auditor` | Is the PR (or merged code on `main`) correct, safe, and honestly evidenced? | Pre-merge `COMMENT` review (`P0`–`P2`) or post-merge triage issues + audited label |

The steps are entry points, not a rigid chain — skip what you do not need.

## Where to Start

| Situation | Start with |
| --- | --- |
| Vague idea with several directions | `big-bang` |
| One problem you need pinned down | `goal-forge` |
| An existing or stale issue to triage/vet before building | `goal-check` |
| Related goals, bugs, and features that must all land | `campaign` |
| A clear issue needing a repo-aware implementation plan | `delivery` |
| An oversized issue to split, or a PR to cut into commits | `slicer` |
| A grounded issue to take through branch, PR, gate, and polish | `factory` |
| A PR, merged PR, or commit range to verify independently | `auditor` |
| Working files that could be leaner, clearer, or better tested | `polish` |
| A proposed issue/PR/migration whose blast radius you want mapped first | `consequences` |
| One small, clear change | Just open a PR — skip `factory` unless you want the full lifecycle |

## GitHub Workflow

Shipyard works with **coarse granularity** and **zero repo bookkeeping files**:

- **Granularity:** 1 goal = 1 GitHub issue; 1 phase = 1 PR (oversized issues
  split into ordered child issues with `blocked-by` edges, 1 PR each); slices
  land as ordered commits on the PR branch.
- **Adaptive labels:** agents inspect `AGENTS.md` / `CLAUDE.md` and
  `gh label list` and apply the repo's appropriate labels for each state
  (triage, planning, ready, parked, epic, audited, deferred) rather than
  imposing a fixed taxonomy. Agents mutate labels directly by default, and defer
  label transitions when repo rules state a reconciler or CI owns them.
- **Assignee = human lock:** never take over an issue assigned to a human.
  Parking assigns the human owner and applies the repo's parked/needs-review
  label; unassigning and relabeling hands it back.
- **Terse comments:** air-traffic-control style — fields and one-line bullets,
  no prose essays. Progress updates edit one comment (`<!-- agent-status -->`);
  clean post-merge audits post zero comments.
- **`**Ruling:**` comments:** human decisions posted starting with
  `**Ruling:**` supersede conflicting prose in the issue body or earlier plans.
- **Honest partial PRs:** every PR carries the verbatim `Done when` checklist
  with executed one-line evidence per item. Use `Fixes #<n>` only when all
  items are met; use `Refs #<n>` for cohesive partial progress so the issue
  stays open for the next PR.
- **Merge authority & git safety:** `factory` stops at a **green,
  ready-for-review PR** by default (merging only when repo policy or you
  authorize it). Never overwrite foreign work, and never rebase or force-push a
  shared or reviewed PR branch — merge base or fix forward.

## Walkthrough

One feature moving end to end: *add per-tenant rate limiting to an HTTP API.*

1. **Explore *(optional)*:** Skip `big-bang` because the direction is clear
   (use it in local scratch docs if weighing rate limits vs quotas vs billing).
2. **Define:** `goal-forge` talks through the problem, verifies middleware and
   tenant identity in live code, and files Issue `#42` (problem, architecture
   direction, non-goals, `Done when` checklist, validation, stop conditions).
3. **Check:** `goal-check` cold-reads `#42` against `main` and open issues. If
   store choice is still open, it posts a short verdict comment naming the gap
   and routes it for clarification or planning.
4. **Plan:** `delivery` reads `#42` at `main` and posts a terse ≤ 500-word
   implementation plan comment (`Read at <sha>`), followed by a cold plan
   review (`clear` → ready; `split` → ordered child issues + epic parent;
   `needs-operator` → parked + assigned to you).
5. **Slice & Build:** `factory` cuts the plan into ordered slices (shared types
   → limiter/middleware/metrics → tidy commit), branches `agent/issue-42`, and
   commits each slice after sign-off (new behavior proves a failing test first
   via `red_first: yes`).
6. **PR & Gate:** `factory` pushes the branch and opens PR `#43` with `Fixes
   #42` and executed evidence for every `Done when` item. Once CI is green,
   `poker-face` verifies `#42` + any `**Ruling:**` + the approved plan against
   the diff, and read-only review checks correctness and test integrity
   (tallying any deleted/weakened tests). Blockers become rework commits on
   `#43`; two failed cycles on one finding park `#42` for your ruling.
7. **Polish:** With the PR gate green, `polish` improves changed primary source
   files in separate commits (`Polish-Primary:` trailer). Any bug found pauses
   polish, lands as a repair commit, and reruns the affected gate checks.
8. **Audit & Closeout:** Rate limiting touches a security-sensitive surface, so
   `auditor` reviews `#43` pinned to `base..head` (posting a `COMMENT` review).
   Deferred `P2` items are filed as sanitized follow-up issues, release posture
   is noted, and `#43` is marked **ready for review**. After merge, post-merge
   `auditor` checks `#43` against live `main` for cross-PR bugs and applies the
   repo's audited label.

## The Skills

### Planning

- **[`big-bang`](skills/big-bang/SKILL.md):** Expands rough ideas into local
  branch records, pressure tests, and research briefs without cluttering GitHub
  issues or writing code. Promotes winners to `goal-forge` or `campaign`.
- **[`goal-forge`](skills/goal-forge/SKILL.md):** Guided conversation grounded
  in live code that files or refines one GitHub goal issue (`#<n>`).
- **[`goal-check`](skills/goal-check/SKILL.md):** Read-only triage, readiness
  check, and stale/parked-issue review against live `main`, git history, and
  open issues; posts a terse verdict comment and routes labels.
- **[`campaign`](skills/campaign/SKILL.md):** Epic/tracking issue coordinating
  ordered child issues. Scope stays mandatory until every child lands with
  verified evidence or is amended via `**Ruling:**`.
- **[`delivery`](skills/delivery/SKILL.md):** Read-only planning pass that
  posts a terse implementation plan comment (`Read at <sha>`) and runs a cold
  plan review (`clear`, `blocking`, `split`, `needs-operator`).

### Build and Review

- **[`slicer`](skills/slicer/SKILL.md):** Splits oversized issues into ≤ 6
  ordered child issues (`Part of #<n>`, `blocked-by`), cuts one PR into ordered
  commit slices + tidy commit, and cuts rework from blocking PR reviews or CI.
- **[`factory`](skills/factory/SKILL.md):** Runs one issue end to end: intake →
  plan/slice → branch & signed-off commits → PR (`Fixes`/`Refs` + `Done when`)
  → PR gate → polish → due audit → ready for review (merging only when
  authorized).
- **[`polish`](skills/polish/SKILL.md):** Subtractive per-file improvement loop
  in separate commits (`Polish-Primary:` trailer). Includes
  `scripts/suggest-polish-files.py` for churn-based candidate ranking.
- **[`auditor`](skills/auditor/SKILL.md):** Read-only audit in two modes:
  pre-merge PR audit (pinned `base..head`, anti-thrash across review rounds,
  test-weakening tally, `COMMENT` review) and post-merge holistic `main` audit
  (zero nits, sanitized triage issues for real bugs, audited label).

### Review Lenses

| Lens | Focus | Notes |
| --- | --- | --- |
| [`correctness`](skills/correctness/SKILL.md) | Behavioral bugs, invariant breaks, races, data loss | Go, Python, Rust, TypeScript checklists; supports domain splits |
| [`poker-face`](skills/poker-face/SKILL.md) | Requirement truth vs issue, `**Ruling:**`, and approved plan | Mandatory at PR gate; enforces `Fixes` vs `Refs` `Done when` honesty |
| [`cleanliness`](skills/cleanliness/SKILL.md) | Behavior-preserving structure, boundaries, complexity | Runs as PR tidy commit; scanner mode files deduped `[CLEAN][<area>]` issues; includes Rust census script |
| [`housekeeping`](skills/housekeeping/SKILL.md) | Inflection-point maintenance: mechanical block (never tests) → test boundaries → banned-pattern ratchet | Dedicated maintenance PR on a clean tree; Go/Python/Rust/TS ratchet templates |
| [`consequences`](skills/consequences/SKILL.md) | Read-only forward blast-radius trace | Inspects an issue/PR/proposal and posts a concise impact trace |
| [`red-green`](skills/red-green/SKILL.md) | Testability decomposition and two-wave unit coverage loops | Broad and incremental modes; ends at a clearance gate |

## Principles

- **Repo is ground truth:** live code, tests, and history beat issue prose and
  PR summaries.
- **Git holds code; GitHub holds state:** no repo-tracked `ledger.md` or
  process markdown clutter.
- **Scope is a contract:** every `Done when` item stays mandatory until met
  with executed evidence or amended by a `**Ruling:**` comment.
- **Honest partials beat false claims:** use `Refs #n` for partial progress;
  reserve `Fixes #n` for full verified completion.
- **Tests prove the target:** new behavior and bug fixes prove a failing test
  first; never weaken or delete tests without justification.
- **Terse comments:** air-traffic-control strips over prose essays; zero
  comments on clean post-merge audits.
- **Git safety:** never overwrite foreign work or rebase/force-push reviewed PR
  branches; fix forward.
- **Uncertainty parks cleanly:** assign the human owner with ≤ 3 concrete
  options rather than bluffing.
- **Subtract first:** ask what can leave before asking what to add.

## One Agent or Many

Every skill works with one agent and `gh`. With subagents, `goal-check`,
`delivery` plan review, `poker-face`, and `auditor` prefer an independent
reviewer, `factory` can parallelize disjoint slices in separate worktrees, and
`correctness` can split domains.

Without subagents (or under a single GitHub account where GitHub rejects
`--approve` / `--request-changes` on your own PR):

- `auditor` posts a `COMMENT` review reporting `Evaluator mode: self-audit`,
  rebuilds requirements before reading PR summaries, and caps trust-boundary
  changes (auth, permissions, tenancy, data migration, persistence formats,
  money/destructive-data paths, security-sensitive input) at `residual` with an
  `"independent review required"` item until another reviewer signs off or you
  post a `**Ruling:**`.
- `goal-check`, `delivery` plan review, `poker-face`, and `red-green` Wave 2
  run a self-contained cold pass (`Evaluator mode: self-contained cold pass`).

## Prerequisites & Install

Requires the GitHub CLI (`gh auth status`) configured for the target repository.

### Claude Code

```text
/plugin marketplace add ianzepp/shipyard
/plugin install shipyard@shipyard
```

Invoke naturally or by name (e.g. *"use goal-forge to file an issue for this
feature"*).

### Codex and other harnesses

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
