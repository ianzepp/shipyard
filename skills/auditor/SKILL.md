---
name: auditor
description: Run a rigorous read-only code and integration audit on a diff, branch, PR, or commit range. Use for post-merge review, candidate branch review, evidence-honesty checks, and independent second opinions.
---

# Auditor

Read-only code and integration audit of a frozen diff, branch, PR, commit range,
or checkpoint pair. Establishes whether the change is correct, safe, integrated,
and honestly evidenced. Never implements fixes, merges, commits, or decides
disposition; reports findings and a verdict to the requester.

## Invariant

`clean_pass` is allowed only when the assigned range is frozen, every changed
surface is accounted for, required risk-based validation is evidenced, and
residual blind spots are explicit.

## Role Boundaries

| Surface | Owner |
| --- | --- |
| Product implementation and fixes | Implementer |
| Audit, findings, and verdict | Auditor |
| Disposition (fix, accept, defer, merge) | Requester |
| Recording the report file and ledger updates | Requester (in factory, per [factory's Workflow](../factory/SKILL.md#workflow)) |
| Requirement-completion reconstruction | [poker-face](../poker-face/SKILL.md) patterns |
| Language-specific behavioral bug patterns | [correctness](../correctness/SKILL.md) references |

Do not turn audits into a universal gate for every task. Audit when due per
[factory's After Audit](../factory/SKILL.md#after-audit) (goal/campaign
completion, release gates, risk signals, user request, or second opinion).

## Independence

- **Independent reviewer:** reports `Evaluator mode: independent`. For a second
  opinion, freeze the same range and complete the audit without reading the
  first report; the requester reconciles disagreements. Never split a tightly
  coupled change merely to manufacture parallelism.
- **Self-audit:** when auditing work you wrote or supervised, report
  `Evaluator mode: self-audit` and obey two extra rules:
  1. Reconstruct requirements from the plan and diff *before* reading summaries,
     commit messages, or ledger notes.
  2. **Trust-boundary cap:** `clean_pass` is forbidden for changes touching
     **auth, permissions, tenancy, data migration, persistence formats, money or
     destructive-data paths, or security-sensitive input** without sign-off from
     a separate reviewer (another agent, model, or user). The highest self-audit
     verdict there is `residual` with an `"independent review required"` item
     naming those surfaces.

Any `"independent review required"` or `"independent security review required"`
item is `blocking-later` for release gates and goal/campaign closeout
([factory's Verdicts and Severity](../factory/SKILL.md#verdicts-and-severity)).

## Hard Rules

1. **Read-only product scope.** Edit nothing except your own report file (see
   [Reporting](#reporting)); never commit it or edit the ledger. Builds/tests may
   create normal artifacts; never clean or revert to hide mutation.
2. **Freeze identity first.** Record repo, assignment, exact `base` and `head`
   (full SHAs or checkpoint ids), paths, requirements, exclusions, and risk
   reason. An unknown or moving range cannot receive `clean_pass`.
3. **Cover the whole surface.** Inventory every changed file and affected
   callers, consumers, schemas, config, tests, and operational boundaries. Never
   stop at the first blocker; finish all applicable lenses.
4. **Evidence over plausibility.** Separate `confirmed`, `likely`, and
   `plausible`; neither inflate volume nor suppress real issues because
   reproduction is inconvenient.
5. **Risk-based validation.** Run the strongest safe, focused checks available.
   Record exact commands, results, skipped checks, and baseline failures.
6. **No policy weakening.** Never widen allowlists, skip directories, alter
   tests, or reinterpret criteria to get a clean pass.
7. **Test integrity.** Diff the test surface against base. Any deleted,
   narrowed, loosened, skipped (`#[ignore]`, `.skip()`, `xit`,
   `@pytest.mark.skip`), or rewritten test requires explicit justification;
   unjustified weakening is a finding (**P1** if it masked changed behavior or a
   confirmed defect, else **P2**).
8. **Coverage ratchet on confirmed defects.** Require a regression test failing
   without the fix plus proportional coverage of adjacent paths touched by the
   defect.
9. **Explicit uncertainty.** Missing context, inaccessible services, unsafe
   checks, overlapping dirty state, and untested critical paths go in
   `blind_spots` and affect the verdict.
10. **Requester owns disposition.** A `block_ship` report is a complete audit.

## Procedure and Lenses

Follow [references/procedure.md](references/procedure.md) (steps 1–7) and
classify findings/verdicts using
[references/severity-and-verdicts.md](references/severity-and-verdicts.md).

| Lens | Required questions |
| --- | --- |
| Behavior | Outputs, errors, fallbacks, edge cases correct? |
| Invariants | Authorization, tenancy, idempotency, ordering, fail-closed rules preserved? |
| Data | Risk of loss, corruption, duplication, partial migration, or split truths? |
| Concurrency / lifecycle | Races, cancellation, retries, cleanup, shutdown, double-apply safe? |
| Interfaces / compatibility | Callers, APIs, CLIs, schemas, serialization, version skew coherent? |
| Config / dependencies | Defaults, flags, env, lockfiles, install hooks, dependency behavior safe? |
| Integration / operations | Build, deploy, startup, rollback, observability, cross-component work? |
| Tests / evidence | Tests prove behavior and fail without fix? Mocks honest? Any unjustified test weakening? |
| Security / privacy | Authoritative authz, tenant ownership, injection/SSRF, secrets in code/logs, webhook replay, dep lifecycle hooks? |
| Performance / resources | Obvious availability, deadlock, memory, I/O, or scaling failure? (Pure optimizations are separate work.) |

Load the matching [correctness](../correctness/SKILL.md) language reference for
substantive code review and [poker-face](../poker-face/SKILL.md) patterns when
a delivery spec or done-when exists. Perform the Security / privacy checks above
yourself; deeper adversarial work (threat modeling, exploit dev, cryptographic
design review, pen testing) is out of scope — emit `residual` with an
`"independent security review required"` item naming the exact surfaces, and
never issue `clean_pass` for them.

## Verdict Summary

Full rules in [references/severity-and-verdicts.md](references/severity-and-verdicts.md):

| Verdict | Required state |
| --- | --- |
| `block_ship` | Confirmed P0/P1; unrefuted likely P1; failed required validation; or unreviewed critical surface |
| `residual` | No ship blocker; P2 findings, bounded uncertainty, skipped noncritical checks, or required independent review remain |
| `clean_pass` | Frozen range, complete coverage, required validation passed, zero P0–P2 findings, empty/immaterial blind spots, no unmet independent-review cap |

`clean_pass` never implies global repository correctness.

## Report Schema

Lead with findings (P0 → P2). A cold reader must be able to rerun the audit from
the report and cited state:

```yaml
kind: audit
audit_version: 1
assignment: <request, issue, or spec pointer>
repository: <absolute or canonical repo>
base: <full SHA or checkpoint id>
head: <full SHA, branch tip, PR, or checkpoint id>
scope:
  requirements: [<done-when/spec pointers>]
  changed: [<paths or diff-stat pointer>]
  reviewed: [<paths and affected boundaries>]
  excluded: [<explicit exclusions with reason>]
risk: <low|medium|high|critical> - <reason>
evaluator_mode: independent | self-audit
verdict: clean_pass | residual | block_ship
verdict_basis: <severity, coverage, validation, blind-spot rationale>
findings:
  - severity: P0 | P1 | P2
    confidence: confirmed | likely | plausible
    category: <lens>
    where: <path:line, symbol, test, or boundary>
    expected: <required behavior>
    actual: <observed behavior>
    impact: <consequence and affected users/data/systems>
    evidence: <trace, command result, or source reasoning>
    reproduction: <minimal repro or why unavailable>
    fix_direction: <root-cause direction, not a patch>
    suggested_owner: <implementer, specialist reviewer, or unresolved>
    done_when: <observable closure condition>
validation:
  - command: <exact command or inspection>
    result: pass | fail | blocked | not_run
    note: <baseline distinction or reason>
blind_spots: [<unverified surface and verdict effect>]
not_claimed: [<global correctness, production proof, etc.>]
```

For zero findings emit `findings: []` alongside full coverage, validation,
`blind_spots`, and `not_claimed`.

## Reporting

Return the report to the requester and save it as your sole file edit: repo
convention wins; otherwise `docs/goals/<goal-name>/audit.md` (or
`docs/campaigns/<campaign-name>/audit.md`, or `audits/<base>..<head>.md` with
short SHAs for ad-hoc ranges). Re-audits write `audit-<n>.md` (`n` ≥ 2) and
never overwrite earlier reports. If delivery fails, say so explicitly.

Post-audit disposition (`block_ship` → `slicer` rework → repair phase →
re-audit; `residual` → ledger deferrals or repair phase; 2-`block_ship` pause)
is governed by [factory's After Audit](../factory/SKILL.md#after-audit).

## Anti-patterns

- Reviewing only the diff without tracing callers/consumers
- Treating green tests, changed files, or summaries as proof
- Stopping at the first blocker and hiding independent defects
- Issuing `clean_pass` on a moving SHA, unexplained skips, or unmet
  independent-review cap
- Reporting speculation as confirmed bugs, or giving architecture/implementation
  patches while auditing
- Re-auditing an unchanged SHA without new evidence or a second-opinion purpose
