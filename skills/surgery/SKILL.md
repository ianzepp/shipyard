---
name: surgery
description: Execute exhaustive, zero-missed-item, minimal-diff repo-wide rework — syntax and operator migrations, keyword or API retirements, diagnostic and locale sweeps, and mechanical token replacements without formatter churn.
---

# Surgery

Perfection-oriented, exhaustive, minimal-diff rework across an entire
repository: syntax and operator migrations, symbol or keyword retirements,
diagnostic/locale sweeps, and contract renames where **one missed site breaks
the build or leaves stale drift** and **collateral formatting churn bloats PR
review**.

| Skill | Question |
| --- | --- |
| `surgery` | Did every targeted site across every surface transform cleanly, with zero missed survivors and zero collateral churn? |
| [cleanliness](../cleanliness/SKILL.md) | Is code complexity shaped into clear modules, boundaries, and control flow? |
| [polish](../polish/SKILL.md) | Can each changed primary file be made leaner and clearer one commit at a time? |
| [housekeeping](../housekeeping/SKILL.md) | Is the repo free of periodic dependency, boundary, and pattern debt? |
| [consequences](../consequences/SKILL.md) | What is the read-only forward blast radius before we commit to a change? |

## Non-Negotiable Invariants

1. **Closed-world accounting:** every candidate match across every repository
   surface is explicitly classified as `migrate`, `regenerate`, or
   `preserve (<reason>)`. Zero unexamined buckets, zero "probably covered."
2. **Minimal-diff purity (ban formatter churn):** never run whole-file
   autoformatters (`faber format`, `prettier`, `rustfmt`, `gofmt`, `black`)
   over migrated files solely to switch targeted syntax. Edit exact token
   spans so diff size stays proportional to transformed sites and `git blame`
   stays clean.
3. **Syntax-aware over blind regex:** prefer a lexer-, parser-, or token-aware
   deterministic script (dry-run + per-file report first) over raw `sed` or
   blanket find-and-replace. Inspect mixed or ambiguous surfaces (comments,
   prose, embedded test strings, multi-locale files) explicitly.
4. **Lock-in as completeness oracle:** when retiring a legacy form, flip the
   parser, compiler, linter, or hygiene ratchet to reject the old form before
   finishing so the toolchain itself proves zero live survivors remain.
5. **Post-op zero-survivor audit:** re-run the exact census scanner against the
   modified tree and require **0 unaccounted survivors** plus a clean
   diff-purity check before committing.

## Operating Procedure

| # | Phase | Exit Gate |
| --- | --- | --- |
| 0 | **Surgical Contract** | Exact targets, replacements, lookalike disambiguation rules, preservation zones, and churn ban written down before editing |
| 1 | **Closed-World Census** | Every surface class scanned; every hit accounted for as `migrate`, `regenerate`, or `preserve (<reason>)` |
| 2 | **Precision Execution** | Dry-run verified first; uniform surfaces transformed via token-exact script; ambiguous surfaces edited with direct inspection |
| 3 | **Lock-In & Regeneration** | Legacy form retired in compiler/linter/ratchet (if in scope); derived artifacts regenerated cleanly without raising size ceilings |
| 4 | **Post-Op Audit** | Re-run census → `0` unaccounted survivors; run `scripts/diff-purity.py` → zero formatter churn and zero unexplained collateral edits |
| 5 | **Verify & Report** | Narrow repo-native checks + static gates green; terse operative report attached to commit/PR |

### Phase 0 — Surgical Contract

Before touching any file, pin down five items against live code:

- **Target set:** every spelling, glyph, alias, and locale variant to transform
  (never assume English-only when a repo carries localized surfaces).
- **Replacement rule:** exact output tokens, spacing, and precedence/parenthesis
  preservation rules (e.g. does substituting an operator change binding power?).
- **Lookalike & compound guards:** forms that contain the target token as a
  substring or prefix and must *not* be corrupted (e.g. `not is` during a unary
  prefix `not` migration, string literals, comments, identifiers).
- **Preservation register:** files or blocks that *must* retain the legacy form
  (negative/diagnostic tests asserting the retirement error, historical
  changelogs, migration/compat fixtures).
- **Derived-artifact policy:** which generated files (`grammar/`, schemas,
  matrices) are regenerated via their canonical generator vs edited by hand.

### Phase 1 — Closed-World Census

Sweep every surface class listed in
[references/surface-checklist.md](references/surface-checklist.md). Do not stop
at primary source files — embedded source strings in compiler unit tests,
snapshot/compat JSON, locale packs, grammar sources, scripts, and agent skills
are where missed items hide.

Record the census counts per surface before editing:

```text
Surface                    | Hits | Migrate | Preserve | Notes
---------------------------|------|---------|----------|------
Primary source / stdlib    |  ... |     ... |      ... |
Corpus / fixtures          |  ... |     ... |      ... |
Embedded strings in tests  |  ... |     ... |      ... |
Snapshots / golden JSON    |  ... |     ... |      ... |
Grammar / schemas / specs  |  ... |     ... |      ... |
Locales / diagnostics      |  ... |     ... |      ... |
Docs / skills / scripts    |  ... |     ... |      ... |
```

