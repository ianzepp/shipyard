# Shipyard Repository Context

## Execution and Isolation Model

- Runner/host sandboxing is owned at the runner boundary (for example `orchestration/runner/Dockerfile`), not via nested containers inside individual stage scripts.
- All orchestration stage scripts (`run-needs-auditor`, `run-needs-cso`, `run-needs-cto`, `run-status-triage`, `run-status-plan`, `run-status-reject`, `run-pass`, etc.) invoke `orchestration/scripts/agent/pi-json` directly as a subprocess with `gh_tokens.scrub_env()` and trusted `origin/main` configuration. Do not require Docker or per-script container runtimes inside stage scripts.
