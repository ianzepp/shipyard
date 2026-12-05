# Security priorities
- Never interpolate untrusted GitHub expressions into shell or scripts; pass values through environment variables and quote them.
- Treat `pull_request_target` as privileged: never check out or execute fork code in that context. Do not run untrusted fork PR code on persistent or privileged self-hosted runners; use isolated ephemeral runners without secrets.
- Grant minimum job-level token permissions; avoid exposing credentials to untrusted steps. Mask and scrub secrets from logs, artifacts and error output.
- Pin third-party actions to verified full commit SHAs and review updates and transitive execution.
