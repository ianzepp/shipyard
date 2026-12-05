# Review checklist
- Check unsafe memory soundness and IR invariants; test malformed, deeply nested and oversized input for panics and resource exhaustion.
- Verify codegen, FFI and sandbox boundaries with adversarial cases. Check reproducible builds and pinned toolchain inputs.
- Check test integrity: assertions must exercise the changed behavior and generated code, not silently skip or accept failures.
