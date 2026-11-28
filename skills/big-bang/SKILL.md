---
name: big-bang
description: Expand a rough idea into structured futures, options, and planning paths before filing GitHub issues.
---

# Big Bang

Planning, research, analysis, and ideation for rough ideas still taking shape.
Widen the idea into named branches, pressure-test load-bearing assumptions, make
provisional choices to keep exploring, and build a local scratch/design corpus
before filing any GitHub issues.

**Ideation only (stays local):** Big Bang keeps exploratory branch records,
research briefs, risk registers, and decision ledgers in local Markdown (so
discarded branches never clutter the GitHub issue tracker). Never write
application code, scaffold a repo, install dependencies, or file speculative
issues until a branch is ready to promote.

**Provisional momentum:** do not stop at every branch point. Name the decision
and stakes, pick the best one or two branches provisionally, record why others
were parked, and keep exploring until the recursion budget is spent, a handoff
boundary is reached, or a human call is required. Ask the user to choose only
when the next move commits external money, public positioning, production work,
irreversible repo changes, sensitive personal material, or a strategic identity
choice that cannot be explored in parallel.

## Upstream Position

- Stay in `big-bang` while the center is moving, multiple branches remain
  plausible, or key assumptions need pressure-testing.
- Hand off to `goal-forge` to file one grounded GitHub goal issue (`#<n>`).
- Hand off to `campaign` to file an epic tracking issue when multiple tracks
  must land together.
- Hand off to `delivery` or `factory` once a chosen branch is backed by a
  concrete GitHub issue ready for planning or execution.

See [references/factory-delivery-bridge.md](references/factory-delivery-bridge.md)
for promotion rules and handoff templates.

## Depth Contract

Choose and announce an intensity level at start (inferred unless specified):

| Level | Depth / Budget | Shape |
| --- | --- | --- |
| **Spark** | Depth 1, ≤ 1 local doc | One-pass synthesis for small seeds or quick passes |
| **Expansion** *(default)* | Depth 2–3, ~3–7 local docs | Multi-artifact corpus: branch records, pressure tests, decision ledger |
| **Cosmic Background Radiation** | Depth 3–5, scratch dir | Full branch trees, research briefs, variants, validation plans, handoff map |

Stop recursing within a branch when it is dominated by another branch, requires
live expert/real-world validation, reaches a clear handoff, would add fake
precision, or spends its recursion budget.

## Operating Loop

1. **Capture the seed:** preserve raw wording; name the apparent center;
   separate facts, assumptions, taste, constraints, and open questions.
2. **Unlock:** pick one question that splits meaningful branches (audience,
   operating model, trust, economics, automation boundary, hard constraints,
   first wedge). Infer a provisional answer unless user input is required.
3. **Branch:** generate several plausible directions with short names and
   one-line theses; avoid premature collapse.
4. **Pressure-test:** unsentimentally list load-bearing assumptions, failure
   modes, human gates, regulatory/operational friction, and cheapest validation
   steps.
5. **Select and recurse:** rank by promise, urgency, reversibility, learning
   value, and risk; pick one lead (and optionally one contrasting) branch, log
   parked branches, and continue without waiting by default.
6. **Artifactize locally:** write durable local Markdown scratch artifacts
   ([references/artifact-ladder.md](references/artifact-ladder.md)), each naming
   its producer, consumer, and unresolved ambiguity.
7. **Redirect:** end with 1–3 useful next redirects
   ([references/redirect-patterns.md](references/redirect-patterns.md)). On
   "continue", "next", or "send it", advance the recorded lead redirect.

## Stop Conditions and Output Shape

Stop expanding and recommend promotion when one branch clearly dominates and is
ready for a GitHub issue (`goal-forge`, `campaign`, `delivery`, or `factory`),
the next step requires external research or expert review, or the user asks to
switch to implementation.

Keep each pass compact:

1. `Current Read` — idea's current center
2. `Branches` — named options with one-line theses
3. `Decision Read` — branch point, stakes, provisional choice(s)
4. `Pressure Test` — load-bearing assumptions and failure modes
5. `Artifacts` — local files created or updated
6. `Next Redirects` — 1–3 questions or moves
7. `Handoff Read` — stay in `big-bang`, or promote to `goal-forge`, `campaign`,
   `delivery`, or `factory`
