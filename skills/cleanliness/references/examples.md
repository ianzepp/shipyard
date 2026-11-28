# Cleanliness Examples

Concrete portable patterns (illustrated in Rust and TypeScript) for
[cleanliness](../SKILL.md).

## Boundary Comments

Good — states ownership and exclusions so future agents know where code belongs:

```rust
//! Order domain layer.
//!
//! `orders` owns order behavior used by the HTTP API. HTTP route families
//! belong above this module; storage adapters and transaction details belong
//! below it.
```

Bad — gives no filing rule: `//! Utilities. This file has helper functions.`

## Thin Entrypoints

Parse, authorize, and delegate — keep domain logic, SQL, and response shaping
out of handlers:

```ts
export default withAuth(async ({ db, params, query }) => {
    const filter = orderFilterFromQuery(query);
    return db.orders.stream(params.customerId, filter);
});
```

## Dispatch Shape and Closure Weight

Large dispatches are fine when every arm delegates immediately; extract arms
that embed inline workflows or multi-line closures (in `match`, iterators,
builders, async spawns, or transactions) into domain-named helpers, per-resource
dispatchers, or static tables:

```rust
match op {
    Op::Create(input) => create_with_retry(system, caller, input).await,
    Op::Delete(input) => run_delete(system, caller, input).await,
}

transaction::write(db, move |tx| {
    Box::pin(async move { create_orders_in_tx(tx, init, orders).await })
})
```

## Function Length

Approximate triggers (repo metrics win): `<40` lines fine; `40–80` check for
visible phases; `80–150` justify or extract; `>150` design smell unless
generated code, dense declarative table, or flat sectioned parser/emitter.

Extract by domain concept (`parse_checkout_request`, `plan_for`, `load_cart`,
`build_charge`, `send_checkout_result`), never by mechanical slicing
(`handle_checkout_part_1`, `part_2`, `part_3`).

## Guard Clauses

Keep the primary path flat for invalid, empty, unauthorized, or already-complete
cases (keep structured branching when both arms are peer workflows or cleanup
requires one exit):

```ts
function renderProject(project: Project | null, user: User): View {
    if (!project) return missingProjectView();
    if (!user.canView(project)) return unauthorizedView();
    if (project.archived) return archivedProjectView(project);
    return projectView(buildProjectSummary(project), actionsForProject(project, user));
}
```

## Naming and Identifier Strings

Spend length on precision (`ready_to_ship`, `payment_matches_invoice`).
Repeated long prefixes (`scan_expr_for_go_unsupported_errors`,
`scan_block_for_go_unsupported_errors`) signal a missing module or policy object
(`go::unsupported::scan_expr`).

Promote stable machine-contract strings (commands, routes, field names, dispatch
keys, event names, modes) to named constants; leave one-off human prose, test
labels, and log messages inline:

```rust
const COMMAND_ORDERS_CREATE: &str = "orders:create";
const FIELD_CUSTOMER: &str = "customer";
```

## Argument Consistency

Keep sibling operations in one family (`create`/`update`/`delete`/`load`/`list`)
aligned in parameter order (e.g. actor/context → stable dependencies → resource
ID → payload/options), or bundle repeated long argument lists into a small
context/request struct. Fix obvious drift in scoped families; do not launch a
repo-wide migration.

```rust
fn create_run(caller: &Caller, store: &Store, req: CreateRun) -> Result<Run>
fn update_run(caller: &Caller, store: &Store, id: RunId, req: UpdateRun) -> Result<Run>
fn delete_run(caller: &Caller, store: &Store, id: RunId) -> Result<()>
```

## Comment Quality

Explain non-obvious decisions, invariants, lifecycle order, or tradeoffs; delete
narration (`// Increment the counter.`) and never use phase banners to excuse a
700-line function:

```rust
// WHY private enum over trait object: the provider set is closed and
// compile-time known, so exhaustive matching keeps construction and dispatch
// in sync.
```

## Review Output

Report concrete structural evidence (never vague taste like *"this file is
ugly"*); include owner and done-when for deferred items:

```text
phase-blocking: `src/api/auth/routes.rs::register` mixes parsing, tenant
creation, key provisioning, and response shaping in 180 lines. Because this
phase adds auth behavior here, extract provisioning to a domain helper before
the phase gate.

deferred: `src/service.rs` is a 600-line facade, but this phase only touched
one thin method. Owner: API cleanup. Done-when: methods grouped into
route-family modules with thin facade wiring.
```
