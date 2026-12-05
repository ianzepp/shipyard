# Review checklist
- Test authentication and object-level authorization, including cross-user and cross-tenant IDOR.
- Trace input to SQL, commands, templates and outbound URLs; verify injection and SSRF defenses, including redirects.
- Check logs and errors for PII/secrets, rate limits for costly paths, and dependency pins and provenance.
