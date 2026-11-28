# Auditor Procedure

Step-by-step mechanics for a rerunnable audit. Role boundaries, independence
caps, lenses, and report schema live in [auditor/SKILL.md](../SKILL.md);
severity and verdict derivation live in
[severity-and-verdicts.md](severity-and-verdicts.md).

## 1. Freeze the Review Surface

Record before reading implementation narratives: assignment/request, repo and
checkout, full `base` SHA (or checkpoint id), `head` SHA / branch / PR (or
checkpoint id), paths and exclusions, target spec/done-when, and risk reason.

- For branches, verify the intended merge-base; for merged ranges, verify both
  endpoints exist on the expected history; for checkpoint workflows, diff the
  supplied `base` and `head` checkpoint ids and record `git status --short`.
- Goal-level audits run from phase 1 base to the integrated tip or final
  checkpoint; re-audits run from the original base to the new head/checkpoint.
- Unstable range → report ambiguity; useful findings may still be gathered, but
  `clean_pass` is barred.
- Inspect foreign working-tree changes without modifying or discarding them;
  note whether they prevent exact range reconstruction.

## 2. Assemble the Audit Packet

Build a reproducible packet (mark unavailable fields unknown; never infer
criteria from implementation when an authoritative target exists):

| Field | Evidence |
| --- | --- |
| Original target | Assignment, issue, user request, delivery spec, done-when |
| Intended behavior | Requirement checklist built *before* reading summaries/ledgers/commits |
| Non-goals | Explicit exclusions and accepted deferrals |
| Repository state | Base/head, status, commits/checkpoints, diff stat, changed paths |
| Risk profile | Auth, tenancy, persistence, money, migration, concurrency, ingress, deploy, compatibility |
| Claimed evidence | Implementer commands/results, test names, artifacts, status claims |
| Known context | Existing failures, incident/bug reports, dependent changes, rollout constraints |

For multi-requirement targets, mark each requirement `SATISFIED | PARTIAL |
MISSING | UNVERIFIED | NOT APPLICABLE` (use
[poker-face](../../poker-face/SKILL.md) for complex checklists; the auditor
still owns behavioral and integration correctness beyond the checklist).

## 3. Inventory and Map the Change

Inventory commits/checkpoints (including merges), full diff stat, all
changed/added/deleted/renamed/generated/vendored paths, lockfiles, manifests,
workflows, migrations, schemas, public APIs, fixtures, docs, and suspicious
omissions (missing tests, callers, migrations, regenerated outputs).

For each changed production symbol, trace callers and their assumptions, callees
and cross-boundary errors, state/schema/protocol/config touched, test coverage
(old defect, new behavior, negative path, rollback), and external/deployed
consumers. Keep a coverage ledger:

```text
path/symbol | lens applied | callers/consumers checked | validation | disposition
```

Every assigned changed path must end as reviewed, explicitly excluded, or a
`blind_spot`.

## 4. Review by Lens

Apply every applicable lens from `SKILL.md` plus the matching
[correctness](../../correctness/SKILL.md) language reference:

- **Behavior & errors:** success, empty, boundary, malformed, partial-failure,
  timeout, retry, cancellation; swallowed/wrapped/fallback errors; permissive
  fallbacks where fail-closed is required; numeric limits, ordering, time zones,
  encoding, parsing, defaults.
- **Invariants, authz & trust:** name each invariant first; enforce at the
  authoritative boundary (not only UI/callers); tenant/resource ownership on
  reads and writes; idempotency, replay, webhook authenticity, TOCTOU. Escalate
  deep adversarial security review via `residual` + `"independent security
  review required"`.
- **Data & migrations:** transaction boundaries, partial commits, retries,
  uniqueness, ordering; migration/runtime rollout order and rollback safety;
  dual ledgers, destructive defaults, lossy conversions, wipe-on-start.
- **Concurrency & lifecycle:** ownership across tasks/threads/callbacks/shutdown;
  lock ordering, blocking async, double-apply, cancellation, leaks, retry
  storms. Plausible races need a concrete failing interleaving or broken
  invariant.
- **Interfaces & compatibility:** producer/consumer agreement across APIs, CLIs,
  events, schemas, serialization, flags, env; internal caller updates; version
  skew across deploys. Do not demand speculative shims in clean-break projects.
- **Config, dependencies & supply chain:** secure defaults, missing/empty
  values, precedence, env drift; manifest + lockfile deltas together; flag new
  lifecycle hooks, binaries, network behavior, build scripts, or licenses
  without executing untrusted dependency code.
- **Operations & observability:** build, startup, health/readiness, deploy,
  migration/rollback order; observable failures without leaking secrets/tenant
  data; metric/log cardinality. Unit tests are not deployment proof.
- **Tests, evidence & test-surface regression:** confirm regressions fail
  without the fix; mocks must not bypass claimed boundaries; proportional
  negative/authz/migration/concurrency tests; diff test surface against base for
  removed, narrowed, loosened, skipped (`#[ignore]`, `.skip()`, `xit`,
  `@pytest.mark.skip`, feature-gated, reduced iterations, relaxed tolerances),
  or rewritten tests. *"Test was failing"* is a symptom of weakening, not a
  justification. Unjustified weakening is a finding (**P1** if it covered
  changed behavior or masked a confirmed defect; else **P2**). Confirmed defects
  require a failing-first regression plus proportional adjacent-path coverage.
- **Performance & resources:** report availability hazards (unbounded growth,
  hot-path blocking, deadlocks, retry amplification, catastrophic complexity);
  defer non-correctness optimizations.

## 5. Validate by Risk

Validation is non-editing (normal build/test caches are fine). Never run unsafe
external code, use credentials, hit production, mutate data, or cross trust
boundaries just because a command is documented.

| Risk | Minimum evidence when safe and available |
| --- | --- |
| Low | Static/diff inspection + focused existing tests |
| Medium | Focused tests + typecheck/build or boundary check |
| High | Regression + negative-path tests, affected integration suite, schema/config/deploy checks |
| Critical | High-risk evidence (never source-only `clean_pass`) + `"independent security review required"` item until external review completes |

Use repo-native commands and record exact command, cwd, env assumptions, exit
status, baseline vs introduced distinction, and any skips/blocks. Never label an
introduced failure "ambient" without proving it predates the range.

## 6. Challenge Findings

Before promoting any candidate finding:

1. State expected behavior and its authority.
2. Trace the exact path from input/state to bad outcome.
3. Search for a guard, normalization, transaction, caller constraint, or test
   that disproves it.
4. Identify affected users, data, systems, or operational conditions.
5. Assign confidence from evidence, not rhetoric.
6. Write root-cause `fix_direction` and observable `done_when` (no patch).

Continue the coverage ledger after finding a blocker. Give distinct root causes
distinct findings; consolidate multiple symptoms of one root cause. For a
second-opinion audit, complete this step before reading the first report.

## 7. Derive and Report

Derive the verdict mechanically from
[severity-and-verdicts.md](severity-and-verdicts.md) (severity/confidence,
coverage, validation, blind spots). Lead with findings (severity then
confidence), state `not_claimed` explicitly, write only your report file
(`audit.md` or `audit-<n>.md`), and return it to the requester.
