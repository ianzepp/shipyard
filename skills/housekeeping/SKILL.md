---
name: housekeeping
description: "Full repository maintenance cycle at major inflection points: mechanical block (fmt, lint --fix, build/check — never tests), then test-boundary hygiene (move inline tests out of production code), then banned-pattern ratchet."
---

# Housekeeping

Full maintenance cycle for **major inflection points** (between
[factory](../factory/SKILL.md#order) phases, at [closeout](../factory/SKILL.md#closeout)
before the goal-completion audit, large multi-feature merges, or explicit user
request — not after every routine change).

**Preconditions and boundaries:**

- Run only when **no slice is in progress** on a **clean tree** (bookkeeping
  files excluded: goal, campaign, spec, slice file, ledger, audit report,
  `.polish-inspected.json`). Inside factory, default scope is paths the goal
  changed unless asked for more.
- Obey factory's [workflow](../factory/SKILL.md#workflow) and git safety rule
  (never destroy foreign work, rewrite accepted/shared history, or force-push;
  Step 1.1 uses `pull --ff-only` only when an upstream is tracked and the user
  wants it). In committing workflows, committing after each tree-changing step
  is recommended, not required.
- In-phase structural cleanup is a factory tidy slice (`cleanliness`); deeper
  per-file test/code quality is `polish`; README/doc truth passes are separate
  tasks. Never use housekeeping to sneak product refactors or clear a massive
  lint backlog.

Dependency and lockfile rules:
[references/dependency-policy.md](references/dependency-policy.md).

## Pipeline Order

Run in order. Stop on red mechanical builds — **never skip to hygiene on a red
build**, and where Step 2 applies, **never count or ratchet over unmigrated
inline tests** (they produce false production violations).

| # | Step | Action | Suggested commit *(committing workflows)* |
| --- | --- | --- | --- |
| 1 | **Mechanical block** | Refresh → orient → verify env → lint `--fix` → build/check → format → named generator → report. **Never runs tests.** | `chore: lint --fix` / `style: format` / `chore: regenerate` |
| 2 | **Test-boundary hygiene** | *(Only when repo convention is separate test files or user asks; else skip and note)* Move inline tests verbatim to dedicated test files; leave thin wiring only; verify relevant tests; add structural guard | `test: extract inline tests to dedicated files` |
| 3 | **Banned-pattern ratchet** | Run production-only hygiene ratchet; reduce violations; lower budgets (never raise) | `chore: reduce hygiene debt` / `test: add hygiene ratchet` |
| 4 | **Completion report** | Aggregate mechanical, hygiene, commits/paths, narrow test runs, and deferred items | — |

## Global Rules

- **Local commands only:** discover fmt/lint/build from manifests and short
  `AGENTS.md` notes; never mine `.github/workflows` or invent CI matrices.
- **Foreign changes / blockers:** list and stop on dirt outside freeze,
  untracked/merge/rebase state, or ambiguous/judgment fixes. Never auto-stash,
  merge, rebase, or touch external caches without asking.
- **One named root per task** in monorepos.
- **Honest skips:** no test harness → skip Steps 2–3 and state why; inline-test
  repo convention without user request → skip Step 2 and state why; never skip
  Step 1 and claim full housekeeping.

## Step 1: Mechanical Block

Literal, command-defined verify/fix/format over a **frozen scope** (`Repo
root`, `Allowed paths` or whole clean repo, optional named `Generator` script —
no test-filter field). **Step 1 never runs tests** (no full suites, no filters,
no `cargo test`/`pytest`/`go test`).

1. **1.1 Refresh:** verify `git rev-parse --show-toplevel` matches root; run
   `git status --short --branch`. Dirt outside freeze (bookkeeping excluded) →
   list and **stop**. Unapproved dirt inside freeze → **stop**. If clean and
   workflow tracks upstream and user wants refresh: `git fetch && git pull
   --ff-only` (diverge/fail → **stop**). Record starting `HEAD`.
2. **1.2 Orient:** read manifests (`Cargo.toml`, `package.json`, `go.mod`,
   `pyproject.toml`) and list the local fmt, lint `--fix`, and build/check
   commands in one short line.
3. **1.3 Verify env (compile/check only):** follow
   [dependency-policy.md](references/dependency-policy.md) clean-environment
   table (`cargo check`/`build`, lockfile-strict TS install + build, `go build`,
   standard Python sync + check/build). Never upgrade for freshness, weaken
   locks, or run tests.
4. **1.4 Lint `--fix`:** run existing linter only (`cargo clippy --fix
   --allow-dirty -- -D warnings`, project lint `--fix`, `golangci-lint run
   --fix`, `ruff check --fix .`; skip if unconfigured, never bootstrap config).
   Inspect diff; keep only mechanical edits; do not redesign APIs for remaining
   warnings.
5. **1.5 Build/check:** run repo build/check command (not tests). Red → Tiny
   Fix Rule or stop + report.
6. **1.6 Format:** `cargo fmt`, project formatter, `gofmt -w` on allowed paths,
   or `ruff format` (skip if none). Stop without committing on huge unrelated
   churn.
7. **1.7 Generated outputs:** run only if the task names a repo-native
   generator; touch only tracked outputs it owns (no surprise lockfile edits).
8. **1.8 Report:** scope, start/end `HEAD`, exact commands + pass/fail,
   commits (or changed paths), touched files, residuals, `Tests: not run`, and
   explicit `Not claimed` (product correctness, any test results, doc truth).

**Tiny Fix Rule:** allowed during Step 1 *only* when all four hold: (1) error
is inside frozen paths, (2) fix is purely mechanical (fmt artifact, missing
import named by compiler, clippy auto-fix leftover), (3) ≤ ~15 lines total,
(4) rerunning the failing build/lint command passes. Otherwise stop and report.

## Step 2: Test-Boundary Hygiene

Applies **only** when the repo's convention is separate test files (documented
or evident from layout) or the user asks. In repos using idiomatic inline tests
(e.g. Rust `#[cfg(test)] mod tests { ... }`), skip Step 2, record why, and have
Step 3 strip/exclude `#[cfg(test)]` blocks instead.

