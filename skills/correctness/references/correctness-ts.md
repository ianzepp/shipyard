# TypeScript Correctness Lens

Language-specific checklist for [correctness](../SKILL.md). Shared mode rules,
severity scale, output format, ratchet policy, and confidence calibration live
in `SKILL.md`.

## Orient

Inspect `package.json`, `tsconfig.json` (especially `strict`), `AGENTS.md`,
runtime (Node/Deno/Bun), framework, error strategy (`Result`/thrown/Effect),
module boundaries, and any hygiene ratchet (`src/hygiene_test.ts` or similar).

## Analysis Checklist

1. **Type safety & soundness:** `as` casts (`as any`, `as unknown as T`)
   bypassing types; `any` leaking through signatures/generics; non-null
   assertions (`!`) on nullable values; `@ts-ignore`/`@ts-expect-error` hiding
   real errors; missing `strict: true` holes; leaky discriminated-union
   narrowing; loose generic constraints; `typeof null === "object"` traps.
2. **Error handling:** unawaited Promises or silent fire-and-forget calls;
   overly broad `try/catch`; empty `catch {}` or `console.log`-only catches;
   improperly narrowed `unknown` catch values; async route handlers lacking
   error boundaries; `.then()` without `.catch()`; unhandled `EventEmitter`
   `'error'` events.
3. **Async:** concurrent races on shared state; `Promise.all` fail-fast vs
   `Promise.allSettled` mismatch; partial state on mid-flight error; async
   return values ignored by sync callers; missing timeouts/cancellation; DB
   transactions not committed/rolled back on all paths.
4. **Data flow & invariants:** unvalidated boundary inputs (API, DB, external
   services); unvalidated `JSON.parse` (`any`); unhandled `undefined` from
   `.find()`/`[index]`/`Map.get()`; `null` vs `undefined` confusion; silent
   truncation or state loss.
5. **Logic:** non-exhaustive `switch` (missing `never` check); `==` vs `===`
   coercion bugs; off-by-one/negation/short-circuit errors; unbounded loops;
   misleading defaults; `?.`/`??` hiding real bugs; UTF-16 code-unit slicing
   breaking surrogate pairs.
6. **Resources & lifecycle:** unclosed DB connections, files, streams,
   WebSockets, or SSE; leaked event listeners/subscriptions; uncleared
   `setInterval`/`setTimeout`; missing UI effect cleanup (`useEffect`, etc.).
7. **Security at boundaries:** unsanitized SQL, HTML, shell commands, or file
   paths; missing authn/authz on protected routes; hardcoded/logged secrets;
   misconfigured CORS/CSP; JWTs decoded without signature/claim verification.
8. **Architecture:** mutable module singletons/globals; cross-layer leakage
   (SQL in route handlers, transport logic in domain services).

## TypeScript Fix Idioms and Verification

- Prefer `unknown` over `any` and type guards/narrowing over `as` casts or `!`;
  never fix with `@ts-ignore`, `as any`, or empty catches.
- Narrow validation: single test file/package via repo test command plus
  typecheck and lint on touched boundaries; widen when crossing packages. Match
  repo test layout (`*_test.ts` / `*.test.ts`), keeping unit tests in-memory.
