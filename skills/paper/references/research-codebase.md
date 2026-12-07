# Paper Subdomain: `research-codebase`

**Mode:** Strictly read-only (never edit manuscript or product files).  
**Recommended tier:** `t3` / `t2` (parallelizable fan-out; fits `needs:auditor`).  
**Goal:** Extract verified technical facts, capability boundaries, and named
refusals from the pinned `origin/main` codebase into a **Claim-to-Evidence
Ledger** that `draft` can rely on without guessing.

## Hard Rules

1. **Inspect pinned `origin/main`, not stale local docs:** When prose docs and
   live code/grammar disagree, the live code wins. Note the drift explicitly.
2. **Every claim needs a receipt:** No claim may enter the ledger without a
   concrete `path:line` citation on the pinned SHA or a verbatim command + output
   from the pinned toolchain binary.
3. **Record limits and refusals alongside capabilities:** For every feature,
   check what is *unsupported, compile-only, experimental, or refused by name*
   (exact diagnostic/error codes where applicable). Half-truths cause blocking
   review findings later.
4. **Separate public concepts from internal symbols:** Record the exact code
   path in the evidence ledger for auditability, AND provide the clean
   public-facing term so `draft` never leaks internal struct, crate, or variable
   names into the paper.
5. **Flag unverified gaps explicitly:** If a requested RQ cannot be proven from
   the repo or live binary, mark it `UNVERIFIED` with what is missing—never
   extrapolate.
6. **Exhaustive over sampled (never sample a registry):** Whenever a paper
   makes a universal or quantified claim ("zero reserved keywords", "only X and
   Y fail", "all N glyphs/directives"), run a scripted **100% exhaustive
   sweep** across the entire registry/table and across *every* syntactic slot
   (binding declaration, value read, call position, type position, field
   position)—never extrapolate from a hand-picked subset.
7. **Verify exact minimal diagnostic triggers & sibling CLI entry points:** For
   every error/warning code reported in a diagnostic table, run a minimal
   live reproducer and confirm the exact code and CLI phase (`parse` vs.
   `analysis` vs. `lower`). Probe sibling read-only commands (`debug`, `doc`,
   `format --stdout`, `test`) when warnings are surfaced by drivers other than
   `check`. Keep temporary probe files in `/tmp` and clean them up so worktrees
   stay untouched.

## Procedure

1. Read the parent epic (`charter`) and note the pinned SHA, toolchain version,
   RQs, and non-claims.
2. Audit the live tree at the pinned SHA for each RQ:
   - Grammar / syntax / type / semantic rules (live parser, checker, passes).
   - IR / lowering / codegen invariants and refusal boundaries.
   - Runtime memory, concurrency, or device execution behavior (including exact
     limits such as arena retention, synchronous dispatch, or target gaps).
   - Open-core / distribution split if relevant (what builds from open source vs.
     prebuilt binaries).
3. Run targeted read-only CLI probes (`--version`, `check`, `targets`, `emit`,
   etc.) to confirm edge behavior rather than assuming from comments.
4. Cross-check counts and enumerations (if a table or rule has $N$ variants,
   verify the exact list and count against the enum/registry).

## Required Output Format (Claim-to-Evidence Ledger)

Post the report on the research issue (or designated scratch evidence path):

```markdown
# Evidence Report: Codebase & Spec (`<pinned-sha>` · `<toolchain-version>`)

## Claim Ledger
| ID | Public Claim (safe for prose) | Status | Ground Truth (`path:line` or command) | Public Term Mapping / Caveats |
| --- | --- | --- | --- | --- |
| C1 | ... | `confirmed` | `path/to/file.rs:120-145` | Avoid internal `StructName`; write "..." |
| C2 | ... | `limited` | `<cmd>` → `<verbatim output>` | Unsupported on target X (refused by name) |
| C3 | ... | `unverified` | Not found in pinned ref | Needs follow-up or scope narrow |

## Explicit Refusals, Unshipped Paths, and Known Limits
- ...

## Doc-vs.-Code Drift Surfaced
- ...

## Exact Counts & Enumerations
- ...
```

## Done When

- [ ] Every assigned RQ in the charter is covered in the Claim Ledger.
- [ ] Every `confirmed` / `limited` row cites a live `path:line` at the pinned
      SHA or verbatim command output from the pinned toolchain.
- [ ] Internal identifiers are paired with clean public-facing terminology.
- [ ] Refusals, unshipped paths, and doc drift are listed explicitly.
