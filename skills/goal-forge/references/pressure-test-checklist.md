# Pressure Test Checklist

Use during `goal-forge` step 4. Answer from live code, git history, and open
issues before asking the user.

- **Design tree:** for each branch — decision needed, parent dependency, how A
  vs B changes the design, repo/data evidence, and what requires user ruling.
  Do not branch downstream of a vague parent decision.
- **Problem:** actual problem vs symptom; whether a simpler solution exists;
  whether an open issue or recent commit already covers it.
- **Scope:** first PR/milestone boundary, explicit non-goals, tempting adjacent
  work to file separately, existing behavior that must stay intact.
- **Data and truth:** authoritative source (DB, API, schema, format); doc
  claims contradicting code; every major claim backed by a file, command,
  query, or explicit user statement.
- **Agent execution:** can a cold implementer start without rereading the whole
  repo; exact `path:line` and commands; objective `Done when` checklist; clear
  stop conditions; validation proves the real flow, not only a mock seam.
- **Risk and exit:** whether rollback, feature flag, kill switch, or migration
  order is needed and approved; destructive/production/credential actions gated.
- **Release posture:** user-visible/API/schema/package impact; canonical token
  (`release-now`, `release-prep`, `defer-release`, `not-applicable`); external
  publication/deployment gated separately.
- **Completion:** clear stop signal; resistant to scope creep; impossible to
  check off `Done when` while the user still cannot verify the result.
