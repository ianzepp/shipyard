---
name: auditor
description: Run a rigorous read-only code and integration audit on a GitHub PR, merged PR, or commit range. Supports both pre-merge PR review/audit and post-merge holistic main-branch audits.
---

# Auditor

Read-only code and integration audit of a frozen PR head SHA, merged PR, or
commit range. Establishes whether the change is correct, safe, integrated, and
honestly evidenced. Never edits source code, merges, or decides final product
disposition.

## Two Modes

| Mode | When | Output |
| --- | --- | --- |
| **Pre-merge PR audit** | High-risk PR (risk signals), release gate, candidate branch, or user request | Terse PR review (`COMMENT` review) pinned to `base..head` SHA with `block_ship`, `residual`, or `clean_pass` |
| **Post-merge holistic audit** | Recently merged PRs against live `main` (continuous or batch second opinion) | **Zero nits.** Files sanitized triage issues (`gh issue create`) for substantive findings; comments on the PR *only* when findings are filed; applies repo's audited label |

Do not turn audits into a bureaucratic gate for every trivial commit; trigger
them per [factory's After Audit](../factory/SKILL.md#after-audit).

## Invariant

`clean_pass` is allowed only when the range is frozen, every changed surface is
accounted for, required risk-based validation is evidenced, and residual blind
spots are explicit.

## Independence and GitHub Self-Review Guard

- **Independent reviewer:** reports `Evaluator mode: independent`. For a second
  opinion, audit without reading the first auditor's report.
- **Self-audit:** when auditing work you wrote or supervised, report
  `Evaluator mode: self-audit` and:
  1. Reconstruct requirements from the issue, `**Ruling:**` comments, approved
     plan, and diff *before* reading the PR author's summary.
  2. **Trust-boundary cap:** `clean_pass` is forbidden on changes touching
     **auth, permissions, tenancy, data migration, persistence formats, money
     or destructive-data paths, or security-sensitive input** without sign-off
     from a separate reviewer. Emit `residual` with an `"independent review
     required"` item naming those surfaces (blocks merge/closeout until signed
     off or explicitly accepted by a human `**Ruling:**`).
- **GitHub review action:** GitHub rejects `--approve` and `--request-changes`
  from the PR author's own account. Always post a `COMMENT` review (or
  structured PR comment) carrying the explicit verdict so single-agent and
  same-bot pipelines never fail on GitHub's self-review restriction.

## Hard Rules

1. **Strictly read-only on code.** Never edit source, tests, config, docs, or
   git history (builds/tests may produce normal artifacts).
2. **Freeze identity first.** Record repo, PR/issue numbers, exact `base` and
   `head` SHAs, exclusions, and risk level. A moving range cannot get
   `clean_pass`.
3. **Cover the whole surface.** Inventory every changed file and affected
   callers, consumers, schemas, config, tests, and ops boundaries. For huge
   diffs, you may condense pure renames (`R100`) and non-test deletions, but
   **always read deleted or weakened test files in full**. Never stop at the
   first blocker.
4. **Anti-thrash across PR review rounds:** read earlier review rounds on the
   PR. Keep prior `non-blocking` items non-blocking unless the code changed or
   you cite a concrete missed fact; never block what an earlier round accepted
   or demand the opposite of an earlier round's fix.
5. **Evidence over plausibility.** Separate `confirmed`, `likely`, and
   `plausible`; never fabricate certainty or suppress real bugs.
6. **Risk-based validation.** Run the strongest safe checks available (or cite
   CI results when strictly read-only without build tools); separate baseline
   failures from introduced failures.
7. **Test integrity (always tallied).** Count every test deleted, skipped
   (`#[ignore]`, `.skip()`, `xit`, `@pytest.mark.skip`), or weakened
   (assertions removed, tolerances widened, mocks loosened). *"Test was
   failing"* is a symptom, not a justification. Unjustified weakening is **P1**
   when it covered changed behavior or masked a confirmed defect, else **P2**.
8. **Coverage ratchet on confirmed defects:** require a failing-first
   regression test plus proportional coverage of adjacent paths.
9. **Sanitized follow-up issues:** when filing issues from post-merge audits or
   deferred residuals, grep open issues first to avoid duplicates, escape
   `@mentions` (`` `@user` ``), and replace auto-closing keywords (`Fixes #n` →
   `relates to #n`) so audit issues never accidentally ping people or close
   unrelated issues.

## Audit Lenses and Procedure

Follow [references/procedure.md](references/procedure.md) and classify findings
using [references/severity-and-verdicts.md](references/severity-and-verdicts.md):

| Lens | Core check |
| --- | --- |
| Behavior | Outputs, errors, fallbacks, edge cases, half-built reachable paths |
| Invariants | Authz, tenancy, idempotency, ordering, fail-closed rules, `**Ruling:**` compliance |
| Data | Loss, corruption, duplication, partial migrations, split truths |
| Concurrency / lifecycle | Races, cancellation, retries, cleanup, shutdown, double-apply |
| Interfaces / compatibility | Callers, APIs, CLIs, schemas, serialization, cross-PR interactions on `main` |
| Config / dependencies | Defaults, flags, env, lockfiles, install hooks |
| Integration / operations | Build, deploy, startup, rollback, observability |
| Tests / evidence | `Done when` evidence ran, honest mocks, test-weakening tally |
| Security / privacy | Authoritative authz, tenant ownership, injection/SSRF, secrets, webhook replay, dep hooks (escalate deep pen-test/crypto review as `residual` + `"independent security review required"`) |
| Performance / resources | Availability hazards (deadlocks, unbounded growth, blocking hot paths); defer pure optimizations |

Load the matching [correctness](../correctness/SKILL.md) language lens and
[poker-face](../poker-face/SKILL.md) patterns when reviewing linked issues.

## Terse PR Review Format (Air Traffic Control)

Keep the posted PR review/comment compact — no essays, lead with verdict and
highest-severity findings:

```markdown
**Audit (`<block_ship | residual | clean_pass>` · `<independent | self-audit>` · `<base>..<head>`):** <1–2 line summary; test changes: N deleted, M skipped, K weakened>

### Findings
- **[P1 · confirmed]** `path:line` — <what is wrong & impact>. **Fix direction:** <root cause>. **Done when:** <observable closure>.

### Validation & Blind Spots
- **Validation:** `<command / CI>` → <pass | fail | not_run>
- **Blind spots / not claimed:** <concise list, or "none">
```

For post-merge holistic audits: **do not comment on clean PRs** — just apply
the repo's audited label. When filing substantive findings (cap at highest
impact, e.g. ≤ 4 per PR), post one one-line comment on the merged PR linking
the filed issue numbers (`#<a1>, #<a2>`) and apply the audited label.
