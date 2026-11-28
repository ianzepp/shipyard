# Go Correctness Lens

Language-specific checklist for [correctness](../SKILL.md). Shared mode rules,
severity scale, output format, ratchet policy, and confidence calibration live
in `SKILL.md`.

## Orient

Inspect `go.mod`, `AGENTS.md`, error-handling strategy, runtime/framework,
package boundaries, and any hygiene ratchet (`internal/hygiene_test.go` or
similar).

## Analysis Checklist

1. **Nil safety & zero values:** nil pointer dereferences; unsafe zero values;
   typed-nil interface traps; writes to nil maps; uninitialized dynamic
   channels; pointer receivers called on nil values.
2. **Error handling:** unjustified `_` error discards; missing `%w` wrapping;
   unhandled sentinel errors; direct `==` instead of `errors.Is` / `errors.As`;
   unactionable errors; wrong HTTP status mapping.
3. **Goroutines & concurrency:** unbounded goroutines lacking `context`,
   `WaitGroup`, or `errgroup`; unsynchronized shared state (data races);
   unreleased mutexes on error paths; double-closed channels; non-exhaustive
   `select`; dropped context propagation; mismatched `WaitGroup` deltas;
   permanently blocked channel sends/receives.
4. **Data flow & invariants:** unvalidated external inputs; out-of-bounds slice
   indexing; map reads omitting comma-ok where absence matters; `append`
   aliasing shared backing arrays; struct copies sharing embedded pointers;
   unvalidated `json.Unmarshal` output.
5. **Logic:** loop-variable capture in closures/goroutines (pre-Go 1.22); unsafe
   integer narrowing/overflow; string/`[]byte` conversion bugs; non-Unicode-safe
   string slicing/truncation; `time.Duration` math; wrong equality semantics;
   misleading defaults; inconsistent state on early return.
6. **Resources & lifecycle:** misplaced `defer` (e.g. inside loops); unclosed
   HTTP response bodies, `sql.Rows`, files, or connections; uncalled
   `context.WithCancel`/`WithTimeout` cancel funcs; mismanaged `http.Client` or
   `sql.DB` lifecycles.
7. **Security at boundaries:** unsanitized SQL, file paths, shell commands, or
   templates (`html/template`); missing authn/authz on protected routes;
   hardcoded or logged secrets; weak TLS config.
8. **Architecture:** mutable package globals; broken package boundaries;
   transport/storage leaking into domain logic; oversized producer-side
   interfaces; unjustified `any`/`interface{}` casts or `panic`/`recover`
   outside init.

## Go Fix Idioms and Verification

- Prefer comma-ok over presence assumptions, `errors.Is`/`errors.As` over `==`,
  and explicit errors over `recover()` or `_` discards.
- Narrow validation: `go test ./<pkg>` (add `-race` when concurrency is
  involved) and `go vet ./<pkg>`; widen across packages when changes cross
  boundaries. Match colocated `*_test.go` conventions.
