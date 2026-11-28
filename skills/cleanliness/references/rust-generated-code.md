# Rust and Generated-Code Cleanliness

Rust-specific companion to [cleanliness](../SKILL.md) and
[examples.md](examples.md) for LLM-generated compiler, backend, API, service,
and orchestration code.

## Calibration and Module Shape

Guideposts (calibrate suspicion, respect repo conventions): many small files
(median ~70 lines), functions under ~150 lines, ownership module charters, clear
domain layering. If `mod.rs` grows past wiring and public shape, push behavior
down:

```text
src/billing/
  mod.rs              public actor/dispatch boundary
  types/              shared request/record/error types
  store/              thin persistence adapters
  ops/                compound operations
  orchestrate.rs      lifecycle state machine
  invoice_status.rs   read-side aggregate view
```

## Visitors, Parsers, and Emitters

Large `match` statements are acceptable when each arm delegates cleanly:

```rust
fn emit_expr(ctx: &Ctx, expr: &Expr, out: &mut Writer) -> Result<()> {
    match &expr.kind {
        ExprKind::Literal(lit) => emit_literal(lit, out),
        ExprKind::Call(call) => emit_call_expr(ctx, call, out),
        ExprKind::Block(block) => emit_block_expr(ctx, block, out),
    }
}
```

Extract inline arm bodies or multi-line closures inside arms into domain helpers
(`emit_call`, `emit_method_call`, `emit_optional_chain`,
`emit_target_intrinsic`). When helper names share a prefix, move them to
submodules (`codegen/ts/expr/{call,chain,intrinsic}.rs`).

## Target-Specific Duplication

Replace parallel target-prefixed function families
(`scan_expr_for_go_unsupported_errors`, `scan_expr_for_rust_unsupported_errors`)
with per-target submodules (`unsupported::go::scan_expr`) or a `TargetPolicy`
trait when multiple targets genuinely share traversal and differ only in policy
(never add a trait purely for fashion).

## Async and Transaction Closures

Extract multi-step `tokio::spawn` and transaction closures into named helpers so
the callsite reveals the lifecycle/transactional boundary instead of burying 80
lines of branching and SQL:

```rust
tokio::spawn(async move {
    respond_to_order_request(caller, req, sender).await;
});

transaction::write_sqlite(db, move |tx| {
    sqlite_create_orders_tx(&mut tx.connection, &init, orders)
})
```

## Test Cleanliness

Break long integration tests into readable phases with reusable harnesses/setup
helpers (`OrderHarness::new()`, `create_order_with_two_items()`,
`assert_order_shipped()`) rather than inlining config, fixtures, service
startup, state transitions, and row assertions in one giant test body.

## Escalating to Correctness

Report structural issues with `phase-blocking` or `deferred` (plus owner and
done-when), and escalate to `correctness` whenever structure hides a concrete
failure mode:

```text
correctness handoff: mixed transaction and cleanup logic in `provision_account`
can leak external resources on malformed payment-provider responses; inspect
failure paths and compensation behavior.
```
