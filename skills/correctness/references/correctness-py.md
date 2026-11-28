# Python Correctness Lens

Language-specific checklist for [correctness](../SKILL.md). Shared mode rules,
severity scale, output format, ratchet policy, and confidence calibration live
in `SKILL.md`.

## Orient

Inspect `pyproject.toml`/packaging files, Python version, type-checker config,
`AGENTS.md`, error strategy, runtime/framework, module boundaries, and any
hygiene ratchet (`tests/test_hygiene.py` or similar).

## Analysis Checklist

1. **Dynamic typing traps:** `# type: ignore` hiding real errors; `Any` leaking
   through signatures/returns; unchecked external `dict`/`list` indexing;
   unchecked `Optional` / `T | None`; truthiness checks where `0`, `""`, `[]`,
   or `{}` are valid; `==` instead of `is` for `None`/singletons; raw float
   equality without tolerance.
2. **Mutable defaults & late binding:** mutable default arguments (`[]`, `{}`);
   closures capturing loop variables by reference; shared mutable class
   attributes; definition-time default evaluation where call-time was intended.
3. **Error handling:** bare `except:` or silent `except Exception: pass`;
   overly broad `try` scopes; swallowed or uncontextualized exceptions;
   buggy `finally` blocks (e.g. masking exceptions with `return`); unjustified
   `contextlib.suppress`; missing `raise ... from ...` chaining.
4. **Async:** coroutine races on shared state; missing `await`; untracked
   fire-and-forget tasks; broken async context managers/iterators; mishandled
   `asyncio.gather` exceptions; missing timeouts; blocking sync calls on the
   event loop; leaked resources on cancellation.
5. **Data flow & invariants:** unvalidated external dicts/payloads; mishandled
   `dict.get()` `None` returns; edge-case comprehensions; untracked `None`
   propagation; unintended in-place mutation where a copy was expected.
6. **Logic:** integer (`//`) vs float (`/`) division; explicit `str`/`bytes`
   encoding; unsafe string formatting; single-use generator exhaustion; broken
   boolean logic or defaults; inconsistent state on early return.
7. **Resources & lifecycle:** files/sockets/DB connections not closed via
   context managers; missing `try/finally` in `@contextmanager` generators;
   reliance on `__del__`; unwaited subprocesses.
8. **Security at boundaries:** unsanitized SQL; `pickle`/`marshal`/unsafe YAML
   on untrusted data; `eval()`/`exec()` on untrusted input; `subprocess` with
   `shell=True` on user input; hardcoded or logged secrets.
9. **Architecture:** mutable module singletons/globals; boundary violations;
   transport/DB queries leaking into domain logic; circular imports.

## Python Fix Idioms and Verification

- Prefer explicit narrowing over `# type: ignore`; never fix with bare
  `except: pass`; use `None` as sentinel only when absence is meaningful.
- Narrow validation: `pytest path/to/test_file.py` (or repo runner) plus
  configured type checker/linter on touched modules; widen when crossing
  packages. Match repo's colocated or `tests/` layout.
