# Loop

Detailed execution mechanics for `factory`. Canonical order, GitHub workflow
rules, severity mapping, audit triggers, and closeout live in
[factory/SKILL.md](../SKILL.md).

## Operating Model

```mermaid
flowchart TD
    I["GitHub Issue (or Epic Child)"] --> G["Intake: Verify Ready + Read Rulings & Plan"]
    G --> P{"Plan Needed?"}
    P -- "Yes" --> D["Delivery: Terse Plan Comment + Cold Plan Review"]
    D --> S{"Fits 1 PR?"}
    S -- "No" --> SP["Split Into Ordered Child Issues; Label Parent Epic"]
    S -- "Yes" --> SL
    P -- "No" --> SL["Slicer: Ordered Slice Plan on Issue / PR"]
    SL --> B["Branch + Implement Slices (Sign-Off + Commit Each)"]
    B --> T["Tidy Commit (cleanliness, no behavior change)"]
    T --> PR["Open / Update PR (Fixes or Refs + Done-When Checklist)"]
    PR --> GATE["PR Gate: CI / Verification → Poker-Face → Read-Only Review"]
    GATE --> OK{"Gate PASS?"}
    OK -- "Fail (< 2 cycles)" --> RW["Rework Commits on PR Branch"] --> PR
    OK -- "Blocked / 2 Cycles" --> PK["Park Issue: Label + Assign Human + Options Comment"]
    OK -- "Pass" --> POL["Polish Changed Primary Files (Separate Commits)"]
    POL --> AU["Pre-Merge Audit (if high-risk / release gate)"]
    AU --> CL["Closeout: File Deferrals → Ready for Review (Merge if Authorized)"]
    CL --> PM["Post-Merge Holistic Audit (when merged, label audited)"]
```

## Intake and Readiness

Before branching or editing:

1. Verify `gh auth status` and target repo remote; inspect repo instructions
   (`AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING`) and `gh label list`.
2. Read the entire issue thread (`gh issue view <n> --comments`) and any linked
   PRs or parent epic. Check the latest `**Ruling:**` comment and any approved
   implementation plan comment.
3. Confirm the issue is unassigned (or explicitly assigned to you/requested by
   the user) and grounded: clear outcome, concrete `Done when` items, no
   blocking unresolved design/product/permission questions, and not already
   landed on base. If gaps block starting, route to
   [goal-check](../../goal-check/SKILL.md) or
   [goal-forge](../../goal-forge/SKILL.md) — never invent hidden scope.
4. For an epic/campaign issue, pick the first incomplete, unblocked child issue
   (respecting explicit user priority, P0 regressions first, and `blocked-by`
   order). Batch homogeneous remaining work into one cohesive PR once the first
   pattern is proven rather than spawning micro-PRs.

## Planning and Splitting

If the issue lacks explicit implementation steps or validation:

- Run [delivery](../../delivery/SKILL.md) to post a terse implementation plan
  comment (`Read at <sha>`), followed by a cold plan review (independent
  subagent or self-contained cold pass).
- If the issue exceeds one cohesive PR (crosses unrelated subsystems/repos,
  mixes migrations/contracts/UI without one clean checkpoint, or cannot be
  reviewed honestly in one diff), split it via [slicer](../../slicer/SKILL.md)
  into ordered child issues (each 1 mergeable PR with `blocked-by` links and
  `Part of #<n>`), label the parent as an epic, and start the first unblocked
  child. Do not park merely for clerical splitting.

## Running Slices

Keep slices small and ordered inside the phase PR (commit-per-slice on
`agent/issue-<n>` or repo branch convention). Run parallel workers only on
disjoint `write_scope`s in separate worktrees/branches merged back cleanly;
otherwise run serially.

**Per-slice steps:**

1. Give the implementer the slice brief, `write_scope`, and repo instructions.
2. When `red_first: yes` (new behavior or bug fix): write the test, run it
   against unfixed code (stubbing the interface inside `write_scope` for new
   modules so it fails on behavior, not missing import), confirm it fails for
   the stated reason, and note the failing output for sign-off.
3. Implement within `write_scope`. Guard out-of-scope paths (e.g. `.github/`,
   local receipts) unless the issue names them.
4. Run **slice sign-off:**
   - Diff (including untracked files) stays inside `write_scope`.
   - Formatter, linter, and narrow build/test check pass on `write_scope`.
   - New test exists and passes (with red-first failure verified if
     `red_first: yes`), or brief justifies no test and covering tests pass.
   - Read-only `correctness` check of the slice diff finds no `CRITICAL`/`HIGH`
     (≈ `P0`/`P1`) defect.
5. On first sign-off failure, return to the implementer; on second failure (or
   if scope exceeds brief), run one-level `slicer` split (a split slice failing
   again parks/escalates).
