# Runner environment contract

Shipyard workflows run on a GitHub Actions self-hosted runner. That runner can be a long-lived
host (a "persistent lane") or a disposable container created per job (Fly.io Machines, Kubernetes,
RunPod, and similar). This directory contains a reference disposable image and the contract both
kinds of runner must satisfy.

## Reference image

`Dockerfile` builds a slim Debian image with a non-root `runner` user. It installs only what the
orchestration scripts require:

| Tool | Used for |
|---|---|
| `git` | lane clone, fetch, commit, and push |
| `gh` | every GitHub API call in the orchestration scripts |
| `python3` | `orchestration/scripts/lib` and TOML parsing |
| `ripgrep` (`rg`) | agent and review searches |
| `jq` | workflow and script JSON handling |
| `curl` + `ca-certificates` | HTTPS downloads and API calls |
| `coreutils` (`timeout`, `sha256sum`) | command budgets and checksums |
| Node.js (`NODE_VERSION`, default `22.19.0`) | Node-based agent drivers; Debian's package is too old |
| Actions runner (`RUNNER_VERSION`) | GitHub's `run.sh`, downloaded from `actions/runner` releases |

The image does **not** bake in a model driver. Install only the driver your repository selects
(`pi`, `claude`, `codex`, or a custom `command` wrapper), or mount it into the container at run
time.

### Build

```bash
docker build \
  --build-arg RUNNER_VERSION=2.321.0 \
  --build-arg NODE_VERSION=22.19.0 \
  -t shipyard-runner:local orchestration/runner
```

Both `amd64` and `arm64` are supported through Docker's `TARGETARCH`. To build for another
architecture explicitly:

```bash
docker build --platform linux/arm64 -t shipyard-runner:arm64 orchestration/runner
```

## Disposable JIT mode

The entrypoint supports GitHub's single-use Just-In-Time runner configuration. Before the first
run, initialize the new named volume as root so the image's UID 1000 runner can write to it:

```bash
docker volume create shipyard-lane
docker run --rm --user 0 --entrypoint chown \
  -v shipyard-lane:/lane shipyard-runner:local 1000:1000 /lane
```

This changes only the volume root, not existing files. For an existing lane, ensure its contents
are writable by UID 1000 as well; review ownership before changing it.

Then start the runner:

```bash
docker run --rm \
  -e RUNNER_JITCONFIG="$RUNNER_JITCONFIG" \
  -e LANE_DIR=/lane \
  -v shipyard-lane:/lane \
  -e MODELS_TOML_URL="$MODELS_TOML_URL" \
  -e SHIPYARD_LLM_ENV="$SHIPYARD_LLM_ENV" \
  shipyard-runner:local
```

`RUNNER_JITCONFIG` is the `encoded_jit_config` returned when GitHub registers the runner. Create it
immediately before starting the container:

```bash
RUNNER_JITCONFIG=$(gh api -X POST "repos/$REPO/actions/runners/generate-jitconfig" \
  -f name="shipyard-$(date +%s)" \
  -F runner_group_id=1 \
  -f 'labels[]=self-hosted' \
  -f 'labels[]=shipyard' \
  -f work_folder=_work \
  -q .encoded_jit_config)
```

The entrypoint runs `./run.sh --jitconfig "$RUNNER_JITCONFIG"` and exits when the single job is
finished. If `RUNNER_JITCONFIG` is missing it exits `2` with a clear error instead of starting a
runner that can never register. Treat the JIT config as a secret: it is a one-time credential and
must never be committed or baked into an image.

A persistent lane does not use the entrypoint. It registers once with a normal runner token and
stays online. Both kinds of runner satisfy the same contract below.

## Required environment

| Variable | Required | Purpose |
|---|---|---|
| `RUNNER_JITCONFIG` | Disposable entrypoint only | Single-use JIT registration config passed to `run.sh --jitconfig`. |
| `LANE_DIR` | Recommended | Persistent workspace for reused clones and caches. Workflows default it to `$RUNNER_TEMP/shipyard-lane`; in a disposable container that is ephemeral unless a volume is mounted. |
| `MODELS_TOML` | Optional | Path to a host-provided `models.toml`. `SHIPYARD_MODELS_TOML` is accepted as an alias. |
| `MODELS_TOML_URL` | Optional | HTTPS URL for a shared `models.toml`. Cached under `$RUNNER_TEMP` for the job. `MODELS_TOML_TOKEN`, when set, is sent as a bearer token. |
| `SHIPYARD_LLM_ENV` | Optional | Secret/env channel for provider API keys, base URLs, and proxy settings (see below). |
| `SHIPYARD_TRUSTED_BOTS` | Optional | Comma-separated bot logins treated as trusted automation, in addition to built-in defaults and repo config. |
| `SHIPYARD_GIT_NAME` | Optional | Commit author name for agent commits (default `Shipyard Agent`). |
| `SHIPYARD_GIT_EMAIL` | Optional | Commit author email for agent commits (default `shipyard-agent@users.noreply.github.com`). |

