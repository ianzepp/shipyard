# Security priorities
- Store credentials in Keychain with appropriate accessibility; never put secrets in UserDefaults. Minimize sensitive data in logs and backups.
- Preserve ATS and TLS validation; scrutinize exceptions and custom trust handling.
- Validate WebView navigation and JavaScript bridges, URL schemes and deep-link parameters before privileged actions.
- Review entitlements and privacy manifests for least privilege and accurate data access declarations.
