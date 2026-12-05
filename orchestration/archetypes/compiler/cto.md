# Architecture priorities
- Specify invariants across IR transformations, codegen and FFI; preserve memory safety and sandbox boundaries.
- Make builds deterministic and inputs explicit, including toolchain versions and generated artifacts.
- Maintain parser fuzzing, regression and differential tests; ensure tests exercise generated output rather than merely successful compilation.
