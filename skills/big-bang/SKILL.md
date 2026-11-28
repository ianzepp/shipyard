---
name: big-bang
description: Expand a rough idea into structured futures, options, and planning paths.
---

# Big Bang

Planning, research, analysis, and ideation for rough ideas still taking shape.
Widen the idea into named branches, pressure-test load-bearing assumptions, make
provisional choices to keep exploring, and build a coherent design corpus.

**Planning only:** Big Bang may produce architecture options, stage maps,
research briefs, risk registers, decision ledgers, and handoff packets, but must
never write application code, scaffold a repo, install dependencies, or begin
implementation unless the user explicitly switches out of Big Bang.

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
- Hand off to `goal-forge` when one branch is chosen and needs a single
  repo-grounded `GOAL.md`.
- Hand off to `delivery` when a chosen branch has acceptance criteria and needs
  a concrete implementation spec.
- Hand off to `factory` when a chosen branch already has a durable phase set,
  target workspace, checkpoint policy, and workflow (or leaves workflow to
  factory intake).

See [references/factory-delivery-bridge.md](references/factory-delivery-bridge.md)
for promotion rules and handoff packet templates.

## Depth Contract

Choose and announce an intensity level at start (inferred unless specified):

| Level | Depth / Budget | Shape |
| --- | --- | --- |
| **Spark** | Depth 1, ≤ 1 artifact | One-pass synthesis for small seeds or quick passes |
| **Expansion** *(default)* | Depth 2–3, ~3–7 artifacts | Multi-artifact corpus: branch records, pressure tests, decision ledger |
| **Cosmic Background Radiation** | Depth 3–5, full corpus dir | Full branch trees, research briefs, variants, validation plans, handoff map |

For Expansion and Cosmic Background Radiation, treat one large file as only the
opening move: create a corpus directory/index once the work exceeds one chat
answer and follow the top one or two branches into concrete artifacts.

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
6. **Artifactize:** write durable Markdown artifacts in the active repo or
   workspace (see [references/artifact-ladder.md](references/artifact-ladder.md)),
   each naming its producer, consumer, and unresolved ambiguity.
7. **Redirect:** end with 1–3 useful next redirects (see
   [references/redirect-patterns.md](references/redirect-patterns.md)). On
   "continue", "next", "run the pipeline", or "send it", advance the recorded
   lead redirect rather than restarting.

## Multi-Turn Discipline

Borrow `delivery` and `factory` hygiene without starting implementation: keep a
durable branch/decision ledger (seed, active/parked branches, provisional
choices and reversal evidence, pressure tests, artifacts, handoff read, next
redirects) so compaction resumes from artifacts rather than chat.

## Stop Conditions

Stop expanding and recommend a handoff when one branch clearly dominates and is
ready for `goal-forge`, `delivery`, or `factory`; the next step requires
external research or expert review; the corpus is cold-startable by another
model; or the user asks to commit, archive, or switch to implementation.

## Output Shape

Keep each pass compact enough for easy redirection:

1. `Current Read` — idea's current center
2. `Branches` — named options with one-line theses
3. `Decision Read` — branch point, stakes, and provisional choice(s)
4. `Pressure Test` — load-bearing assumptions and failure modes
5. `Artifacts` — files created or updated
6. `Next Redirects` — 1–3 questions or artifact moves
7. `Handoff Read` — stay in `big-bang`, or hand off to `goal-forge`, `delivery`,
   or `factory`
