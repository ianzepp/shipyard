# Rust Correctness Lens

Language-specific checklist for [correctness](../SKILL.md). Shared mode rules,
severity scale, output format, ratchet policy, and confidence calibration live
in `SKILL.md`.

## Orient

Inspect `Cargo.toml`, `AGENTS.md`, error strategy (`Result`/error crates/panic
policy), module boundaries, and any hygiene ratchet (`tests/hygiene.rs` or
similar).

## Analysis Checklist

1. **Soundness & safety:** unjustified `.unwrap()`, `.expect()`, `panic!()`, or
   `unreachable!()` in production code; arithmetic overflow/underflow or
   division by zero; unchecked slice indexing; non-UTF-8-safe byte indexing or
   `split_at` without `is_char_boundary`; `unsafe` blocks with undocumented or
   violated invariants.
2. **Error handling:** unjustified `.ok()` dropping errors; `let _ =`
   discarding `Result`; uncontextualized errors (missing path/op/ID); silent
   transformation or downgrade of propagated errors; wrong error severity.
3. **Async:** races on shared state across tasks; partial state on mid-flight
   async failure; fire-and-forget spawns dropping `JoinHandle`/errors;
   unbounded channels or deadlocking bounded channels; missing timeouts on
   send/recv; `select!` cancellation safety leaving partial state.
4. **Data flow & invariants:** unchecked preconditions; silent truncation,
   loss, or corruption; out-of-sync maps/indices; TOCTOU races; broken
   invariants under concurrency.
5. **Logic:** non-exhaustive or catch-all match arms silently absorbing new
   variants; off-by-one/negation/short-circuit bugs; unbounded loops;
   `unwrap_or_default()` masking missing data; inconsistent state on early
   return.
6. **Resources & lifetimes:** unreleased locks/handles on error paths;
   `Clone`/`Copy` creating divergent state that must stay synced; incomplete or
   panicking `Drop` implementations.
7. **Security at boundaries:** unvalidated external input in file paths, shell
   commands, or SQL; missing authn/authz; hardcoded or logged secrets;
   unbounded/unvalidated deserialization.
8. **Architecture:** hidden global state (`OnceLock`, `static mut`,
   `lazy_static`) instead of explicit injection; overly broad `pub` visibility;
   layer violations or circular dependencies.

## Rust Fix Idioms and Verification

- Prefer `let ... else` over nested `if let`; never silence bugs with `.ok()`,
  `unwrap_or_default()`, or `#[allow(dead_code)]`.
- Narrow validation: `cargo test -p <crate>` and
  `cargo clippy -p <crate> --all-targets -- -D warnings`; widen when changes
  cross crates. Keep tests in-memory with no external services, matching repo
  test layout (inline `#[cfg(test)]`, colocated `*_test.rs`, or `tests/`).
