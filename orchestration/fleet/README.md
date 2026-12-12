# Installation sessions

See [GitHub Actions allocation](actions.md) for the optional managed picker and workflow handoff.

The installation runs the gateway and allocator on one machine with one local SQLite database. Give each installation its own private state directory and provider budgets. All allocators sharing a provider quota must use the same database. Existing repository and hub allocators do not consult this database. Use isolated capacity during evaluation.

This path is opt-in for the Pi implementer. It does not automatically convert GitHub Actions jobs, role workflows or existing native drivers. A job without a session file retains local resolution.

## Run a session

Run `./shipyard fleet --models /etc/shipyard/models.toml preflight` to inspect implementation roles without creating state or making provider calls. Repeat `--role` to select individual roles. An empty selection or an incompatible driver, protocol or endpoint returns a nonzero exit. This checks routing compatibility only. It cannot confirm upstream behavior or credential validity.

Run these commands from the installed orchestration directory. Use an installation-owned unified models.toml with explicit gateway URLs, provider slots and round roles. Keep provider credentials on the gateway host. The gateway reads api_key_file or api_key_env. The configuration file is reread at grant and admission time. Update it atomically.

```sh
fleet() {
  ./shipyard fleet --models /etc/shipyard/models.toml --state /var/lib/shipyard/sessions "$@"
}
fleet serve --port 8118
```

The server binds to 127.0.0.1. For remote workers put a private HTTPS endpoint in front of it. Forward only POST /v1/chat/completions, disable response buffering and request logging, and preserve bearer authorization. The server expects a Content-Length and a body up to 16 MiB. It accepts one active request per session.

From another terminal with the same fleet function, dispatch a job after checking the repository, issue, run and lane. The example assumes an installation-owned remote launcher that has prepared a workspace, provides the job environment and calls the standard implementer.

```sh
fleet dispatch --job 'example/app#55@100' --role round:1 \
  --gateway https://inference.example.org/v1 -- \
  ssh worker-01 /opt/shipyard/orchestration/shipyard receive -- /opt/worker/run-job
fleet status
```

The receiver needs REPO, ISSUE and RUN_ID or GITHUB_RUN_ID in its environment **before** receive starts. The launcher must stay attached until the run finishes. Use a trusted command and a private transport. The orchestrator supplies the grant on stdin and inherits only PATH, HOME, LANG and SSH_AUTH_SOCK into the transport. Never run repository code directly as the transport on the control host. The receiver uses a temporary private file and removes it on normal exit. The dispatcher revokes the grant in a finally block. A hard crash leaves a reservation until its budget expires.

For a supervisor managing its own delivery and cleanup, use `fleet allocate --job 'example/app#55@100' --gateway https://inference.example.org/v1 --grant /private/job-100`. Pass the file through a confidential job-specific channel, set SHIPYARD_SESSION_FILE to its absolute path, then remove it and run `fleet revoke SESSION_ID`. The file is a bearer capability. Never place it in checkout content, workflow inputs, artifacts, logs or command arguments. The session ID shown in status cannot authorize inference. The job check prevents accidental mismatches. A worker holding the grant can use it until revocation or expiry.

## Routing and recovery

- The allocator reserves one provider and model under a SQLite write transaction. It checks the installation flow switches, candidate order, provider caps, model limits, active grants and quota holds. One issue can hold only one live reservation. Different repositories share the same counters.
- The runner uses Pi's shipyard/default selector. Pi sends model default on the wire. The gateway replaces routing and reasoning fields from the reservation and constructs an upstream request. It supports streaming text and function calls over openai-completions and openai-responses. Media, native CLI drivers and provider-specific extensions are outside this path. Unsupported drivers fail explicitly.
- The gateway records attempts, provider outcomes and reported token counts. Status returns the latest 100 rows. A 429 closes the grant and holds that provider for hold_min minutes (default five). A fresh dispatch may use the next eligible provider. The gateway never replays a stream. Revocation blocks new requests. It does not cancel a provider request already underway.
- Test with `SHIPYARD_TEST_PI=1 python3 -m unittest test_fleet` from orchestration. This uses real Pi with temporary local HTTP fixtures, without contacting a paid provider.

Before production cutover, integrate job delivery with the trusted Actions launcher, verify installation and repository policy parity, account for legacy workload, and test the chosen provider endpoints with real multi-turn tool calls. Keep exactly one writer per responsibility during cutover. See issue #168.
