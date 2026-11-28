# Auditor Severity and Verdicts

Severity describes consequence; confidence describes evidence. Never inflate
severity for weak evidence or downgrade it because a fix is small.

## Severity

| Level | Definition | Typical examples | Pre-merge / Post-merge disposition |
| --- | --- | --- | --- |
| **P0** | Active or immediately exploitable catastrophic failure with broad or irreversible impact | Cross-tenant disclosure, destructive migration/wipe, credential leak, systemic outage | Pre-merge: `block_ship` · Post-merge: urgent/P0 triage issue |
| **P1** | Ship-blocking correctness, security, data, availability, or contract failure under realistic conditions | Auth bypass, corruption, broken primary flow, unsafe migration, deadlock, breaking API/schema rollout, silent loss, unjustified test weakening masking changed behavior, `**Ruling:**` violation | Pre-merge: `block_ship` · Post-merge: triage issue |
| **P2** | Real bounded defect or material evidence gap not making merge unsafe under current conditions | Edge-case bug, missing noncritical negative test, bounded cleanup leak, misleading operational signal | Pre-merge: `residual` (file follow-up issue) · Post-merge: file only if substantive, zero nits |

Never report style, formatting, naming taste, speculative architecture, or
out-of-scope pre-existing debt as audit findings (route maintainability to
[cleanliness](../../cleanliness/SKILL.md)).

## Confidence

- **confirmed:** reproduced failure, failing test, deterministic trace, or
  direct invariant/`**Ruling:**` contradiction with no guard.
- **likely:** complete source/data-flow reasoning and realistic trigger where
  execution is unavailable or unsafe.
- **plausible:** credible risk with missing facts; belongs in `blind_spots`
  unless the uncertainty itself violates a required safety/evidence contract.

## Verdict Derivation (Pre-Merge)

- **`block_ship`** if any hold: confirmed P0/P1; unrefuted likely P1; required
  validation/CI fails due to the PR; critical surface unreviewed; unstable
  range on high/critical risk; core migration/auth/tenancy/money/destructive
  invariant lacks minimum evidence; unjustified P1 test weakening; or missing
  `Done when` item under `Fixes #<n>`.
- **`residual`** when no ship blocker holds and at least one remains: P2
  finding (filed as follow-up issue), skipped noncritical check, bounded blind
  spot, plausible concern, or required independent-review item (blocks
  merge/closeout until independent review or human `**Ruling:**`).
- **`clean_pass`** only when all hold: frozen `base..head`; complete assigned
  coverage including callers/tests/ops; all applicable lenses and minimum
  risk-based validation passed; zero P0–P2 findings; `blind_spots` empty or
  demonstrably immaterial; `not_claimed` explicit; and no unmet self-audit
  trust-boundary cap or critical-risk security review requirement.

## Calibration Rules

- Judge impact at the actual trust/deployment boundary under realistic
  triggers; fix size does not set severity.
- Missing tests are P1 only when a required high-risk invariant is unverified;
  routine missing regressions are P2.
- Removed or weakened tests are worse than missing tests: unjustified weakening
  is P1 when it covered changed behavior or masked a confirmed defect, else P2.
- Backward incompatibility is a defect only when a real external contract
  requires it; internal callers move to the canonical path.
- Performance defects reach P1 only on outage, deadlock, unbounded resource
  exhaustion, or explicit SLA breach.
- If severity hinges on an unknown fact, state both branches and assign the
  currently supported confidence.

## Finding Quality Gate

Every finding must specify: `severity` + `confidence`, exact `path:line` or
boundary, expected behavior + authority, observed/traced actual behavior,
concrete impact, evidence (or repro limit), root-cause `fix_direction` (no
patch), and observable `done_when`.
