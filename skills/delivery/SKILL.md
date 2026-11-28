---
name: delivery
description: Compile one bounded GitHub issue into a terse, repo-aware implementation plan comment with a cold plan review. Planning only; writes no code.
---

# Delivery

Read-only planning pass for one GitHub issue whose request is clear but whose
implementation path is not. Inspects live `main`, writes a terse implementation
plan as a comment on the issue, and runs a fresh cold review of that plan
before implementation begins. Writes no code and touches no branches.

Use `campaign` first when multiple tracks need an epic; skip `delivery` when an
issue is already small and explicit enough for `factory`.

## Contract

- Read the full issue thread (`gh issue view <n> --comments`). The latest human
  `**Ruling:**` comment governs over earlier issue prose or superseded plans.
- Check every claim against live `main` at commit `<sha>` — cite exact
  `path:line`, note anything already landed (with SHAs) or stale, and separate
  verified facts from inference.
- Choose the right general design, not an expedient hack. Never treat an
  unruled product/language/API policy change as settled.
- Preserve every admitted `Done when` item (never silently drop or narrow
  scope).

## Step 1: Write the Plan Comment

Keep it **terse — air traffic control, not a book** (target ≤ ~500 words;
fields and one-line bullets, no narrative, no restating the issue). Start with
`Read at <short-sha>.` and include exactly these sections:

1. **Ask / On main:** one-line restatement; what already landed (SHAs) or `none`.
2. **Where:** one bullet per `path:line` and its role in the current path.
3. **Cause / Design question:** why it fails or what changes (≤ 3 lines).
4. **Design:** chosen design (1 line); rejected alternatives (1 line each + why).
5. **Steps:** numbered one-line edits (`file`, `symbol`, change), including
   behavior tests and any review lenses needed (`consequences`, `correctness`,
   `red-green`, `poker-face`, `cleanliness` tidy commit).
6. **Proof:** one bullet per `Done when` item naming the narrow verification
   command (`cargo test -p ...`, `go test ...`, `pytest ...`, etc.). Flag items
   local checks cannot prove (hardware, post-merge checks, manual flows).
7. **Size & Release:** `"one PR"` — or ordered child parts (1 mergeable PR
   each, with `Done when` and `blocked-by` order) — plus release posture
   (`release-now` | `release-prep` | `defer-release` | `not-applicable`).
8. **Operator:** ≤ 3 blocking decisions (each with options + recommendation),
   or `none`.

Post the plan as a comment on the issue (prefixed with `<!-- plan round:<k> -->`
if iterating).

## Step 2: Cold Plan Review

Review the plan against the issue, `**Ruling:**` comments, and live code using
an independent subagent when available (otherwise a self-contained cold pass
reporting `Evaluator mode: self-contained cold pass`):

- Does it cover every `Done when` item honestly?
- Are all `path:line` citations and root-cause claims true in live code?
- Is the design sound and compliant with repo rules (no test weakening, no
  unruled policy/language changes)?
- Can a cold implementer execute the steps without guessing?
- Stay consistent with earlier accepted plan rounds unless newer code or a
  `**Ruling:**` superseded them.

Issue one of four verdicts in a terse review comment:

| Verdict | Action |
| --- | --- |
| **`clear`** | Apply repo's ready label (remove planning label); approved plan governs implementation and PR review (departing silently is blocking; departing with stated code evidence is fine). |
| **`blocking`** | List exact defects to fix; run another plan round (cap at 3 rounds, then park). |
| **`split`** | Issue exceeds one PR → invoke [slicer](../slicer/SKILL.md) to create ordered child issues (≤ 6 parts, `blocked-by` edges, `Part of #<n>`) and label the parent as an epic — do not park merely for clerical splitting. |
| **`needs-operator`** | Genuine human decision required → apply repo's parked/needs-review label, assign human owner, list ≤ 3 decisions with options + recommendation. |

Defer label mutations if repo instructions state a reconciler owns transitions
([factory's GitHub Workflow](../factory/SKILL.md#github-workflow)).

Finish in chat with a short pointer to the issue comment, verdict, and any
blocking operator decision — never paste the full plan into chat.
