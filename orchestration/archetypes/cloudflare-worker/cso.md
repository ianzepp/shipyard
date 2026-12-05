# Security priorities
- Enforce tenant authorization on every D1 query, KV/R2 key and Durable Object access; prevent cross-tenant reads, writes and cache collisions.
- Review `wrangler.toml` bindings and environments for unintended access; keep secrets in secret storage, not config or logs.
- Verify JWT signature, issuer, audience and expiry; secure session cookies, CORS allowlists and CSRF defenses for credentialed requests.
- Restrict outbound URLs and redirects to prevent SSRF; verify webhook signatures over raw bodies, with replay protection before processing.
