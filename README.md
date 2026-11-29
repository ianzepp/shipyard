<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/shipyard-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="assets/shipyard-light.svg" />
  <img alt="Shipyard — Engineering Pipeline Skills" src="assets/shipyard-light.svg" width="380" />
</picture>

<p><strong>GitHub-native agent skills for turning rough ideas into grounded issues, reviewed pull requests, and shipped code.</strong></p>

<p>
  <a href="https://github.com/ianzepp/shipyard/commits/main"><img alt="Last Commit" src="https://img.shields.io/github/last-commit/ianzepp/shipyard?style=flat-square&color=0284c7" /></a>
  <a href="#install"><img alt="Claude Code & Codex" src="https://img.shields.io/badge/harnesses-Claude%20Code%20%7C%20Codex%20%7C%20Cursor-334155?style=flat-square" /></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/github/license/ianzepp/shipyard?style=flat-square&color=0f172a" /></a>
</p>

<p>
  <a href="#the-pipeline">Pipeline</a> ·
  <a href="#where-to-start">Where to Start</a> ·
  <a href="#install">Install</a> ·
  <a href="#skill-catalog">Skill Catalog</a> ·
  <a href="#github-workflow">GitHub Workflow</a>
</p>

</div>

---

Git holds code; **GitHub issues, comments, labels, and pull requests** hold
process state. Shipyard gives coding agents a disciplined, `gh`-driven path from
exploration to merged code — with zero repo bookkeeping clutter.

```mermaid
flowchart LR
    subgraph Planning
        BB["big-bang<br/>(local explore)"] --> GF["goal-forge<br/>(Issue #n)"]
        GF --> GC["goal-check<br/>(triage)"]
        GC --> CM["campaign<br/>(epic)"]
        CM --> DL["delivery<br/>(plan + review)"]
    end
    subgraph Delivery
        DL --> SL["slicer<br/>(split / commits)"]
        SL --> FC["factory<br/>(branch + PR)"]
        FC --> GT["PR Gate<br/>(CI + poker-face)"]
        GT --> PL["polish<br/>(per file)"]
        PL --> AU["auditor<br/>(pre / post merge)"]
        GT -. "rework" .-> SL
        AU -. "rework" .-> SL
    end
```

## Why Shipyard

Coding agents write code fast and stumble on the engineering discipline around
it. Each Shipyard skill directly counters a specific failure mode:

| Agent failure mode | How Shipyard counters it |
| --- | --- |
| Starts coding before anyone defines `Done when` | `goal-forge` grounds one GitHub issue with explicit `Done when`, non-goals, and validation |
| Keeps plans in chat and loses them on compaction | `delivery` posts a terse ≤ 500-word plan comment (`Read at <sha>`) + cold review |
| Quietly drops hard requirements and claims `Fixes #n` | `poker-face` checks every `Done when` item against executed evidence; partial work uses `Refs #n` |
| Trusts stale issue descriptions over live code | `goal-check` and `auditor` treat live `main`, tests, and git history as ground truth |
| Weakens or deletes tests to manufacture a green run | `factory` proves failing tests first (`red_first: yes`); `auditor` tallies deleted/weakened tests |
| Floods repos with process markdown or prose essays | Zero repo bookkeeping files; terse air-traffic-control comments; clean post-merge audits post nothing |

## Where to Start

Every skill is an independent entry point — skip whatever you do not need.

| Situation | Start with | Output |
| --- | --- | --- |
| Vague idea with competing directions | [`big-bang`](skills/big-bang/SKILL.md) | Local scratch docs + handoff (keeps discarded ideas off GitHub) |
| One problem that needs pinning down | [`goal-forge`](skills/goal-forge/SKILL.md) | Grounded GitHub issue (`#<n>`) |
| Existing or stale issue to vet before building | [`goal-check`](skills/goal-check/SKILL.md) | Terse verdict comment + label routing (or park/close) |
| Related goals, bugs, and tracks that must land together | [`campaign`](skills/campaign/SKILL.md) | Epic tracking issue linking ordered child issues |
| Clear issue needing a repo-aware implementation plan | [`delivery`](skills/delivery/SKILL.md) | Terse plan comment (`Read at <sha>`) + cold plan review |
| Oversized issue to split, or a PR to cut into commits | [`slicer`](skills/slicer/SKILL.md) | Ordered child issues (`Part of #<n>`) or PR commit slices |
| Grounded issue to take through branch, PR, gate, and polish | [`factory`](skills/factory/SKILL.md) | Branch, signed-off commits, gated PR ready for review |
| Working files that could be leaner, clearer, or better tested | [`polish`](skills/polish/SKILL.md) | Separate per-file polish commits (`Polish-Primary:` trailer) |
| PR, merged PR, or commit range to verify independently | [`auditor`](skills/auditor/SKILL.md) | Pre-merge `COMMENT` review (`P0`–`P2`) or post-merge triage issues |
| Proposed issue, PR, or migration needing blast-radius analysis | [`consequences`](skills/consequences/SKILL.md) | Read-only forward impact trace |
| `README.md` to create, modernize, or sync after milestones | [`readme`](skills/readme/SKILL.md) | Ground-truth drift sync + modern GitHub GFM design |
| One small, obvious change | Just open a PR | Skip `factory` unless you want the full lifecycle |

