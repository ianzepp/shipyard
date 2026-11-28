# Slice List Format

Layout and worked examples for slice files (`phase-<n>.slices.md`, or
`repair-<n>.slices.md` for repair phases). Slice rules, status values, and
workflow durability live in [slicer/SKILL.md](../SKILL.md) and
[factory's Workflow](../../factory/SKILL.md#workflow). Append each rework or
split as a new `## Cut <n>` section; never rewrite accepted slices.

## Layout

```markdown
# Slices: <plan subject>

- plan: <path to the plan or audit report>
- slice file: <path to this file>
- size target: 5–10 minutes

## Cut 1: slice

- answer: sliced
- longest chain: <ids, in order>

### <id>: <title>

- repo: <name>            (only when the plan spans repositories)
- write_scope: `<path>`, `<path>`
- deps: <ids> | none
- red_first: yes | no
- status: pending | in-progress | accepted <ref> | blocked-scope | split into <ids> | reworked by <ids>

<self-contained brief in plain paragraphs>

### Notes

<already-delivered omissions, assumptions, tidy-slice dep updates. Omit if empty. Do not repeat the slice list.>
```

Later cuts use `## Cut <n>: rework` or `## Cut <n>: split`. Escalations carry
`answer: escalate`, `reason:`, and no slices.

## Example: slice

```markdown
## Cut 1: slice

- answer: sliced
- longest chain: retry-1, retry-2, retry-tidy

### retry-1: Add the retry counter column

- write_scope: `src/store.rs`, `src/store_test.rs`
- deps: none
- red_first: yes
- status: accepted 3f2a1c9

In src/store.rs (around line 120), add the retry column to the steps table and
its migration. Add a test in src/store_test.rs asserting a new row starts at
zero; before the change it fails because the column does not exist. Narrow
check: `cargo test -p store retry_counter`.

Change only the files in write_scope. If the work needs any other path, change
nothing and report blocked-scope with the paths and reason. Report outside work
as a follow-up. Never destroy foreign work or rewrite accepted/shared history.

### retry-2: Stop a step after two attempts

- write_scope: `src/tick.rs`, `src/tick_test.rs`
- deps: retry-1
- red_first: yes
- status: in-progress

In src/tick.rs, read the counter and stop a step after two attempts. Test it in
src/tick_test.rs; before the change the third attempt still runs. Narrow check:
`cargo test -p tick stop_after_two`.

Change only the files in write_scope. ...

### retry-tidy: Tidy the retry change

- write_scope: `src/store.rs`, `src/store_test.rs`, `src/tick.rs`,
  `src/tick_test.rs`, new files under `src/`
- deps: retry-1, retry-2
- red_first: no
- status: pending

Apply the cleanliness lens to the files this phase changed with no behavior
change. Extract helpers under src/ if a changed function exceeds the project
limit. You may restructure tests without changing assertions; add none. Existing
tests must pass unchanged. Run formatter and narrow build. Report any behavior
bug as a follow-up instead of editing it.

Change only the files in write_scope. ...

### Notes

Left out as already delivered: the CLI flag. Assumed: one attempt means one job.
```

## Example: rework

`flow-3` (status now `reworked by flow-3.1, flow-3.2`) reported `blocked-scope`
needing `src/lib.rs` for a re-export:

```markdown
## Cut 2: rework

- answer: sliced
- longest chain: flow-3.1, flow-3.2

### flow-3.1: Re-export the parser from the crate root

- write_scope: `src/lib.rs`, `src/lib_test.rs`
- deps: none
- red_first: yes
- status: pending

In src/lib.rs, add `pub use mermaid::parse_flowchart;`. Test calling it through
the crate root in src/lib_test.rs.

### flow-3.2: Load the flow definition

- write_scope: `src/flow/load.rs`, `src/flow/load_test.rs`
- deps: flow-3.1
- red_first: yes
- status: pending

Original brief of flow-3: in src/flow/load.rs, parse the shipped flow with the
re-exported parser. Test in src/flow/load_test.rs.

### Notes

flow-3 needed src/lib.rs (unowned by siblings). Added flow-3.1 and flow-3.2 to
flow-tidy deps.
```

## Example: repair phase

After a `block_ship` audit (`docs/goals/retry/audit.md`), repair slices live in
`docs/goals/retry/repair-1.slices.md` with ids `repair1-<k>` and no tidy slice:

```markdown
# Slices: repair 1 for the retry goal

- plan: docs/goals/retry/audit.md (finding F1)
- slice file: docs/goals/retry/repair-1.slices.md
- size target: 5–10 minutes

## Cut 1: slice

- answer: sliced
- longest chain: repair1-1

### repair1-1: Refuse a step on a closed run

- write_scope: `src/close.rs`, `src/close_test.rs`
- deps: none
- red_first: yes
- status: pending

Finding F1 done-when: "a step submitted to a closed run is rejected". In
src/close.rs, reject the step. Test in src/close_test.rs; before the change the
step is accepted.

### Notes

No tidy slice: repair phases omit one.
```

Rework driven by a user ruling (input (d)) follows the same shape and quotes the
ruling verbatim in each brief.

## Example: split

`close-5` hit the split trigger (status now `split into close-5.1, close-5.2`).
Already-accepted upstream slices are omitted from `deps`; pending dep `retry-2`
is inherited by `close-5.1`, and `close-5.2` chains on `close-5.1`:

```markdown
## Cut 3: split

- answer: sliced
- longest chain: retry-2, close-5.1, close-5.2

### close-5.1: Add the guard to the close path

- write_scope: `src/close.rs`, `src/close_test.rs`
- deps: retry-2
- red_first: yes
- status: pending

In src/close.rs, refuse a step on a closed run. Test in src/close_test.rs.

### close-5.2: Show the closed state on the board

- write_scope: `src/board.rs`, `src/board_test.rs`
- deps: close-5.1
- red_first: yes
- status: pending

In src/board.rs, print closed for a closed run. Test in src/board_test.rs.

### Notes

Split along the two files; board reads the guard so it follows close-5.1.
```

## Example: escalate

```markdown
## Cut 4: rework

- answer: escalate
- reason: The implementer asks for a new public interface on the store, which
  the plan did not settle.

The request, the conflicting plan section, and the choice a person must make.
```
