---
name: cleanliness
description: "Shape implementation code for managed complexity and run read-only cleanliness scans: module boundaries, function and file size, dispatch structure, helper extraction, guard clauses, naming consistency, and control-flow complexity. Use when refactoring code structure for maintainability without changing behavior, especially as a PR tidy commit or scanner filing GitHub issues."
---

# Cleanliness

Shape code for structural maintainability **without changing behavior**.

| Skill | Question |
| --- | --- |
| `correctness` | Does behavior fail? |
| `cleanliness` | Is complexity shaped into clear modules, functions, boundaries, control flow, names, and comments? |
| `housekeeping` | Is the repo hygienic and validated? |

Local per-file subtractive cleanup belongs to `polish`; `cleanliness` is
architectural and structural.

## Modes

| Mode | Use when |
| --- | --- |
| **Update** | Reshape, split, extract, or run a PR tidy commit — behavior-preserving unless user authorizes semantic changes |
| **Read-only** | PR review/audit — report `blocking` or file a deferred GitHub issue (paths, symbols, structural reason, `Done when`) |
| **Scanner** | Bounded read-only repo scan — classify by owning area, dedup against open issues, and file concise GitHub issues without editing code |

## PR Tidy Commit (Inside Factory)

Inside [factory](../factory/SKILL.md#order), cleanliness runs as the final
implementation commit before the PR gate (`<prefix>-tidy` in
[slicer](../slicer/SKILL.md#scope-rules)), scoped to files changed by the PR,
immediate local boundary modules, and tests only when test shape is a
maintainability risk (may restructure tests without altering assertions; adds
none).

- **Allowed (behavior-preserving):** split along repo boundaries; extract
  domain-named helpers; move logic out of routes, facades, closures, or
  dispatch arms; add module boundary and `WHY` comments; rename PR-introduced
  symbols; remove dead code, debug residue, unused imports, stale comments, and
  duplication introduced by the PR.
- **Forbidden:** changing public behavior (if a behavior defect appears during
  tidy, fix it in a separate `red_first: yes` commit, never inside tidy);
  broadening into unrelated pre-existing debt; aesthetic-only churn (`polish`);
  removing compatibility paths/aliases (file a separate issue); treating
  untouched long functions as PR-blocking.
- Out-of-scope structural debt → file a GitHub issue (`gh issue create`) with
  the repo's appropriate cleanup/triage label.

## Default Workflow

1. **Inspect conventions:** read nearby files, module roots, layers, tests, and
   repo docs; follow repo decomposition style.
2. **Map responsibilities:** flag mixed routing, orchestration, validation,
   storage, transformation, rendering, provider calls, and persistence.
3. **Check complexity pressure:** oversized files; functions > ~80 lines (review
   trigger) or > ~150 lines (strong trigger); deep nesting; `if`/`else`
   pyramids; repetitive dispatch; heavy inline closures in match arms; long
   inconsistent names; helpers without domain identity. Repo metrics override
   these defaults.
4. **Check identifier literals:** promote stable identifiers (routes, events,
   modes, provider/dispatch keys, field names, protocol values) to named
   constants; leave ordinary prose inline.
5. **Check signature consistency:** align obvious local drift in related
   function families (receiver/context/auth/id/options/data ordering) without
   launching a repo-wide API migration.
6. **Reshape selectively:** extract around real domain concepts; split on real
   ownership boundaries; keep facades thin; keep useful visual repetition when
   abstraction obscures the pattern.
7. **Add boundary comments:** module charters stating what belongs here and
   elsewhere, plus brief `WHY` notes for non-obvious tradeoffs — never
   line-by-line narration.
8. **Verify unchanged behavior:** run formatter and relevant narrow tests.

## Scanner Mode

Read-only pass when no code diff is authorized:

1. Check active open issues and PRs (`gh issue list`, `gh pr list`) to avoid
   duplicating tracked work or colliding with active PRs.
2. Scan a bounded module/subsystem for concrete structural evidence (mixed
   responsibilities, opaque dispatch, repeated policy, oversized orchestration,
   boundary leakage, change-impeding control flow — never size-only suspicion).
3. Deduplicate against open issues using a stable fingerprint
   (`area + repo + path + symbol + finding type`).
4. File concise, evidence-backed GitHub issues (`gh issue create`) using
   subjects like `[CLEAN][parser] Mixed expression grammar responsibilities`,
   applying the repo's appropriate labels from `gh label list`. Include: `Area`,
   `Path / symbols`, `Evidence`, `Why it matters`, `Suggested boundary`
   *(optional)*, `Done when`, `Validation`, and `Fingerprint`.
5. Stop on scan budget, ownership ambiguity (file/ask owner), or active
   conflicting PRs. Never edit code or weaken gates.

### Rust Structural Census

Dependency-free helper to rank tracked Rust source before a bounded scan
(`<skill-dir>` = install path, e.g. `${CLAUDE_PLUGIN_ROOT}/skills/cleanliness`):

```bash
python3 <skill-dir>/scripts/rust-structure-census.py \
  --repo <repo-root> --path <source-root> [--json] --limit 30
```

Reports file/function size, nested-brace depth, large block closures, large
braced match arms, and module-charter coverage (excludes test/fixture/bench/
example paths unless `--include-tests`; inline `#[cfg(test)]` stays with its
file). Lexical and approximate around macros — inspect every ranked symbol
before filing. Thresholds are review triggers, not budgets or verdicts.

## Favor vs Avoid

- **Favor:** ownership module charters; thin delegating handlers/facades;
  domain-named helpers; short functions with visible phases; guard clauses and
  early returns; consistent argument order within sibling families; match arms
  delegating to named helpers; constants for stable identifier strings; private
  context structs for noisy signatures; dispatch tables or resource modules for
  repetitive matches; `WHY`/invariant comments; focused test helpers.
- **Avoid:** giant orchestration functions masked by phase banners; inline
  business logic or heavy closures inside match arms, iterators, async spawns,
  or transaction wrappers; nested `if`/`else` pyramids; files mixing routing,
  domain, storage, and formatting; meaningless helper soup (`part_1`, `part_2`);
  long prefixed names signaling a missing module; hardcoded protocol strings;
  shuffled sibling signatures; narrating comments; out-of-scope refactors.

## References

- [references/examples.md](references/examples.md) — portable do/don't shapes
  and read-only review phrasing
- [references/rust-generated-code.md](references/rust-generated-code.md) — Rust
  and LLM-generated compiler, backend, and service patterns
- [scripts/rust-structure-census.py](scripts/rust-structure-census.py) — Rust
  structural census