Read [references/test-boundary-hygiene.md](references/test-boundary-hygiene.md)
before moving anything:

- Move inline test bodies **verbatim** to dedicated test files (verify test
  count before == test count after); never delete tests, weaken assertions, or
  raise budgets.
- Leave thin wiring only (Rust: `#[cfg(test)] #[path = "foo_test.rs"] mod
  tests;` with no inline body).
- Run the relevant test suite after each extraction batch.
- Add or extend the structural inline-test guard so inline tests cannot return.

## Step 3: Banned-Pattern Ratchet

Skip if no practical test harness exists or the language is unsupported. Load
the matching reference: [hygiene-rs](references/hygiene-rs.md),
[hygiene-ts](references/hygiene-ts.md), [hygiene-go](references/hygiene-go.md),
[hygiene-py](references/hygiene-py.md).

- **No ratchet yet:** confirm Step 2 complete (where applicable) → initialize
  each budget constant to current production-only counts (never arbitrary zero)
  → exclude dedicated test files → include structural inline-test guard (where
  Step 2 applies) → run the new hygiene test.
- **Ratchet exists:** run it → if Step 2 applies and inline tests exist in
  production files, finish Step 2 first → reduce production violations (never
  raise a budget) → lower the budget constant to match.
- **Source file size:** flag production files ~1000+ lines only when a natural
  split helps (not test files or intentional dispatchers).

## Step 4: Completion Report

Report: Mechanical summary (1.8), Hygiene results (extractions, structural
guard, ratchet budgets before → after), Commits (count + short hashes, or
changed paths), Final build + narrow tests run, Changes by category (`format`,
`lint`, `generated`, `test-boundary`, `hygiene-ratchet`), Dependency/lockfile
notes, and Deferred follow-ups.

## Anti-Patterns

Stashing foreign changes; merging/rebasing over divergence; running Steps 2–3
on a red build; running tests in Step 1; forcing test extraction in inline-test
repos; ratcheting over unmigrated inline tests; raising budgets; deleting tests
instead of moving them; sneaking product refactors or doc rewrites into
housekeeping.
