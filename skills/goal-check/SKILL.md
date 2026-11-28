---
name: goal-check
description: Triage and verify whether a GitHub issue is accurate, current, and ready for planning or implementation.
---

# Goal Check

Read-only triage, readiness check, and stale/parked-issue review for an
**existing GitHub issue** (`#<n>`). Checks the issue against live `main`, git
history, and other open issues so agents never start stale, duplicate,
already-landed, or underspecified work.

Not a post-implementation completion gate (that is
[poker-face](../poker-face/SKILL.md)). Goal-check **never edits code or the
issue body** — it posts one terse verdict comment and updates labels/assignee
per [factory's GitHub Workflow](../factory/SKILL.md#github-workflow).

## Primary Use Cases

- **Triage:** newly filed issue needing routing (`ready`, `plan`, `parked`, or
  `close`).
- **Second opinion / pre-flight check:** verify a goal drafted by another agent
  or model before building. Prefer a separate agent/model; without delegation,
  run a self-contained cold pass (`Evaluator mode: self-contained cold pass`).
- **Stale / parked pickup:** re-check an older or parked issue against current
  `main` and linked PR reviews to see if it landed, was superseded, became
  unblocked, or still needs a specific human `**Ruling:**`.

## Grounding Checks

Inspect the full issue thread (`gh issue view <n> --comments`), any linked PRs,
live `main` (`Read`/`Grep`), git history of cited paths, and open issues
(`gh issue list`) to answer these factual questions:

1. **Already landed?** (`yes` / `partly` / `no`) — cite landing commit SHAs or
   covering open issues (the current HEAD SHA alone proves nothing).
2. **Premise still valid?** — invalid if cited files/architecture/rules were
   retired or contradicted by a newer `**Ruling:**`.
3. **Duplicates or prerequisites?** — check open issues for exact duplicates or
   hard ordering prerequisites (`blocked-by #<m>`).
4. **Clear WHAT?** — concrete end state, scope, non-goals, and verifiable
   `Done when` items (no hidden chat context needed).
5. **Clear HOW?** — material architecture decisions, ownership, API/schema
   posture, and starting `path:line` settled (or explicitly deferrable without
   choosing between incompatible designs).
6. **Fits one PR?** — bounded enough for one cohesive PR, or needs splitting
   into ordered child issues.
7. **Human decision required?** — genuine product, policy, language, security,
   or permission decision only a human can rule on (never escalate doubt you
   can settle by reading the code).
8. **Priority:** flag urgent/P0 only for live regressions, broken tests/CI,
   wrong output, or work blocking many other issues.

## Routing Verdicts

Route deterministically from the verified facts above (answer what is true, not
what bucket feels convenient):

| Condition | Verdict & Action |
| --- | --- |
| Already landed on `main` (with SHAs) or entirely replaced by finer open issues | **Close (completed)** — cite SHAs or replacement issues; remove parked/ready labels |
| Premise gone / retired / contradicts ruling | **Close (not planned)** — cite evidence |
| Clear WHAT + clear HOW + fits 1 PR + no blocking human decision | **`READY`** — apply repo's ready label (add `blocked-by #<m>` note if waiting on prerequisites); unassign human if handing to agents |
| Clear WHAT, but HOW unclear OR exceeds 1 PR | **`NOT READY` (needs plan)** — apply repo's planning label so `delivery` plans or splits it; list exact gaps |
| Unclear WHAT, or requires a human `**Ruling:**` / permission / missing hardware | **`NEEDS FURTHER REVIEW` (park)** — apply repo's parked/needs-review label, assign the human owner, and state ≤3 concrete decisions with options + recommendation |

Never unpark an issue waiting on a human ruling until the human replies with a
`**Ruling:**` or clarifies the blocker. Respect the repo's label conventions
(`gh label list`) and defer label edits if a reconciler owns transitions.

## Comment Format (Air Traffic Control)

Keep the posted comment short — fields and one-line bullets, no prose essays:

```markdown
**Goal check (`<verdict>` · `<evaluator mode>` · at `<short-sha>`):** <one-line summary>
- **On main:** <no | partly (<shas>) | yes (<shas>)>
- **Blockers / duplicates:** <none | blocked-by #<m> | dup of #<m>>
- **Gaps / scope note:** <exact gaps, split hint, or "none">
- **Decision needed:** <concrete question + options + recommendation, or "none">
- **Next:** <ready for factory | route to delivery | park for @<owner> | close>
```