GitHub tokens (`GH_TOKEN`, `GH_READ_TOKEN`, and the App/PAT credentials) are injected by the
workflows per job. Do not bake a long-lived GitHub token into a runner image or runner environment.

## Model configuration

A repository-owned `.github/shipyard/models.toml` is preferred over host-baked provider config. The
runners read it from the lane checkout, so model routes, providers, roles, and budgets travel with
the repository. Set `inherit_runner = true` in that file to merge a runner-local fallback for
values the repository does not override.

When no repository file is present, resolution falls back to:

1. `MODELS_TOML` / `SHIPYARD_MODELS_TOML`, if it names an existing file;
2. `MODELS_TOML_URL` (HTTPS only), cached under `$RUNNER_TEMP`;
3. `$LANE_DIR/../../cache/models.toml`, then `$LANE_DIR/cache/models.toml`;
4. `$XDG_CONFIG_HOME/shipyard/models.toml` or `~/.config/shipyard/models.toml`.

Review jobs read the repository file from `origin/main` rather than the pull request, so a PR
cannot change the model routing or credentials used to review it.

### Provider credentials and proxies

`SHIPYARD_LLM_ENV` injects provider secrets without putting them in `models.toml` or the image. It
accepts either a JSON object or `KEY=value` lines:

```bash
SHIPYARD_LLM_ENV='{"OPENAI_API_KEY":"sk-...","OPENAI_BASE_URL":"https://proxy.example/v1"}'
```

Values are available to the provider mappings in `models.toml` (`api_key_env`, `base_url_env`,
and `env_from`). Shipyard removes `SHIPYARD_LLM_ENV` itself and GitHub tokens before invoking a
driver: keys supplied only through `SHIPYARD_LLM_ENV` reach the driver only when the provider
config maps them, while variables already present in the runner environment are inherited.
Standard `HTTPS_PROXY`, `HTTP_PROXY`, and `NO_PROXY` variables from the container environment are
inherited the same way, or can be supplied through `SHIPYARD_LLM_ENV`.

### Driver CLIs

Each provider in `models.toml` names a `driver`: `pi`, `claude`, `codex`, or `command` (a custom
wrapper script). A runner only needs the CLIs its selected providers use. The reference image ships
Node.js, not the drivers themselves, so add the chosen CLI at build time, install it in the lane, or
mount it into the container.

## Persistent lanes and disposable containers

| | Persistent lane | Disposable JIT container |
|---|---|---|
| Registration | Once, with a runner token | Per job, via `RUNNER_JITCONFIG` |
| Lifetime | Long-lived, reused | One job, then destroyed |
| `LANE_DIR` | Local disk, warm clones | Empty or a mounted volume; cold clones otherwise |
| Driver CLIs | Installed on the host | Installed in the image or mounted |
| Contract | Same tools and environment | Same tools and environment |

Both modes must provide the tools table above, `python3` with TOML support (3.11+), a writable
`LANE_DIR`, and the environment variables the selected model configuration needs.

## Validating the reference image

```bash
bash -n orchestration/runner/entrypoint.sh
python3 orchestration/check
```

The orchestration check compiles the Python tools, runs `bash -n` on every shell script, validates
workflows, and runs the orchestration unit tests.

## Clock deployment

The stateless clock is separate from agent runners: one small VPS can schedule
it every five minutes for many repositories. See the [portable clock guide](../README.md#portable-clock-and-watchdog)
for cron, systemd timer and Docker examples, credentials, repository selection,
and DryDock configuration. Event-driven `status-pick.yml` and
`pr-reconcile.yml` callers plus the clock's safety sweeps replace custom hub
reconciler and polling loops; agent jobs still need their configured runners.