## Install

> [!IMPORTANT]
> Shipyard drives process state through the GitHub CLI. Confirm `gh auth status`
> is authenticated for your target repository before invoking GitHub-backed
> skills.

### Claude Code

```text
/plugin marketplace add ianzepp/shipyard
/plugin install shipyard@shipyard
```

Invoke naturally or by name (for example: *"use goal-forge to file an issue for
per-tenant rate limiting"*).

<details>
<summary>Codex, Cursor, and other skill-reading harnesses</summary>

Clone the repository and symlink the `skills/*/` folders into your harness's
skills directory (example for Codex):

```bash
git clone https://github.com/ianzepp/shipyard ~/shipyard
for s in ~/shipyard/skills/*/; do ln -s "$s" ~/.codex/skills/; done
```

Then invoke skills by name (for example, `$goal-forge`, `$factory`, or
`$readme`).

</details>

## The Pipeline

| Stage | Skill | Question answered |
| --- | --- | --- |
| Explore | [`big-bang`](skills/big-bang/SKILL.md) | What could this become, and which direction wins? |
| Define | [`goal-forge`](skills/goal-forge/SKILL.md) | What are we building, in what architecture, and what proves it? |
| Check / Triage | [`goal-check`](skills/goal-check/SKILL.md) | Is this issue current, valid, and ready for planning or building? |
| Coordinate | [`campaign`](skills/campaign/SKILL.md) | How do related goals, bugs, and tracks land as one contract? |
| Plan | [`delivery`](skills/delivery/SKILL.md) | How exactly should this issue be built and verified? |
| Slice / Split | [`slicer`](skills/slicer/SKILL.md) | Should this split into child issues, or how do commits order inside one PR? |
| Build | [`factory`](skills/factory/SKILL.md) | How do we implement, gate, polish, and close out one issue? |
| Polish | [`polish`](skills/polish/SKILL.md) | Can each changed file be leaner, clearer, and better tested? |
| Audit | [`auditor`](skills/auditor/SKILL.md) | Is the PR (or merged code on `main`) correct, safe, and honestly evidenced? |

<details>
<summary>End-to-end walkthrough: adding per-tenant rate limiting to an HTTP API</summary>

1. **Explore *(optional)*:** Skip `big-bang` because the direction is clear
   (use it in local scratch docs when weighing rate limits vs quotas vs billing).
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
6. **PR & Gate:** `factory` pushes the branch and opens PR `#43` with
   `Fixes #42` and executed evidence for every `Done when` item. Once CI is
   green, `poker-face` verifies `#42` + any `**Ruling:**` + the approved plan
   against the diff, and read-only review checks correctness and test integrity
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

</details>

## Skill Catalog

### Planning

| Skill | Purpose |
| --- | --- |
| [`big-bang`](skills/big-bang/SKILL.md) | Expands rough ideas into local branch records, pressure tests, and research briefs without cluttering GitHub; promotes winners to `goal-forge` or `campaign` |
| [`goal-forge`](skills/goal-forge/SKILL.md) | Guided conversation grounded in live code that files or refines one GitHub goal issue (`#<n>`) |
| [`goal-check`](skills/goal-check/SKILL.md) | Read-only triage, readiness check, and stale/parked-issue review against live `main`, git history, and open issues |
| [`campaign`](skills/campaign/SKILL.md) | Epic/tracking issue coordinating ordered child issues until every child lands with verified evidence or `**Ruling:**` |
| [`delivery`](skills/delivery/SKILL.md) | Read-only planning pass posting a terse implementation plan comment (`Read at <sha>`) + cold plan review |

### Build & Review

| Skill | Purpose |
| --- | --- |
| [`slicer`](skills/slicer/SKILL.md) | Splits oversized issues into ≤ 6 ordered child issues (`Part of #<n>`, `blocked-by`), cuts one PR into ordered commit slices, or cuts rework slices |
| [`factory`](skills/factory/SKILL.md) | Runs one issue end to end: intake → plan/slice → branch & signed-off commits → PR → gate → polish → due audit → ready for review |
| [`polish`](skills/polish/SKILL.md) | Subtractive per-file improvement loop in separate commits (`Polish-Primary:` trailer); includes `scripts/suggest-polish-files.py` |
| [`auditor`](skills/auditor/SKILL.md) | Read-only pre-merge PR audit (pinned `base..head`, anti-thrash, test-weakening tally) and post-merge holistic `main` audit |

### Review Lenses & Utilities

| Skill | Focus | Notes |
| --- | --- | --- |
| [`correctness`](skills/correctness/SKILL.md) | Behavioral bugs, invariant breaks, races, data loss | Go, Python, Rust, TypeScript checklists; supports domain splits |
| [`poker-face`](skills/poker-face/SKILL.md) | Requirement truth vs issue, `**Ruling:**`, and approved plan | Mandatory at PR gate; enforces `Fixes` vs `Refs` `Done when` honesty |
| [`cleanliness`](skills/cleanliness/SKILL.md) | Behavior-preserving structure, boundaries, complexity | Runs as PR tidy commit; scanner mode files deduped `[CLEAN][<area>]` issues; includes Rust census script |
| [`housekeeping`](skills/housekeeping/SKILL.md) | Inflection-point maintenance: mechanical block → test boundaries → banned-pattern ratchet | Dedicated maintenance PR on a clean tree; Go/Python/Rust/TS ratchet templates |
| [`consequences`](skills/consequences/SKILL.md) | Read-only forward blast-radius trace | Inspects an issue/PR/proposal and posts a concise impact trace |
| [`red-green`](skills/red-green/SKILL.md) | Testability decomposition and two-wave unit coverage loops | Broad and incremental modes; ends at a clearance gate |
| [`readme`](skills/readme/SKILL.md) | Modern GitHub `README.md` design and ground-truth repo sync | Standalone utility (great before releases or after milestones); includes `scripts/readme-audit.py` |

## GitHub Workflow

Shipyard works with **coarse granularity** and **zero repo bookkeeping files**:

- **Granularity:** 1 goal = 1 GitHub issue; 1 phase = 1 PR (oversized issues
  split into ordered child issues with `blocked-by` edges, 1 PR each); slices
  land as ordered commits on the PR branch.
- **Adaptive labels:** agents inspect `AGENTS.md` / `CLAUDE.md` and
  `gh label list` and apply the repo's labels for each state (triage, planning,
  ready, parked, epic, audited, deferred) rather than imposing a fixed taxonomy.
  Agents mutate labels directly unless repo rules state a reconciler or CI owns
  transitions.
