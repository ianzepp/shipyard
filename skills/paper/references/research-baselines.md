# Paper Subdomain: `research-baselines`

**Mode:** Strictly read-only audit of benchmark harnesses, timing code, receipts,
and analytical models (roofline / FLOP / byte / complexity equations).  
**Recommended tier:** `t2` / `t1` *(upgrade to `t0` for flagship multi-GPU or
headline benchmark papers)*.  
**Goal:** Catch measurement bugs, apples-to-apples timing mismatches, unfair
baselines, and wrong analytical math *before* drafting begins.

## Why This Gate Exists

Once a paper is drafted around flawed benchmark numbers, fixing them requires
re-running hardware sweeps and rewriting half the manuscript. Auditing the
harness and math upfront eliminates:
- **Timing scope mismatches** (e.g., comparing isolated per-kernel mean time
  against end-to-end bracketed multi-GPU wall time that includes peer copies and
  straggler sync).
- **Self-inflicted baseline bugs** (e.g., a baseline script retaining a dead
  setup tensor that triggers a false OOM headline, or omitting obvious compiler
  flags like `-O3`, `--release`, or occupancy hints).
- **Wrong roofline / FLOP / byte math** (e.g., miscounting FMA vs. add/mul
  instructions, or confusing decimal `GB` vs. binary `GiB`).
- **Missing or cherry-picked cells** (e.g., omitting a baseline on the one
  hardware tier where it works best).

## Hard Rules

1. **Read the actual baseline source code line by line:** Never trust a
   benchmark README or summary table without inspecting the exact baseline
   timing loop, initialization code, compiler flags, and verification oracle.
2. **Prove timing comparability explicitly:** For every compared system, record
   exactly where timers start/stop, whether synchronization, transfers,
   compilation, or startup are included, and how multi-device aggregation works
   (mean vs. straggler max). If two metrics measure different scopes, forbid
   claiming they are "directly comparable" and require reporting both co-equally.
3. **Check baseline memory and setup hygiene:** Verify baselines do not retain
   setup-only temporaries during timed loops or allocate redundant clones that
   artificially inflate VRAM/RAM footprints.
4. **Verify every derived equation independently:** Re-derive FLOPs/element,
   instructions/element, bytes moved/element, effective bandwidth, and speedup /
   geomean ratios from the actual kernel/workload source and raw JSON receipts.
5. **Enforce unit & provenance discipline:** Standardize `GB` ($10^9$) vs. `GiB`
   ($2^{30}$), `TB/s` vs. `TiB/s`, and record exact receipt file paths, commit
   SHAs, hardware/driver/toolchain versions, power/load state, and warmup/rep
   counts.
6. **Serialize live measurements:** If missing cells require new timing runs,
   flag them as sequential single-tenant benchmark tasks—never run live timing
   sweeps concurrently with other heavy jobs on the same machine.

## Required Output Format

```markdown
# Evidence Report: Baselines, Metrics & Receipts

## Timing Comparability Matrix
| System / Column | Timer Mechanism | Includes Sync/Transfer? | Includes Compile/Startup? | Multi-Device Reduction | Directly Comparable To |
| --- | --- | --- | --- | --- | --- |
| ... | ... | Yes / No | Yes / No | max / mean / N/A | ... |

## Baseline Fairness Audit
| Workload | Baseline File (`path:line`) | Flags / Build Mode | Memory / Setup Hygiene | Fairness Verdict (`fair` / `needs-fix` / `caveat`) |
| --- | --- | --- | --- | --- |

## Verified Analytical Models (FLOPs / Instructions / Bytes / Roofline)
- Workload X: `<exact expression from code>` → `<exact count>` → `<roofline ceiling derivation>`

## Receipt Provenance & Completeness Table
| Workload | Hardware Tier | Receipt Path | Toolchain / Driver | Missing Cells / Anomalies |
| --- | --- | --- | --- | --- |

## Blocking Harness Fixes Needed Before Drafting
- ... (or "none")
```

## Done When

- [ ] Every compared baseline source file has been audited line by line.
- [ ] Timing scopes and comparability rules are proved in the matrix.
- [ ] All analytical FLOP/instruction/byte/roofline counts are re-derived from
      actual source code.
- [ ] Every missing cell, unit discrepancy, or harness defect is flagged as a
      blocker or explicit caveat before `draft` starts.
