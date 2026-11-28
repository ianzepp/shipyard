# Rust Hygiene Ratchet

Install at `tests/hygiene.rs` so it participates in `cargo test`.

## Requirements

- Scan production Rust source under `src/` (exclude `*_test.rs` and
  `*.test.rs`).
- Encode each smell as a monotonic budget constant (initialize to current
  production count; only lower, never raise).
- Print `file:line` hits when a budget is exceeded.
- **Required baselines:** `.unwrap()`, `.expect(`, `panic!(`, `unreachable!(`,
  `todo!(`, `unimplemented!(`.
- **Optional extras:** `let _ =`, `.ok()`, `#[allow(dead_code)]`.
- **Structural test-boundary guard** *(when the repo uses separate test files —
  see [test-boundary-hygiene.md](test-boundary-hygiene.md))*: forbid inline
  `#[cfg(test)] mod tests { ... }`, `#[test]`, `#[tokio::test]`, and
  `#[rstest]` in production files (only path-only `#[cfg(test)] #[path = "..."]
  mod tests;` is allowed). In repos using idiomatic inline `#[cfg(test)]`
  modules, omit the structural check and strip `#[cfg(test)]` blocks before
  counting production budgets.

## Starter Template

```rust
#![allow(clippy::absurd_extreme_comparisons)]

use std::fs;
use std::path::Path;

const MAX_UNWRAP: usize = 0;
const MAX_EXPECT: usize = 0;
const MAX_PANIC: usize = 0;
const MAX_UNREACHABLE: usize = 0;
const MAX_TODO: usize = 0;
const MAX_UNIMPLEMENTED: usize = 0;
const MAX_INLINE_TEST_MODULES: usize = 0;
const MAX_TEST_ATTR_IN_PRODUCTION: usize = 0;

struct SourceFile {
    path: String,
    content: String,
}

fn source_files() -> Vec<SourceFile> {
    let mut files = Vec::new();
    collect_rs_files(Path::new("src"), &mut files);
    files
}

fn collect_rs_files(dir: &Path, out: &mut Vec<SourceFile>) {
    let entries = fs::read_dir(dir).unwrap_or_else(|e| panic!("read_dir {}: {e}", dir.display()));
    for entry in entries.flatten() {
        let path = entry.path();
        if path.is_dir() {
            collect_rs_files(&path, out);
        } else if path.extension().is_some_and(|ext| ext == "rs") {
            let name = path.file_name().unwrap_or_default().to_string_lossy();
            if name.ends_with("_test.rs") || name.ends_with(".test.rs") {
                continue;
            }
            let content = fs::read_to_string(&path)
                .unwrap_or_else(|e| panic!("read {}: {e}", path.display()));
            out.push(SourceFile { path: path.to_string_lossy().into_owned(), content });
        }
    }
}

fn find_hits(files: &[SourceFile], pattern: &str) -> Vec<String> {
    let mut hits = Vec::new();
    for file in files {
        for (idx, line) in file.content.lines().enumerate() {
            if line.contains(pattern) {
                hits.push(format!("{}:{}: {}", file.path, idx + 1, line.trim()));
            }
        }
    }
    hits
}

fn assert_budget(files: &[SourceFile], pattern: &str, max: usize) {
    let hits = find_hits(files, pattern);
    assert!(
        hits.len() <= max,
        "{pattern} budget exceeded ({}/{max}):\n{}",
        hits.len(),
        hits.join("\n")
    );
}

#[test]
fn banned_pattern_budgets() {
    let files = source_files();
    assert_budget(&files, ".unwrap()", MAX_UNWRAP);
    assert_budget(&files, ".expect(", MAX_EXPECT);
    assert_budget(&files, "panic!(", MAX_PANIC);
    assert_budget(&files, "unreachable!(", MAX_UNREACHABLE);
    assert_budget(&files, "todo!(", MAX_TODO);
    assert_budget(&files, "unimplemented!(", MAX_UNIMPLEMENTED);
}

#[test]
fn test_boundary() {
    let files = source_files();
    let mut inline_mods = Vec::new();
    let mut test_attrs = Vec::new();
    for file in &files {
        for (idx, line) in file.content.lines().enumerate() {
            let trimmed = line.trim();
            if trimmed.contains("#[test]")
                || trimmed.contains("#[tokio::test]")
                || trimmed.contains("#[rstest]")
            {
                test_attrs.push(format!("{}:{}: {trimmed}", file.path, idx + 1));
            }
            if trimmed.starts_with("mod tests") && trimmed.contains('{') {
                inline_mods.push(format!("{}:{}: {trimmed}", file.path, idx + 1));
            }
        }
    }
    assert!(
        inline_mods.len() <= MAX_INLINE_TEST_MODULES,
        "inline test modules ({}/{MAX_INLINE_TEST_MODULES}):\n{}",
        inline_mods.len(),
        inline_mods.join("\n")
    );
    assert!(
        test_attrs.len() <= MAX_TEST_ATTR_IN_PRODUCTION,
        "test attrs in production ({}/{MAX_TEST_ATTR_IN_PRODUCTION}):\n{}",
        test_attrs.len(),
        test_attrs.join("\n")
    );
}
```

Run `cargo test --test hygiene` immediately after adding the file.