- **Assignee = human lock:** never take over an issue assigned to a human.
  Parking assigns the human owner with ≤ 3 concrete options; unassigning and
  relabeling hands it back.
- **Terse comments:** air-traffic-control strips over prose essays. Progress
  updates edit one comment (`<!-- agent-status -->`); clean post-merge audits
  post zero comments.
- **`**Ruling:**` precedence:** human decisions posted starting with
  `**Ruling:**` supersede conflicting prose in the issue body or earlier plans.
- **Honest partial PRs:** every PR carries the verbatim `Done when` checklist
  with executed one-line evidence per item. Use `Fixes #<n>` only when all
  items pass; use `Refs #<n>` for cohesive partial progress.
- **Merge authority & git safety:** `factory` stops at a **green,
  ready-for-review PR** by default (merging only when repo policy or you
  authorize it). Never overwrite foreign work or rebase/force-push reviewed PR
  branches — fix forward.

## One Agent or Many

Every skill works with a single agent and `gh`, and scales naturally when
subagents are available:

| Capability | Single Agent | With Subagents |
| --- | --- | --- |
| Plan & goal review (`goal-check`, `delivery`, `poker-face`) | Self-contained cold pass (`Evaluator mode: self-contained cold pass`) | Independent cold reviewer |
| Parallel implementation (`factory`) | Serial ordered slices on PR branch | Disjoint slices parallelized in separate worktrees |
| Correctness review (`correctness`) | Single-pass checklist review | Domain-split parallel reviewers |
| Audit (`auditor`) | `COMMENT` review reporting `Evaluator mode: self-audit` | Independent read-only auditor |

> [!NOTE]
> In single-agent / self-audit mode, `auditor` rebuilds requirements before
> reading PR summaries and caps trust-boundary changes (auth, permissions,
> tenancy, migrations, persistence formats, money/destructive paths, security
> inputs) at `residual` with an *"independent review required"* item until
> another reviewer signs off or you post a `**Ruling:**`.

<details>
<summary>Core principles & repository layout</summary>

### Principles

- **Repo is ground truth:** live code, tests, and history beat issue prose and
  PR summaries.
- **Scope is a contract:** every `Done when` item stays mandatory until met
  with executed evidence or amended by a `**Ruling:**` comment.
- **Tests prove the target:** new behavior and bug fixes prove a failing test
  first; never weaken or delete tests without justification.
- **Subtract first:** ask what can leave before asking what to add.

### Repository Layout

```text
skills/<name>/
  SKILL.md            name, description, and procedure
  references/         detail loaded only when needed
  scripts/            deterministic helpers (polish, cleanliness, readme)
  agents/openai.yaml  display metadata for compatible harnesses
assets/               dark/light theme-aware SVG graphics
.claude-plugin/       Claude Code plugin and marketplace manifests
```

</details>

## License

[MIT](LICENSE)
