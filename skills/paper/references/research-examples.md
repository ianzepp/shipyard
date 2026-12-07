# Paper Subdomain: `research-examples`

**Mode:** Example authoring & adversarial edge-case verification.  
**Recommended tier:** `t3` / `t2` (parallelizable fan-out).  
**Goal:** Design minimal, idiomatic, runnable code listings for the manuscript,
prove them against the pinned toolchain, and stress-test **boundary/edge
inputs** so no published listing crashes or misbehaves on legal inputs.

## Why Edge-Case Probing Is Mandatory

Happy-path examples routinely hide fatal bugs (e.g., checking `xs.length() > 0`
but dividing by `min(k, xs.length())` which divides by zero when `k = 0`, or
initializing a max reduction to `0` which breaks on all-negative lists).
Reviewers test published listings on corner inputs first.

## Hard Rules

1. **Idiomatic and minimal:** Showcase canonical language idioms without
   contrived casts or workarounds. Keep listings compact enough to fit cleanly
   on one column/page without awkward line wraps (typically `≤ 78` chars/line).
2. **No misleading identifier reuse:** Never reuse a conventional type-parameter
   name (like `T`) for a numeric size or runtime variable in the same paper.
3. **Every listing must execute verbatim:** Run the exact listing through the
   pinned compiler/runtime (with warnings denied if supported) and record
   **verbatim stdout/stderr**. Never hand-type expected output.
4. **Mandatory adversarial edge-case matrix:** For every helper or algorithm
   shown in a listing, run at least 3–4 corner probes (`0`, negative, empty
   collection, all-negative values, `NaN`/infinity, boundary index, or parity
   across locales/targets) and verify the contract holds on every one.
5. **Define every non-standard notation:** Record every shorthand, glyph,
   operator, or macro appearing in the listings so `draft` defines each one on
   first appearance.

## Procedure

1. Read the parent epic (`charter`) to see which concepts require live listings
   and which target/device/locale parity claims are in scope.
2. Author each candidate listing and verify:
   - Static check passes cleanly (zero warnings).
   - Runtime execution produces deterministic, verbatim output.
   - Cross-locale or cross-target parity holds verbatim when claimed.
3. Run adversarial edge-case probes against each listing's core logic; if any
   legal input crashes or violates the stated contract, fix the listing *before*
   reporting it ready.
4. Record exact source, execution commands, verbatim outputs, and notation keys.

## Required Output Format

```markdown
# Evidence Report: Verified Examples (`<pinned-sha>` · `<toolchain-version>`)

## Listing Inventory
| ID | Proposed Filename | Concept Illustrated | Check & Run Command | Verbatim Output |
| --- | --- | --- | --- | --- |
| E1 | `examples/01_...` | ... | `<exact cmd>` | `<verbatim stdout>` |

## Adversarial Edge-Case Matrix
| Listing | Edge Input Tested | Expected Contract | Observed Result | Pass? |
| --- | --- | --- | --- | --- |
| E1 | `k = 0`, empty list, all-negative | Returns error channel / handles safely | `<verbatim>` | Yes |

## Notation & First-Use Glossary (Required in Draft)
- `<symbol or shorthand>` — `<exact definition to introduce on first use>`

## Full Verified Sources
(Fenced code blocks matching tested files verbatim)
```

## Done When

- [ ] Every planned listing passes strict checking and executes cleanly on the
      pinned toolchain.
- [ ] Every listing's quoted output is captured verbatim from execution.
- [ ] Adversarial edge cases are tested and passing for every listing.
- [ ] Every non-standard glyph, shorthand, or macro is listed for first-use
      definition in `draft`.
