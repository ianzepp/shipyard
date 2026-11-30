# Statistical & Evidence Discipline

Visual polish magnifies both truth and slop. Follow these rules before authoring
any report JSON so every number survives cold scrutiny.

## 1. Ground Truth & Reproducibility

- **Compute from raw sources:** run deterministic scripts (Python, `jq`, SQL,
  `git log`, `gh`) against logs, telemetry exports, benchmark JSON, or git
  history. Never eyeball counts from scrollback.
- **Deduplicate explicitly:** distributed logs, retried CI runs, and streamed
  API traces routinely double-count records. Deduplicate by stable keys (e.g.,
  `uuid`, `message_id`, `run_attempt_id`, commit SHA) and state the dedupe key
  in `footer.provenance`.
- **Declare exclusions up front:** if synthetic tests, bots, merge commits, or
  canary traffic are excluded, say so in the panel `tag` (e.g.,
  `SYNTHETIC TESTS EXCLUDED`) or `footer.provenance`.
- **Same-hardware / apples-to-apples comparisons:** whenever comparing two
  systems or commits in `range_shifts` or `comparison_table`, name the shared
  baseline (hardware, window, dataset size) in the section `tag` or table column
  header.

## 2. Numerators, Denominators & Rates

- **No naked percentages on small samples:** pair rates with raw counts whenever
  the denominator matters — e.g., `12.6% (40/318)` vs `0.0% (0/20)`, or
  `3.7%` with detail `(1,577 / 42,625)`.
- **100% bars must close cleanly:** every `stacked_bar` must account for 100% of
  its stated denominator (including an explicit `"Other"` / `"Remainder"` slice
  when needed). Do not drop inconvenient categories to exaggerate a headline.
- **State polarity explicitly:** for latency, error rate, cost, or step time
  where smaller numbers win, label the row `(lower = faster)` or `(lower =
  better)` so readers never misread a leftward shift or negative delta.
- **Prefer median / P95 over bare averages** for skewed latency, build times,
  and session durations. If an average is required (e.g., total cost / runs),
  label it clearly and surface the worst-case tail in a `callout`.

## 3. Receipts Over Adjectives

- Replace vague claims (*"frequent regressions"*, *"massive speedup"*, *"poor
  hygiene"*) with **verifiable receipts**:
  - Commit hashes or ranges: `fcf34ed → 2365ee9`
  - Exact file and line references: `mm3_cpu.cpp:48`
  - Issue / PR numbers: `PR #418`, `Issue #92`
  - Exact timestamps and verbatim quotes inside `callout.quote`
- Keep each receipt line to **1–2 crisp sentences** with the exact symbol, cap,
  or line delta bolded (`**-1,272-line revert**`, `` `min(32, hw/2)` ``).

## 4. Anti-Slop Checklist

Before running `--strict` render, verify:

- [ ] Zero placeholder numbers, `TBD` labels, or rounded guesses presented as measured counts.
- [ ] Masthead `meta` strip shows exact date range (`YYYY-MM-DD .. YYYY-MM-DD`) and total sample volume.
- [ ] Every section answers one distinct question (avoid repeating the same 3 metrics across every panel).
- [ ] Color tones follow strict semantics: `alert` only for adverse/waste items, `positive` only for verified wins, `neutral`/`bold` for raw volume.
- [ ] Footer `provenance` names the source system and deduplication/filtering rule.
