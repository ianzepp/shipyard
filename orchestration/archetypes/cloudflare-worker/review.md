# Review checklist
- Trace tenant identity into D1, KV, R2 and Durable Objects, including caches and object names; test cross-tenant denial.
- Check `wrangler.toml` bindings and secret handling, JWT/session validation, CORS and CSRF, SSRF controls and raw-body webhook signature/replay checks.
- Exercise CPU and subrequest budgets, oversized input, upstream errors and environment-specific bindings.
