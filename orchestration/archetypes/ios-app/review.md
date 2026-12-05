# Review checklist
- Verify secrets use Keychain rather than UserDefaults; inspect logs and backups for PII or credentials.
- Check ATS exceptions and TLS trust, WebView navigation/bridges and URL-scheme/deep-link validation with hostile inputs.
- Review entitlement scope and privacy manifests, including third-party SDK declarations and changes.
