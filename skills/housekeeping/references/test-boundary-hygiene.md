# Test-Boundary Hygiene

Applies **only** when the repo adopts separate test files (documented or
evident from layout) or the user requests it. In repos using idiomatic inline
tests (e.g. Rust `#[cfg(test)] mod tests { ... }`), skip Step 2, record why,
and exclude inline test blocks during Step 3 scans instead. Go and Python
already separate test files by language convention.

Production and test files hold different hygiene bars: patterns banned in
production (`.unwrap()`, `panic!(`, `.ok()`, `let _ =`) are normal in test
files. Mixing tests into production files pollutes Step 3 budgets, so Step 2
always runs before Step 3 where this convention applies.

## Rules and Detection by Language

| Language | Production scope | Forbidden in production | Allowed wiring / test homes | Detection |
| --- | --- | --- | --- | --- |
| **Rust** | `src/**/*.rs` excl. `*_test.rs`, `*.test.rs` | Inline `#[cfg(test)] mod tests { ... }`, `#[test]`, `#[tokio::test]`, `#[rstest]`, test-only helpers/mocks | `#[cfg(test)] #[path = "module_test.rs"] mod tests;` only; tests in `*_test.rs`, `*.test.rs`, `tests/*.rs` | `rg -n '#\[cfg\(test\)\]|#\[test\]|#\[tokio::test\]|#\[rstest\]|mod tests\s*\{' src -g '*.rs' -g '!*_test.rs' -g '!*.test.rs'` |
| **TS/JS** | `src/**/*.ts(x)` excl. `*_test.*`, `*.test.*`, `*.spec.*` | `describe(`, `it(`, `test(`, `expect(` blocks | Colocated `*_test.ts` / `*.test.ts` / `*.spec.ts`, or `tests/` / `__tests__/` | `rg -n '\b(describe\|it\|test)\s*\(' src -g '*.ts' -g '*.tsx' -g '!*test*' -g '!*spec*'` |
| **Go** | `*.go` excl. `*_test.go` | `func Test`, `testing.T` | Colocated `*_test.go` | `rg -n 'func Test' -g '*.go' -g '!*_test.go'` |
| **Python** | `*.py` excl. `test_*.py`, `*_test.py` | `def test_`, `async def test_`, pytest blocks | `tests/` or `test_*.py` / `*_test.py` | `rg -n '^(async )?def test_' -g '*.py' -g '!test_*.py' -g '!*_test.py'` |

## Remediation and Completion Gate

1. Move test bodies verbatim into dedicated test files (Rust: replace inline
   module with path-only `#[cfg(test)] #[path = "..."] mod tests;`).
2. Run the relevant test suite after each batch (verify test count before ==
   test count after).
3. Add or extend the structural inline-test ratchet (`MAX_INLINE_TEST_MODULES =
   0` or language equivalent) in Step 3 and lower production budgets if counts
   dropped.

Before completing Step 3 in a separate-files repo, confirm:

- [ ] No inline test blocks/attributes in production files
- [ ] Rust production `#[cfg(test)]` is path-only (`#[path = "..."] mod tests;`)
- [ ] Hygiene budgets count production code only
- [ ] Relevant test suite passes after extractions (report moved modules)
