# Fleet allocation for GitHub Actions

This opt-in round-one path replaces the standalone picker for an installation. A single Shipyard deployment owns its database, model policy, private runner capacity, GitHub App identity and repository allowlist. Use separate installations for independent quota pools.

Round one defaults to `round:1`. Apply `agent:t1` before claiming to request `round:1:heavy`, or `agent:t0` to request `round:1:t0` (falling back to `round:1:heavy` when `round:1:t0` is not configured). Priority, release blockers, language rulings, RSI and split labels do not request heavy work. Queue priority and eligibility checks still apply. Changing the selected role before redemption invalidates the pending handoff.

## Prepare the installation

Install the dependencies in `fleet/requirements.txt` in the control plane Python environment. The receiver needs only Python 3.11 or later. Supply short-lived GitHub App authentication through the existing Shipyard forge transport. The picker needs repository configuration, issue, pull request and Actions reads and issue label writes. The gateway needs reads only. Never use an operator account for automated writes. Arrange refresh for long-lived services through the installation's credential provider.

Example installation.toml with fictitious IDs

```toml
gateway = "https://fleet.example.org/v1"
workflow_ref = "ianzepp/shipyard/.github/workflows/shipyard-status-claimed.yml@refs/heads/main"
lanes = 8
batch = 3

[repositories."example/app"]
id = 12345
actor_id = 67890
implement = true
```

Use the immutable numeric repository ID and the numeric user ID of the App bot that applies status:claimed. Register every repository sharing this installation's provider budget. Setting implement to false stops new allocations and unredeemed grants. Its active workflows still count. The lane count is an installation ceiling. GitHub assigns a physical runner through the caller's runs_on labels and runner groups.

Use one local state directory for the gateway and picker. Keep the installation's models.toml on the control host. Restrict the enabled round-one routes to supported gateway protocols before canary deployment. Repository model policies may narrow and reorder approved provider, model and reasoning combinations. Only installation endpoints, budgets and credentials are used.

## Prepare a repository

Keep standalone allocation disabled. In .github/shipyard/config.toml add the endpoint to the existing repo table.

```toml
[repo]
fleet_gateway = "https://fleet.example.org/v1"
```

Generate the caller in a scratch directory and review the status-claimed.yml changes. The generated workflow uses the GitHub [OIDC identity](https://docs.github.com/en/actions/reference/security/oidc) of a self-hosted job on main. Only the claimed caller needs the additional id-token permission. A managed claim without the matching grant fails closed. Existing callers are unchanged unless explicitly migrated.

```sh
./bootstrap example/app --workflows ./generated \
  --fleet-gateway https://fleet.example.org/v1 \
  --runs-on '["self-hosted","example-private"]'
```

Use the generated caller name, run title and reusable workflow reference. Install the reusable workflow on main first. The broker accepts the first attempt of an issue event, verifies the signed audience, issuer, actor, repository, workflow, branch and run, then reads the live GitHub run record and issue. It derives the issue from the run title. A manual dispatch or rerun cannot reuse the grant. A fresh claim is necessary after a failed attempt.

## Exercise and cut over

Serve on loopback behind the installation's HTTPS proxy. Alongside the inference endpoint, forward POST /v1/actions/claim and /v1/actions/close with bearer authorization, without logging headers or bodies. The broker needs outbound access to GitHub and its signing key service. The runner receives the session through a private file removed when its worker exits. No model credentials, grants or OIDC tokens belong in workflow inputs.

```sh
fleet() {
  ./shipyard fleet --models /etc/shipyard/models.toml --state /var/lib/shipyard/sessions "$@"
}
fleet preflight --role round:1 --role round:1:heavy
fleet serve --installation /etc/shipyard/installation.toml
```

Run a single picker pass in a separate process. The default copies the ledger into a temporary database and performs no GitHub writes. The state directory and lock can be initialized. The apply flag is the only write mode.

```sh
fleet pick --installation /etc/shipyard/installation.toml
fleet pick --installation /etc/shipyard/installation.toml --apply
fleet status
```

Start with one isolated repository and one lane. Verify the dry-run order, repository trust and drain mode. Disable the previous allocator before the first write. Check that exactly one reservation exists before the label event, that the assigned route serves the first request, and that the job closes its grant. An active agent.yml run titled Agent #N reserves a lane and blocks that issue. The picker leaves one slot free per such run under every applicable provider, model and role cap because its route is unknown. Other unaccounted workflows stop the pass. A failed write revokes the allocation. A pending reservation expires after ten minutes. A subsequent apply pass can release an unredeemed claim after checking the latest label event, actor, timestamp and human ownership. Bound grants expire at the session budget even if a worker disappears. The existing reconciler retains responsibility for post-start failures and retries.

For rollback, stop applying fleet picks, drain active work, restore the previous caller and remove the repository opt-in before resuming the old allocator. Do not run two writers for the same pool.

## Private networks and multiple GitHub Apps

For direct TLS on a private IPv4 interface, pass `serve --listen 192.168.10.2 --tls-cert fullchain.pem --tls-key key.pem`. Restrict inbound access to runner networks. The certificate must match the configured gateway hostname. Install only the public CA certificate in `~/.config/shipyard/fleet-ca.pem` on each runner using a private CA. The receiver uses it for gateway calls and sets NODE_EXTRA_CA_CERTS for Pi. GitHub identity requests use normal system trust. Restart the gateway after certificate rotation.

For installations with separate App identities per organization, both serve and pick accept `--transport module_name`. Install the trusted module on the controller Python path. Its github(path, *, data=None, pages=False, delete=False) function must return parsed JSON, return a list of pages for paginated reads, raise on errors including HTTP status, and authenticate writes as the registered App. Use the same module for both commands. Keep this module outside managed checkouts.

Set an optional positive `lanes` ceiling inside a repository entry for a dedicated runner pool. Pending claims count against both ceilings. Queued workflows older than ten minutes suspend new allocations for that repository. Unaccounted running work still defers the fleet pass.

The transport module may also expose `enabled(repo)` for external pause and drain controls and `held(provider, model, policy)` for shared quota holds. Both checks run during selection and again before a pending grant is issued. A held reservation cannot change models at redemption.

For a public repository, set the caller input `fleet_gateway` to `${{ vars.SHIPYARD_FLEET_GATEWAY }}` and store the exact HTTPS URL as an Actions variable. Set the TOML value to `sha256:` followed by the lowercase SHA-256 hex digest of that URL without a trailing newline. The picker, broker and worker all validate the pin. This avoids publishing the literal address in source. A digest does not protect a secret.

## Author intake

Add an optional table to installation.toml to send issues from a trusted GitHub user to the normal label-driven triage workflow. Use the numeric GitHub user ID, independent of account renames.

```toml
[intake]
author_id = 123456
grace_minutes = 15
```

Run `fleet intake --installation installation.toml` with the same global models, state and transport options as the picker. Preview is the default. Schedule with `--apply` alongside the picker after verifying the preview. The installation batch limit applies separately to intake. Existing backlog is eligible, oldest first. Age is measured from creation and must strictly exceed the grace period. Editing the description does not restart the clock.

Only open, unlocked, unassigned, unlabeled leaf issues without dependency holds or linked open work qualify. Any label or assignment keeps an issue out while present. The pass rechecks live issue state, respects repository drain and triage switches, and only adds `status:triage`. A repository must have its triage workflow installed. No intake occurs without the table.
