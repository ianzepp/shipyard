# Surgery Surface Checklist & Trap Guide

Use this checklist during **Phase 1 (Closed-World Census)** and **Phase 4
(Post-Op Audit)** so no repository surface goes unexamined.

## 1. The Eight Surfaces Where Missed Items Hide

Inspect every surface that exists in the repository and record explicit hit
counts (even `0`):

1. **Primary source & stdlib (`src/`, `lib/`, `packages/`):**
   Every production source file, across *all* supported spellings/locales/dialects.
2. **Behavior corpus, examples & benchmarks (`corpus/`, `examples/`, `benches/`):**
   Positive test programs, reference programs, and negative/diagnostic programs.
   Split negative programs explicitly:
   - *Unrelated negative tests* (testing a different error): **migrate** so they
     keep failing for the right reason after lock-in.
   - *Legacy-form diagnostic tests* (explicitly asserting the retired form is
     rejected): **preserve** and list in the preservation register.
3. **Embedded source strings inside host-language tests (`*_test.rs`, `*.test.ts`, `*_test.go`, `test_*.py`):**
   Inline code fixtures inside raw strings (`r#"..."#`, backticks, triple
   quotes), parser round-trip fixtures, emitter snapshots, and doc-tests.
4. **Golden files, snapshots & compatibility manifests (`*.snap`, `*.json`, `*.expected`, `*.golden`):**
   Serialized AST/HIR/MIR dumps, formatter round-trip goldens, compat matrices,
   and fixture indexes.
5. **Grammar, schemas & generated specifications (`grammar/`, `schema/`, `*.ebnf`, `*.jsonl`, `*.g4`):**
   Edit canonical sources and regenerate derived outputs using the repo's own
   generator. Verify frozen file-size ceilings or lint gates afterward.
6. **Locales, diagnostic packs & error tables (`locale/`, `i18n/`, `diagnostics/`, `*.toml`, `*.tsv`):**
   Every locale pack (not just `en`), help text, hint/fix-it suggestions,
   homoglyph tables, and diagnostic code registries.
7. **Docs, guides & agent skills (`docs/`, `README.md`, `skills/`, `AGENTS.md`):**
   Code fences, operator precedence tables, syntax references, and examples.
   Update active docs to canonical current behavior cleanly; preserve historical
   changelogs/ADRs only when explicitly archival.
8. **Tooling, linters, scripts & CI (`scripta/`, `scripts/`, `.github/`, hygiene ratchets):**
   Custom linters, audit scripts, vocabulary tables, explain-coverage matrices,
   and hygiene budget constants.

## 2. Common Traps & Disambiguation Rules

Check every item below before running any script:

- **Compound lookalikes:** a token being migrated may be part of a longer
  compound construct that must stay untouched (e.g. `not is` / `non est` during
  a unary prefix `not` sweep; `!=` vs `!`; `<<=` vs `<<`). Parse or match the
  longer compound *first* so the inner token is never split.
- **Multi-locale / multi-spelling aliases:** if the language supports multiple
  surface locales (e.g. `en` `not`/`is`, `la` `non`/`est`, or other locale
  keywords), enumerate *all* spellings from the lexer/keyword table before
  scanning.
- **Comments, docstrings & string literals:** prose often contains ordinary
  English or Latin words (`not`, `is`, `self`, `in`). A tokenizer-aware or
  comment/string-skipping scanner prevents corrupting prose and error messages.
- **Precedence & whitespace sensitivity:**
  - Substituting a keyword (`not x`) with a prefix glyph (`¬x` or `¬ x`) or an
    infix keyword (`x is T`) with an infix glyph (`x ⊨ T`) must match canonical
    spacing rules and never glue adjacent tokens (`return ¬x` vs `return¬x`,
    `if ¬flag` vs `if¬flag`).
  - Check unary-vs-binary precedence if replacing an operator changes binding
    tightness (add parentheses only at sites where precedence actually shifts).
- **Formatter-churn temptation:** never run a whole-file formatter over
  migrated files "just to be safe." Formatting untouched lines explodes PR
  diffs, hides real mistakes from reviewers, and wrecks `git blame`. Check
  line-blanking or style gates separately without reformatting unrelated code.
- **Hygiene ratchets & frozen ceilings:** if removing legacy forms lowers a
  tracked hygiene count or touches a file guarded by a size ceiling, check
  whether the repo expects budgets to be tightened (never raised).

## 3. Preservation Register Template

Record every intentionally untouched hit so Phase 4's post-op audit is
auditable at a glance:

```text
Preservation Register (expected post-op survivors):
- corpus/behavior/<legacy-reject>/main.fab — asserts retirement diagnostic EXXXX
- crates/radix-parser/src/legacy_test.rs:42 — unit test verifying legacy form fails closed
- docs/changelog.md — historical release note
```

Any post-op census hit **not** explained by this register is a defect to fix
before commit.
