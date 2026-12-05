# Security priorities
- Authenticate and authorize every operation and object; test IDOR across tenants and roles.
- Use parameterized SQL, avoid shell execution and escape or sandbox templates; validate inputs at trust boundaries.
- Restrict outbound destinations and redirects against SSRF. Keep PII, tokens and secrets out of logs and errors.
- Apply rate limits to sensitive and expensive endpoints; audit dependencies, lockfiles and provenance for supply-chain risk.
