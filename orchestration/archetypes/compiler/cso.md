# Security priorities
- Audit unsafe memory operations and invariants for soundness, including aliasing, lifetimes and integer overflow.
- Bound parser recursion, allocations and execution on malformed inputs; prevent panics and denial of service.
- Examine generated code, FFI and sandbox boundaries for privilege escape or untrusted code execution. Verify toolchain and dependency provenance.