### Phase 2 — Precision Execution

- **High-volume uniform surfaces:** write a small, reversible, dry-run-capable
  script (e.g. Python) that respects comments, string literals, raw strings,
  and compound lookalikes (or consumes the repo's own lexer/tokenizer when
  available). Run `--dry-run` first, review the hit summary and sample diffs,
  then apply in place. Delete temporary scratch scripts before staging (or keep
  them outside the repo tree).
- **Ambiguous or mixed surfaces:** inspect and edit directly — especially
  embedded test snippets inside host-language tests, diagnostic expectation
  strings, locale packs, and prose docs/skills.
- **Zero collateral edits:** do not rewrap untouched lines, reorder imports,
  normalize quotes, or run whole-file formatters over migrated files. If a
  file's own language tests/linters require formatting (e.g. Rust compiler
  files modified for lock-in), format *only* those compiler files — never bulk-
  migrated corpus or library files.

### Phase 3 — Lock-In & Derived Regeneration

- When retiring legacy syntax, tokens, or APIs, update the lexer/parser/emitter
  (or add/tighten a hygiene ratchet) so legacy spellings now fail closed with
  the specified diagnostic.
- Update emitter/formatter defaults to emit the canonical form unconditionally
  when the transition window closes.
- Regenerate strictly derived outputs (grammar docs, index tables, registries)
  using the repo's generator and verify frozen file-size or ratchet ceilings
  were not violated.
- Update repo skills/docs to describe current canonical behavior cleanly (no
  stale "previously X" narration unless the doc is explicitly a migration
  guide).

### Phase 4 — Post-Op Zero-Survivor & Diff-Purity Audit

1. **Zero-survivor check:** re-run the Phase 1 census scanner across the full
   working tree. Every surviving match must correspond to an entry in the
   Phase 0 preservation register. Investigate and resolve any unexpected hit
   immediately.
2. **Diff-purity check:** run the bundled diff-purity auditor against migrated
   paths (`<skill-dir>` is this skill's install path, e.g.
   `${CLAUDE_PLUGIN_ROOT}/skills/surgery`):

```bash
python3 <skill-dir>/scripts/diff-purity.py \
  --repo <repo-root> \
  --path <migrated-dir-or-file> \
  --expect-removed '<target-regex>' \
  --expect-added '<replacement-regex>' \
  --strict
```

Inspect every flagged file:
- **Whitespace-only hunks:** revert immediately.
- **Non-zero net line delta (`added != deleted`) on pure token swaps:** verify
  it is intentional (e.g. an added test case), not formatter rewrapping.
- **Unmatched hunks** (changed lines matching neither `--expect-removed` nor
  `--expect-added`): confirm each is a required semantic adjustment or revert
  as collateral drift.

### Phase 5 — Verification & Operative Report

Run the repo's targeted tests, static gates, hygiene ratchets, and changed-file
checks (never weaken tests or raise ratchet budgets to get green).

Keep the closing report compact:

1. `Contract` — exact transform + preservation exclusions
2. `Census` — pre-op hits vs migrated vs preserved vs `0` unaccounted survivors
3. `Lock-In` — parser/compiler/ratchet enforcement landed (or `n/a`)
4. `Diff Purity` — `diff-purity.py` result (files touched, net line delta, `0`
   whitespace-only hunks)
5. `Verification` — exact commands executed and pass counts

## One Agent or Many

| Surface Shape | Single Agent | Parallel Shards |
| --- | --- | --- |
| Uniform mechanical sweep (corpus, stdlib) | One dry-run-verified token-aware script | Prefer one deterministic script over parallel edits |
| Large mixed/ambiguous surface (tests, docs, locales) | Ordered surface-by-surface sweep | Disjoint file-set shards with identical Surgical Contract; coordinator runs Phase 4 zero-survivor + diff-purity audit over the merged tree |
| Lock-in + migration together | Migrate surfaces first (or dry-run), apply lock-in, let compiler verify zero survivors | Lock-in on coordinator branch after shards land, followed by unified post-op audit |

## Anti-Patterns

Running a whole-file autoformatter over migrated files; blind `sed` / global
regex without comment/string/lookalike guards; checking only `src/` while
missing embedded test strings, snapshots, locales, grammar, or skills; leaving
a "probably none left" surface unscanned; weakening diagnostic tests instead of
classifying intentional legacy fixtures in the preservation register; committing
temporary migration scripts into the repo; claiming completion before re-running
the census and diff-purity audit.

## References

- [references/surface-checklist.md](references/surface-checklist.md) — full
  surface taxonomy, lookalike/context traps, and preservation-register template
- [scripts/diff-purity.py](scripts/diff-purity.py) — deterministic diff auditor
  for formatter churn, whitespace-only hunks, and collateral edits
