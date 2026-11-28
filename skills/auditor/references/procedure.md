# Auditor Procedure

Step-by-step mechanics for pre-merge PR audits and post-merge holistic audits.
Mode rules, independence caps, anti-thrash rules, and terse output format live
in [auditor/SKILL.md](../SKILL.md); severity and verdict derivation live in
[severity-and-verdicts.md](severity-and-verdicts.md).

## 1. Freeze the Review Surface

Record before reading summaries: repo, PR `#<n>` (and linked issues via
`closingIssuesReferences` and `Refs #<n>`), exact full `base` and `head` SHAs
(or merge commit SHA for post-merge), exclusions, and risk level.

- If `gh pr diff` hits API size limits, diff via git (`HEAD^1..HEAD` on the
  PR merge commit or `git diff <base>..<head>`).
- For huge diffs (> ~6,000 lines), condense pure renames (`R100`) and non-test
  deleted files into path/line-count lists while keeping all added, modified,
  and **deleted/modified test files** in full. Strip lockfile hunks from inline
  review (still inspect manifest + lockfile delta summary).
- Unstable range → report ambiguity; `clean_pass` is barred.

## 2. Gather Issue, Ruling, Plan, and Review History

Read via `gh`:

- Full linked issue body and comments (especially any human `**Ruling:**`
  comments and any approved `delivery` plan comment).
- Earlier review rounds and inline review threads on the PR (so rounds stay
  consistent and never thrash).
- PR `Done when` checklist and CI check status (`gh pr checks`).
- In **post-merge mode**, also fetch the open-issues index (`gh issue list
  --state open`) so you never file duplicate findings.

For multi-requirement issues, check each `Done when` item (`SATISFIED |
PARTIAL | MISSING | UNVERIFIED | NOT APPLICABLE`; use
[poker-face](../../poker-face/SKILL.md) patterns). Under `Fixes #<n>`, every
item must have executed evidence; under `Refs #<n>`, partial delivery is valid
if cohesive, green, and nothing half-built is reachable.

## 3. Inventory and Map the Change

Inventory all changed/added/deleted/renamed paths, manifests, lockfiles,
workflows, migrations, schemas, public APIs, tests, and suspicious omissions
(missing callers, tests, migrations, or regenerated outputs).

For each changed production symbol, trace immediate callers, callees, state or
schema touched, and tests covering old defect / new behavior / negative path.
In **post-merge mode**, specifically inspect live `main` around the modified
files for **cross-PR interaction bugs** (sibling PRs conflicting on invariants
or missing exhaustive wiring).

## 4. Apply Lenses

Apply every applicable lens from `SKILL.md` plus the matching
[correctness](../../correctness/SKILL.md) language reference:

- **Behavior & errors:** success, empty, boundary, malformed, partial-failure,
  timeout, retry, cancellation, swallowed errors, permissive fallbacks.
- **Invariants, authz & rulings:** enforce at authoritative boundaries (not
  only callers/UI); verify compliance with every `**Ruling:**` and approved
  plan (departing with stated code evidence is fine; silent departure blocks).
- **Data & migrations:** transactions, retries, uniqueness, rollout/rollback
  order, dual ledgers, destructive defaults.
- **Concurrency & lifecycle:** lock order, blocking async, double-apply,
  cancellation, leaks; plausible races need a concrete failing interleaving.
- **Interfaces & compatibility:** producer/consumer agreement, version skew; do
  not demand speculative shims in clean-break repos.
- **Config & dependencies:** secure defaults, manifest + lockfile deltas,
  suspicious lifecycle hooks (never execute untrusted dependency code).
- **Tests & test-surface regression:** confirm regressions fail without the
  fix; verify mocks don't bypass the claimed boundary; tally every deleted,
  skipped, or weakened test and verify justification (code retired, coverage
  moved to named replacement, proven wrong old expectation, or real hardware
  gate). Unjustified weakening is **P1** (masked changed behavior / confirmed
  defect) or **P2**.
- **Security & resources:** trust boundaries, tenant ownership, injection/SSRF,
  secrets in code/logs, availability hazards (deadlocks, unbounded growth).

## 5. Validate by Risk

Non-editing checks (normal build/test caches allowed; never run unsafe code,
touch credentials/production, or mutate external state):

| Risk | Minimum evidence (local or CI) |
| --- | --- |
| Low | Static inspection + focused existing tests / green CI |
| Medium | Focused tests + typecheck/build + CI |
| High | Regression + negative-path tests, affected integration suite, schema/config checks |
| Critical | High-risk evidence (never source-only `clean_pass`) + `"independent security review required"` until external review completes |

Distinguish baseline failures from introduced failures; never call an
introduced failure "ambient" without proof.

## 6. Challenge Findings

Before promoting any finding: state expected behavior and authority, trace the
exact failing path, check for guards/normalizers that disprove it, identify
concrete impact, assign confidence from evidence, and state root-cause
`fix_direction` and observable `done_when` (no patch). Consolidate multiple
symptoms of one root cause.

## 7. Derive Verdict and Post

Derive the verdict mechanically from
[severity-and-verdicts.md](severity-and-verdicts.md):

- **Pre-merge:** post one terse `COMMENT` review (never assuming `APPROVE` /
  `REQUEST_CHANGES` works on same-account PRs) pinned to `base..head` with
  findings first, test-weakening tally, validation, and `blind_spots`.
- **Post-merge:** zero nits; if clean, apply the repo's audited label with zero
  comments. If substantive findings exist (and aren't already open issues),
  file sanitized triage issues (escape `@mentions`, replace `Fixes #n` with
  `relates to #n`, include `path:line`, repro/impact, and `### Done when`),
  post a one-line comment on the merged PR linking the filed issues, and apply
  the audited label.
