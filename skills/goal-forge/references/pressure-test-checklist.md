# Pressure Test Checklist

Use during `goal-forge` step 4. Answer from code and data before asking the
user.

- **Design tree:** for each branch — what decision is needed, what earlier
  decision it depends on, how A vs B changes the design, what code/schema/data
  evidence answers it, and what still requires user preference or authorization.
  Do not branch downstream of a vague parent decision.
- **Problem:** actual problem vs user/operator pain; whether the requested
  solution is only one option; what would make the work unnecessary.
- **Scope:** first phase contents, explicit non-goals, tempting adjacent work
  to defer, existing behavior that must stay unchanged.
- **Data and truth:** authoritative source (DB, API, event stream, format,
  generated client); doc/PRD claims contradicting code; real examples/logs;
  unverified assumptions; every major claim tied to an artifact, command, query,
  or explicit user statement.
- **Agent execution:** can an implementer start without rereading the whole
  repo; exact paths/commands; objective acceptance criteria; clear stop
  conditions; validation proves the user-facing flow, not only a unit seam.
- **Risk and exit:** whether a kill switch, flag, rollback, removal plan,
  opt-out, or monitoring threshold is needed, worth its complexity, and
  approved; destructive actions, credentials, and production writes gated.
- **Release posture:** user-visible/contract/schema/migration/package impact;
  current release convention and last version; whether milestone 1 ends with
  `release-now`, `release-prep`, `defer-release`, or `not-applicable`; external
  publication/deployment gated separately.
- **Completion:** clear stop signal; resistant to scope creep; impossible to
  declare victory while the user cannot test the result; single largest
  remaining ambiguity named.