6. Commit the accepted slice on the PR branch with a clean public commit
   message (focusing on what the change does; follow repo message rules).

After all functional slices land, run the **tidy commit**
([cleanliness](../../cleanliness/SKILL.md), behavior-preserving only) unless
the PR changes no source files.

## Verification Scoping

Use the project's plain test runner unless a measured alternative is faster with
identical results:

- **Inner loop (slice sign-off, polish):** touched package, module, or named
  test only (`cargo test -p <crate> <name>`, `go test ./pkg/...`,
  `pytest path/to/test.py::test_name`, `npm test -- path/to/file`).
- **PR gate:** every touched package (unit + integration) plus repo CI checks.
- **Release gate / audit:** full suite when risk warrants it.

A failing test in untouched code that your change cannot reach is not yours:
name it with why your change cannot reach it rather than weakening tests or
chasing unrelated baseline failures.

## PR Description and Done-When Honesty

Open or update one PR per phase/issue. Keep the description crisp:

- Summary (2–4 factual bullets of what changed).
- Verbatim `Done when` checklist from the issue (never drop, merge, or shrink
  an item), each with one-line executed command evidence (or what remains open).
  Checks not run, skipped, or failing count as open.
- Link line:
  - `Fixes #<n>` **only** when every `Done when` item is met with executed
    evidence (or repo-supported post-merge checks).
  - `Refs #<n>` when delivering an honest partial slice (builds, tests green,
    nothing half-built reachable); the issue stays open for the next PR.
- Release decision (`release-now`, `release-prep`, `defer-release`,
  `not-applicable`) and any filed follow-up issue links.

## PR Gate

Run after pushing the branch (and after required CI checks report):

1. **Verification:** confirm narrow/package tests and required CI checks pass.
2. **Poker-face:** run [poker-face](../../poker-face/SKILL.md) comparing the
   issue body, `**Ruling:**` comments, and approved plan against the PR diff
   and `Done when` checklist. Departing from an approved plan with stated code
   evidence is acceptable; silent departure blocks.
3. **Read-only review:** inspect the PR diff for behavioral correctness,
   unjustified test deletion/skipping/weakening (every deleted or loosened test
   must be counted and justified), boundary violations, and evidence honesty.
   Read earlier review rounds on the PR so rounds never thrash (do not re-block
   what an earlier round accepted or flip non-blocking to blocking without new
   code or a concrete missed fact).
4. **Post one terse gate comment** (verdict, evaluator mode, blocking items if
   any, test-change count, deferred issue links).

On `FAIL`: push rework commits on the PR branch (never rewrite reviewed
history) and rerun affected gate checks. After two failed gate cycles on the
same finding, park the issue ([Resumption and
Failure](../SKILL.md#resumption-and-failure)).

## Polish

After the PR gate passes, run [polish](../../polish/SKILL.md) over the PR's
changed primary source files (excluding generated, vendored, lock, build, cache,
fixture-only, and third-party files unless intentionally changed). Keep polish
in separate commits on the PR branch (`Polish-Primary: <path>` trailer). In
repair PRs, polish runs only if requested.

**If polish discovers a bug after the PR gate passed:**

1. Pause polish and never mix a bug fix into a polish commit.
2. Commit any finished polish edits first so they stay separate.
3. Land the bug fix as a repair commit on the PR branch (with `red_first: yes`).
4. Rerun verification (touched packages/CI) and `poker-face`/review on the
   repair commit (accepted polish commits are not re-reviewed as phase work).
5. Resume polish once green.

## Housekeeping and Release Decisions

- **Housekeeping:** run [housekeeping](../../housekeeping/SKILL.md) only in a
  dedicated maintenance PR on a clean tree between feature PRs or before a
  release — never folded into a feature PR.
- **Release posture** (note on PR before closeout):
  - `release-now` — open/run a release PR following repo conventions and
    authorization gates (never publish, deploy, or run destructive migrations
    without explicit authority);
  - `release-prep` — update version/changelog/release notes without publishing;
  - `defer-release` — note why and when to reconsider;
  - `not-applicable` — no user-visible, package, or operator release surface.

## Agent Policy

Invoking `factory` authorizes bounded subagents without re-asking; without
subagents, run serially in the parent.

- **Allowed:** read-only explorers, read-only reviewers (`poker-face`,
  `correctness`, `auditor`), and bounded slice implementers (parallel only on
  disjoint `write_scope`s in isolated worktrees/branches).
- **Parent owns:** GitHub API calls (issues, comments, labels, PRs), diff
  review, integration, CI/gate verification, and parking. Keep implementers
  focused on their slice brief without wandering the issue tracker. See
  [subagent.md](subagent.md).
