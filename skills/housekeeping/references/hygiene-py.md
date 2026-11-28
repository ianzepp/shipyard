# Python Hygiene Ratchet

Install at `tests/test_hygiene.py` so it runs with `pytest`.

## Requirements

- Scan production `.py` files only (exclude `test_*.py`, `*_test.py`, `tests/`,
  `.git/`, `.venv/`, `venv/`, `build/`, `dist/`, `__pycache__/`).
- Enforce test boundary (no `def test_` / `async def test_` in production).
- Encode each smell as a monotonic budget constant (initialize to current
  production count; only lower, never raise).
- Print `file:line` hits when a budget is exceeded.
- **Required baselines:** `print(`, `# type: ignore`, `# noqa`,
  `except Exception:`.
- **Optional extras:** bare `except:`, `typing.Any`, `eval(` / `exec(`.

## Starter Template

```python
from __future__ import annotations

import re
from pathlib import Path

SKIP_DIRS = {".git", ".venv", "venv", "build", "dist", "__pycache__", "tests"}

MAX_PRINT = 0
MAX_TYPE_IGNORE = 0
MAX_NOQA = 0
MAX_EXCEPT_EXCEPTION = 0


def _source_files() -> list[Path]:
    root = Path(__file__).parent.parent
    files: list[Path] = []
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]):
            continue
        if p.name.startswith("test_") or p.name.endswith("_test.py"):
            continue
        files.append(p)
    return files


def _find_hits(files: list[Path], rx: re.Pattern[str]) -> list[str]:
    hits: list[str] = []
    for path in files:
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if rx.search(line):
                hits.append(f"{path}:{lineno}: {line.strip()}")
    return hits


SOURCE_FILES = _source_files()


def test_no_inline_tests_in_production() -> None:
    hits = _find_hits(SOURCE_FILES, re.compile(r"^\s*(?:async\s+)?def\s+test_"))
    assert not hits, "inline tests in production:\n" + "\n".join(hits)


def test_print_budget() -> None:
    hits = _find_hits(SOURCE_FILES, re.compile(r"\bprint\("))
    assert len(hits) <= MAX_PRINT, f"print() budget exceeded ({len(hits)}/{MAX_PRINT}):\n" + "\n".join(hits)
```

Mirror `test_print_budget` for `# type: ignore`, `# noqa`, and
`except Exception:`. Narrow the root if tooling/vendored directories exist,
and document intentional framework `# noqa` budgets inline. Run
`pytest tests/test_hygiene.py` first, then the relevant test suite.
