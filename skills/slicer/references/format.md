# Slice Plan & Child-Issue Format

Compact formats for `slicer` output posted directly on GitHub issues or PR
descriptions (no repo markdown files).

## Child Issue Template (`split-issue`)

When splitting an oversized issue `#<parent>` into ordered child issues (≤ 6):

```markdown
Part of #<parent> · Blocked by: <none | #<prev>>

## Scope
<1–2 lines describing this single-PR slice.>

## Steps
1. `<path:line>`: <edit>
2. `<path>`: <behavior test>

## Done When
- [ ] <Objective outcome verifiable by narrow command>

## Validation
- `<narrow command>`
```

Post a short index comment on `#<parent>` linking the children in order and
apply the repo's epic label to `#<parent>`.

## PR Slice Plan (`slice` / `rework` / `split`)

Posted as a terse comment on the issue or inside the PR description:

```markdown
<!-- slice-plan -->
**Slices** (longest chain: `retry-1 → retry-2 → retry-tidy`)

- [ ] **retry-1** — Add retry counter column · `deps: none` · `red_first: yes`
  - `write_scope`: `src/store.rs`, `src/store_test.rs`
  - In `src/store.rs:120`, add `retry_count` column + migration. Test in `src/store_test.rs` asserting new row starts at 0 (fails before change: missing column). Check: `cargo test -p store retry_counter`.
- [ ] **retry-2** — Stop step after two attempts · `deps: retry-1` · `red_first: yes`
  - `write_scope`: `src/tick.rs`, `src/tick_test.rs`
  - In `src/tick.rs:45`, check counter and halt after 2 attempts. Test in `src/tick_test.rs` (fails before change: 3rd attempt runs). Check: `cargo test -p tick stop_after_two`.
- [ ] **retry-tidy** — Tidy changed files · `deps: retry-1, retry-2` · `red_first: no`
  - `write_scope`: union above + new helper files under `src/`
  - Apply `cleanliness` with no behavior change (tests may restructure without altering assertions; add none). Existing tests must pass unchanged.
```

**Rework / split addendum** (posted as a short follow-up comment on the PR):

```markdown
**Rework slices** (from PR review / CI)
- [ ] **retry-2.1** — Guard negative retry budget · `deps: none` · `red_first: yes`
  - `write_scope`: `src/tick.rs`, `src/tick_test.rs`
  - Quote `**Ruling:**` if applicable. Fix + test + narrow check.
```

**Escalation comment:**

```markdown
**Slicer escalated:** <exact conflict or unruled design choice> · **Decision needed:** <options + recommendation>.
```
