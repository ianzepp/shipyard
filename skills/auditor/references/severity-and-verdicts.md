# Auditor Severity and Verdicts

Severity describes consequence; confidence describes evidence. Never inflate
severity to compensate for weak evidence or downgrade it because a fix is small.

## Severity

| Level | Definition | Typical examples | Disposition |
| --- | --- | --- | --- |
| **P0** | Active or immediately exploitable catastrophic failure with broad or irreversible impact | Cross-tenant disclosure, destructive migration/wipe, credential compromise, systemic outage | `block_ship`; immediate escalation |
| **P1** | Ship-blocking correctness, security, data, availability, or contract failure under realistic conditions | Auth bypass, corruption, broken primary flow, unsafe migration, deadlock, breaking API/schema rollout, silent material loss | `block_ship`; repair owned by implementer/specialist |
| **P2** | Real bounded defect or material evidence gap not making merge unsafe under current conditions | Incorrect edge case, missing noncritical negative test, bounded cleanup leak, misleading signal, incomplete supporting integration | `residual`; named owner and observable done-when |

Never report style, naming preference, speculative architecture, or generic best
practice as P2 (route maintainability to
[cleanliness](../../cleanliness/SKILL.md) and pure optimizations separately).

## Confidence

- **confirmed:** reproduced failure, failing test, deterministic trace, or
  direct invariant contradiction with no guard.
- **likely:** complete source/data-flow reasoning and realistic trigger, where
  execution is unavailable or unsafe.
- **plausible:** credible risk with missing facts; belongs in `blind_spots`
  unless the uncertainty itself violates a required evidence/safety contract.
  State what fact confirms or dismisses it.

## Verdict Derivation

### `block_ship`

Required if any hold:

- confirmed P0 or P1, or likely P1 not safely disproved;
- required validation fails because of the reviewed change;
- a critical changed surface is unreviewed or unidentifiable;
- base/head identity is unstable on a high- or critical-risk audit;
- a migration, auth, tenancy, money, or destructive-data path lacks minimum
  evidence for its central invariant.

P2 findings may accompany `block_ship` but never trigger it alone.

### `residual`

Allowed only with no ship blocker and at least one of: confirmed/likely P2,
skipped noncritical check with bounded effect, bounded blind spot, accepted
follow-up, plausible concern awaiting environment/measurement, or a required
independent review item. Every residual needs an owner (or `unresolved`),
observable `done_when`, and impact note. Independent-review items are
`blocking-later` per
[factory's Verdicts and Severity](../../factory/SKILL.md#verdicts-and-severity).

### `clean_pass`

Allowed only when **all** hold:

- repo and range are frozen;
- every assigned path is reviewed or explicitly excluded, and affected
  callers/consumers/tests/ops boundaries are accounted for;
- all applicable lenses completed and minimum risk-based validation passed
  (pre-existing failures may coexist only with proof they predate the range and
  do not block validating changed behavior);
- zero P0, P1, or P2 findings;
- `blind_spots` empty or demonstrably immaterial and disclosed, and
  `not_claimed` stated;
- no unmet self-audit trust-boundary cap or critical-risk independent security
  review requirement ([auditor/SKILL.md](../SKILL.md#independence)).

## Calibration Rules

- Judge impact at the actual trust and deployment boundary under realistic
  triggers.
- Fix size does not set severity (a one-line fix can close a P1).
- Missing tests are P1 only when a required high-risk invariant is otherwise
  unverified (routine missing regression = P2).
- Removed or weakened tests are worse than missing tests: unjustified weakening
  is P1 when it covered changed behavior or masked a confirmed defect, else P2.
- Backward incompatibility is a defect only when a real contract requires it;
  internal callers move to the canonical path.
- Security findings require a concrete trust-boundary failure or escalation
  target.
- Performance findings reach P1 when they plausibly cause outage, deadlock,
  unbounded resource exhaustion, or SLA/contract breach.
- If severity hinges on an unknown fact, state both branches and assign the
  currently supported confidence.

## Finding Quality Gate

Every reported finding must specify: `severity` + `confidence`, exact
location/boundary, authoritative expected behavior, observed/traced actual
behavior, concrete impact and trigger, evidence (or reproduction limitation),
root-cause `fix_direction`, `suggested_owner`, and observable `done_when`. If
any item is unavailable, explain why — never fabricate certainty.
