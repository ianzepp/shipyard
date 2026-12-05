# Review checklist
- Trace untrusted expressions through shell, scripts and action inputs; check quoting and injection resistance.
- Check event choice and checkout provenance, especially `pull_request_target`; verify fork PRs cannot reach secrets, write tokens or persistent self-hosted runners.
- Verify explicit least-privilege workflow/job permissions, secret redaction, and full-SHA action pins. Check artifacts and caches crossing trust boundaries.
