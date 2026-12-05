# Architecture priorities
- Bound CPU, request body sizes, fan-out and subrequests; define behavior for exhausted budgets and upstream failures.
- Make D1, KV, R2 and Durable Object consistency and tenant partitioning explicit. Validate `wrangler.toml` bindings per environment and plan migrations and secret rotation.
- Test edge auth, CORS and webhook flows with realistic runtime and failure conditions.
