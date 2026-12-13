# Shipyard Orchestration

Reusable, org-agnostic GitHub Actions workflows and pipeline scripts for turning GitHub issues into reviewed, merged pull requests across any organization or repository.

> Looking for an agent-executable onboarding runbook? See [`skills/onboard/SKILL.md`](../skills/onboard/SKILL.md).

## Operator-only ignore label

`status:ignore` is exclusively managed by operators. Shipyard and its agents must never add or remove it, process or mutate an issue carrying it, or dispatch work for it.

## Forge REST API

`orchestration/shipyard api` is the forge abstraction seam used by orchestration
scripts and bootstrap. With no `SHIPYARD_API_URL`, it delegates REST requests to
`gh api` (GitHub by default). Set `SHIPYARD_API_URL` to the base API URL of a
GitHub-REST-compatible private forge or local test server to redirect requests;
set `SHIPYARD_API_TOKEN` for its bearer token (otherwise `GH_TOKEN` is used).
Read-token routing can use `GH_READ_TOKEN` and falls back to the write token on
permission errors. Treat these tokens as secrets. The redirect supports the
`shipyard api` flags used by the scripts and uses local `jq` for `-q` filters.

## Reusable Workflows (`.github/workflows/shipyard-*.yml`)

| Workflow | Trigger Pattern | Purpose |
|---|---|---|
| `shipyard-status-triage.yml` | `issues: [labeled]` (`status:triage`) | Triage against `main` + open issues; routes to `status:ready`, `status:plan`, `needs:judge`, `needs:cto`, `status:parked` + `needs:human`, or closed |
| `shipyard-status-plan.yml` | `issues: [labeled]` (`status:plan`) | Single-pass spec clarification delta in `<!-- plan -->` body block → `status:ready` |
| `shipyard-status-ready.yml` | `issues: [labeled]` (`status:ready` + `status:auto`/`p0`/`p1`) | Deterministic zero-LLM promotion to `status:pick` |
| `shipyard-status-pick.yml` | `issues: [labeled, closed]`, `pull_request: [closed]`, dispatch | Event-driven slot allocation from `status:pick` to `status:claimed`, waking newly unblocked work |
| `shipyard-status-stuck.yml` | `pull_request: [labeled]` (`status:stuck`) / dispatch | Guarded, read-only model diagnosis and one-shot managed PR recovery |
| `shipyard-status-claimed.yml` | `issues: [labeled]` (`status:claimed`) | Event-driven round-1 implementation on an agent lane |
| `shipyard-agent.yml` | `workflow_dispatch` | Follow-up implement / fix / merge / part rounds |
| `shipyard-pr-review.yml` | `pull_request` | Blocking findings hold the PR. Follow-ups create issues labeled `status:triage`. Suggestions stay on the PR. |
| `shipyard-needs-cso.yml` | `issues: [labeled]` (`needs:cso`) | Security ruling and automated routing |
| `shipyard-needs-cto.yml` | `issues: [labeled]` (`needs:cto`) | Binding technical ruling + automated routing |
| `shipyard-needs-judge.yml` | `issues: [labeled]` (`needs:judge`) | Binding review-dispute adjudication on failed PRs |
| `shipyard-status-reject.yml` | `issues: [labeled]` (`status:reject`) | Reviews `no-change-open` agent rejections + scrubs illegal `Done when` items |
| `shipyard-needs-auditor.yml` | `issues: [labeled]` (`needs:auditor`) or dispatch | Read-only research of an issue-defined scope, followed by a report and close |
| `shipyard-needs-compact.yml` | `issues: [labeled]` (`needs:compact` / long `needs:human`) | Compacts noisy issues into clean replacements preserving dependency edges |
| `shipyard-needs-cso.yml` | `issues: [labeled]` (`needs:cso`) or `workflow_dispatch` | Threat-model-first security audit and private disclosure |
| `shipyard-needs-ceo.yml` | `issues: [labeled]` (`needs:ceo`) | Repo-wide pipeline health & backlog orchestration pass |
| `shipyard-pr-audit.yml` | `workflow_dispatch` | Holistic post-merge PR audit against live `main` |
| `shipyard-pr-reconcile.yml` | `workflow_call` (via `pr-reconcile.yml` caller) | Event-driven reconcile of open managed PRs: squash-merge passing PRs, retry failing checks, bounce at round limits |

### PR review follow-ups

Review follow-ups keep `status:triage` while their source PR is open. After merge or closure, the hub reconciler or standalone Shipyard clock recovers the queued issue on its normal stage recovery sweep. For installations without a recovery sweep, dispatch `status-triage.yml` with the issue number after closure. Review follow-ups do not receive `status:auto` or `status:pick` at creation.

### Read-only research

Label an issue `needs:auditor` (or dispatch `needs-auditor.yml` with its number) to investigate a PR, code area, pattern, or open issues. The standard bootstrap includes this caller. Public-repository triggers and issue authors must be trusted. The runner snapshots the issue thread, referenced issues/PRs and bounded indexes, then runs a credential-scrubbed model with read-only tools. On success it posts a report, closes the issue as completed, then removes the label; on model/output failure it posts a failure note before removing the label and leaves the issue open. If posting the failure note or closing fails, the queue label is preserved. References default to 30 (configure with `AUDITOR_MAX_REFS`); coverage limitations are recorded in the prompt and report. For public repositories, reports must not disclose raw unpatched exploits, secrets, or step-by-step reproduction details: summarize sensitive findings at a high level and route them to `needs:cso` for private escrow/advisory handling. Public comments receive best-effort token redaction, not a substitute for review. No code or follow-up issues are created. Set `AUDITOR_ROLE` to override model selection; otherwise enabled roles are tried in order `auditor`, `pr-audit`, `cto`, `pr-review`. Optional `auditor` prompt overlays come from `origin/main` and cannot override safety rules.

## Stuck PR recovery

The standard `status-stuck.yml` caller invokes recovery when an open same-repo PR is
labeled `status:stuck`, or manually by PR number. On public repositories both the
actor and PR author must be trusted bots or collaborators with write access. Forks,
drafts, unmanaged or assigned PRs, and PRs already labeled `needs:human` are skipped.
Configure `SHIPYARD_TRUSTED_BOTS` (or `[repo].trusted_bots`) for the App's bot login,
so its outcome comments can be recognized on later runs.

The model sees bounded diff and issue context, has read-only tools and no GitHub
tokens, and chooses merge, close, unblock-issue, or needs-human. `STUCK_ROLE` can
select a model role; otherwise an enabled `stuck` role is used, falling back to
`pr-review`. Merge is rechecked against the current head, mergeability, checks,
hardware and issue gates and uses a SHA-pinned squash merge. Issue unblocking
also requires a fresh open, unassigned, ungated issue. A guard failure or invalid
model response escalates to `needs:human`, retaining `status:stuck`. Trusted
`<!-- stuck-outcome:` comments prevent another automatic attempt; remove neither
label nor marker as a way to silently retry without human investigation.

## Shared execution policy

See [installation sessions](fleet/README.md) for opt-in centralized allocation and model routing for Pi implementation jobs.

Fleet adapters and standalone Actions import policy from `orchestration/scripts/lib`.
Use one writer for each repository and responsibility. During a migration, keep
the current writer until the replacement can produce the same decisions in a
disposable repository.

| Module | Decisions | Adapter responsibilities |
|---|---|---|
| `lifecycle.py` | Human ownership, selection, dependencies, revision identity, verification outcomes | Read fresh forge state and apply actions |
| `reconciliation.py` | Required checks, retry budget, merge and recovery decisions | Serialize writes, collect diagnostics and pin merges to the checked commit |
| `allocation.py` | Ready backlog ranking, refill headroom, repository interleaving and capacity scope | Measure shared lanes and providers, assign a model and claim work |
| `fleet_models.py` | Project repository models through runner limits | Load and cache policy files |
| `cadence.py` | Validate schedules, evaluate history and dispatch due jobs | Supply a clock, forge transport and rate limits |

An automated first round requires an open, unassigned `status:pick` issue.
Withdrawing selection or setting `[repo].implement = false` prevents a new
round one. A fleet's local implementation switch must also permit new work.
Repository-scoped allocation does not reserve slots in a separate fleet.
Keep fleet allocation for repositories sharing provider quotas.

Adapters using the hub registry can set `allocator = "shipyard"` on a
repository to exclude it from hub allocation and backlog refill. Set
`reconciler = false` before enabling standalone PR reconciliation. Set
`scheduler = false` if a different clock handles cadence. These keys are
in the hub registry. The portable clock uses its own `clock` and
`reconciler` flags. A repository excluded from hub writes may still
occupy shared resources.

## PR reconciliation

The hub reconciler polls open managed PRs on a 90s loop: squash-merge when the
required checks pass, dispatch a `fix` round when they fail, bounce to
`needs:human` at the round limits, and dispatch bounded merge-current-main
recovery on conflicts. The optional `pr-reconcile.yml` caller performs the same
reconciliation event-driven inside GitHub Actions, with no hub in the loop.
Scaffold it with `--include-pr-reconcile` (see
[Bootstrapping a Consumer Repository](#bootstrapping-a-consumer-repository)); it
delegates to `ianzepp/shipyard/.github/workflows/shipyard-pr-reconcile.yml@<ref>`,
which fetches the orchestration scripts and runs `run-pr-reconcile` with the same
guards as the hub loop: managed-branch and same-repo checks, `status:pick` issue
gating, trusted authors on public repos, `needs:cuda`/`needs:metal` hardware
gates, and per-PR lock refs that serialize concurrent runs.

Triggers:

- `workflow_run` (`CI`, `PR review`, `completed`): reconciles the associated PR
  when the completed run has one, or sweeps all open managed PRs when it does
  not.
- `push` to `main`: sweeps open managed PRs to catch newly conflicting branches.
- `workflow_dispatch` with optional `pr` input: targeted reconcile, or a full
  sweep when omitted.

Reconciliation reads `[repo].required_checks` (default `["pr-review"]`; a name
matches check runs and commit statuses ending in `/ <name>`), `[repo].max_rounds`
(default 3), and `[repo].max_merge_rounds` (default 3) from
`.github/shipyard/config.toml` on `main`. The reusable workflow mints its own
least-privilege token (`APP_ID`/`APP_PRIVATE_KEY`, falling back to `AGENT_TOKEN`,
then `github.token`), so the caller keeps `secrets: inherit` unless the repo is
cross-org. When a repository is cut over to event-driven reconciliation, set
`reconciler = false` for it in the hub `repos.toml` so the 90s polling loop stops
duplicating merges and fix dispatches.

## GitHub App Setup & Authentication

Every event-chaining workflow resolves credentials automatically in priority order:

1. **GitHub App (recommended):** Set `APP_ID` and `APP_PRIVATE_KEY` secrets (org or repo level). Each job mints a least-privilege, single-repo installation token via `actions/create-github-app-token@v2` (`repositories: ${{ github.event.repository.name }}`), giving each org its own 5,000+ req/hr API rate-limit bucket, clean `<app-slug>[bot]` attribution, and native GitHub Actions event chaining.
2. **Fine-Grained PAT (temporary self-service bridge):** Set `AGENT_TOKEN` as a repo secret scoped to the target repository (`Contents/Issues/Pull requests/Actions: R/W`, `Metadata: R`). Enables full event chaining while waiting on org-owner App approval.
3. **`github.token` fallback:** Used automatically for read-only calls (`GH_READ_TOKEN`), PR review posting (so reviews always post as a bot), and single-step runs when neither App secrets nor `AGENT_TOKEN` are set.

### Creating & Installing the GitHub App

1. Create a GitHub App at `https://github.com/settings/apps/new`:
   * **Where can this GitHub App be installed?** `Any account`
   * **Webhook:** Unchecked (`Active: off`)
   * **Repository permissions:**
     * `Actions`: Read & write
     * `Checks`: Read-only
     * `Contents`: Read & write
     * `Issues`: Read & write
     * `Metadata`: Read-only
     * `Pull requests`: Read & write
2. Generate a private key (`.pem`), save it securely (`chmod 600`), and note the **App ID** and **App slug**.
3. Install the App on each target organization using **Only select repositories** so access is strictly scoped to opted-in repos (for orgs where you are a repo admin / org member, submit the installation request for an org owner to approve once).
4. Configure secrets on the org or each selected repo:
   ```bash
   printf '%s' "<APP_ID>" | gh secret set APP_ID -R <owner>/<repo>
   gh secret set APP_PRIVATE_KEY -R <owner>/<repo> < /path/to/app.private-key.pem
   ```

## Runner Configuration

Pass `runs_on` as a JSON array string (default `'["self-hosted", "shipyard"]'`). A single repo-level runner labeled `shipyard` handles all roles for a low-volume repo (2 runners per repo allow concurrent implementation + review/triage), or an org can pass role-specific pools (e.g. `'["self-hosted", "org-agent"]'`).

See [`runner/README.md`](runner/README.md) for the runner environment contract (required tools, environment variables, and the reference disposable JIT image).

Optional runner `.env` variables:
* `LANE_DIR` — persistent workspace directory for reused repo clones (defaults to `$RUNNER_TEMP/shipyard-lane`).
* `MODELS_TOML` — path to `models.toml` (auto-discovered at `$LANE_DIR/../../cache/models.toml` or `~/.config/shipyard/models.toml`).
* `SHIPYARD_TRUSTED_BOTS` — comma-separated list of automation bot logins (e.g. `shipyard-agents[bot]`).
* `SHIPYARD_BRANCH_PREFIX` — optional namespace for managed branches (default `shipyard`).
* `SHIPYARD_GIT_NAME` / `SHIPYARD_GIT_EMAIL` — commit identity for agent commits.
* `SHIPYARD_MIRROR_BASE` — optional local LAN git mirror prefix (e.g. `git@mirror.local:`) to speed up unshallowing large repos.

## Model routing and credentials

From the consumer checkout, run `/path/to/shipyard/orchestration/bootstrap --init-models`.
It creates `.github/shipyard/models.toml` only if absent (also included in `--all`;
`--all` additionally requires `owner/repo`, syncs labels and writes callers). Replace
placeholder model IDs and wrapper paths. Never commit credentials. Add roles for
all enabled stages (e.g. `triage`, `plan`, `pr-review`, `cto`, `judge`, `compact`,
`ceo`, `cso`, `pr-audit`); the starter is deliberately minimal.

### Schema and precedence

`[providers.<name>]` defines a `driver` (`pi` by default), optional `api`,
`base_url`, `base_url_env`, `api_key_env`, `env` (literal non-secret strings),
`env_from` (child-variable → source-variable mapping), `extra_args` (argv array),
`usage_limit` (regex array), and, for `command`, `command` (nonempty argv array).
`[[models]]` rows select `tier`, `provider`, `model`, and optional `alias`, `route`,
`reasoning`, `budget_min`, `order`, `enabled`. An explicit `alias` names the model
for dispatch selectors and busy counting. Duplicate model IDs across providers are
auto-qualified as `provider/model`. `[[roles]]` rows select `name`
and either `tier` or a direct `provider`/`model` with the same optional fields.
Enabled candidates with the same tier or role are tried in `order` (default 99).
A role using a tier resolves that tier's models; its `budget_min` overrides theirs.
`route` defaults to the provider name. Configure only supported model IDs and
reasoning levels for the selected driver.

Resolution is repo `.github/shipyard/models.toml` → existing `MODELS_TOML`
(or legacy `SHIPYARD_MODELS_TOML`) → HTTPS `MODELS_TOML_URL` → lane cache
(`$LANE_DIR/../../cache/models.toml`, then `$LANE_DIR/cache/models.toml`) →
`${XDG_CONFIG_HOME:-~/.config}/shipyard/models.toml`. A missing local path is
skipped; a configured URL fetch failure is an error, not a cache fallback. URL
fetches are cached in `RUNNER_TEMP/shipyard-models.toml` for the run; optional
`MODELS_TOML_TOKEN` supplies a bearer token. Without an organization models file, a repo file normally replaces the
runner config. With top-level `inherit_runner = true`, it merges the first runner
fallback: provider fields merge by name, while repo model tiers and role names
replace *all* fallback rows with the same identity. Other keys override wholesale.
When the organization supplies `models.toml`, its settings are layered on the
runner fallback (unless the org sets `inherit_runner = false`), then the repo
models are layered over that result using the same provider/tier/role rules.
`[repo] inherit_org = false` disables both organization layers.

For PR events, `pi-json` and the agent driver load the repo config from trusted
`origin/main`, not the PR checkout (or use the explicitly configured trusted ref).
A PR cannot introduce a command provider or alter routing just by editing its own
config; trusted fallback configuration must also be outside the untrusted checkout.
This is not a sandbox for arbitrary PR code: keep runner/event trust gates and
protect main, runner credentials, and wrapper scripts.

### Drivers and secret delivery

* `pi` invokes `pi --mode json`, optionally constructing a temporary provider
  definition from `api`, URL and key environment names. `api = "openai-completions"`
  works for OpenAI-compatible gateways.
* `claude` invokes local `claude -p`; `codex` invokes `codex exec --json`. Install
  and authenticate the appropriate CLI on the runner. Role runs are read-only;
  implementation runs use the driver's write-capable mode.
* `command` runs the configured argv directly (no shell expansion), only with trusted
  configuration. It receives the prompt on stdin and may emit pi NDJSON events or
  plain text on stdout. Its environment includes `SHIPYARD_MODE` (`role` or agent
  mode), `SHIPYARD_ROLE`, `SHIPYARD_MODEL`, `SHIPYARD_REASONING`,
  `SHIPYARD_PROMPT_FILE`, `SHIPYARD_SCHEMA_FILE` (possibly empty), and
  `SHIPYARD_READ_ONLY` (`1` for role, `0` otherwise). The wrapper must enforce
  read-only mode itself. Install and protect it on the runner.

Two delivery channels feed the same provider environment builder:

1. **Runner environment:** on self-hosted studios, VPS, Fly.io, or RunPod, keep
   keys and proxy URLs in the lane/runner environment. Reference their *names*
   through `api_key_env`, `base_url_env`, or `env_from`. Required named variables
   must exist and be nonempty. The child inherits the runner environment except for
   scrubbed GitHub tokens and Git config credentials, so isolate runner secrets.
2. **GitHub Actions secret:** `SHIPYARD_LLM_ENV` is a JSON object of string values
   or newline-separated `KEY=VALUE` lines (not shell code). The provider builder
   reads it as an overlay on the runner environment and copies only referenced
   values into the child; never put the secret contents in TOML or logs. Cross-org
   callers should explicitly map one generic `LLM_ENV` secret rather than rely on
   `secrets: inherit` across organizations or proliferate provider-specific
   workflow inputs; also explicitly map any App/authentication secrets needed.

**Current workflow limitation:** the reusable workflows in this revision do not
actually declare `workflow_call.secrets.LLM_ENV` or export it as
`SHIPYARD_LLM_ENV` to the LLM steps. The commented caller mapping generated by
bootstrap is a template, not working wiring by itself. Until a reusable workflow
revision declares and forwards that secret, use the runner environment channel;
passing an undeclared secret to the current reusable workflow is invalid. No
workflow file is changed by model initialization.

### Examples

**Standalone OpenRouter/gateway using an Actions secret** (requires the reusable
workflow secret support described above): put this in repo `models.toml` and add
other tiers/roles as needed:

```toml
[providers.gateway]
driver = "pi"
api = "openai-completions"
base_url_env = "OPENROUTER_BASE_URL"
api_key_env = "OPENROUTER_API_KEY"
[[models]]
tier = "t2"
provider = "gateway"
model = "openai/gpt-4o-mini"
[[roles]]
name = "triage"
tier = "t2"
```

Set repo secret `SHIPYARD_LLM_ENV` to
`{"OPENROUTER_BASE_URL":"https://openrouter.ai/api/v1","OPENROUTER_API_KEY":"<key>"}`.
Once supported, replace `secrets: inherit` in each relevant caller with the
following where those authentication secrets are declared (omit `AGENT_TOKEN`
for `pr-review.yml`):

```yaml
    secrets:
      APP_ID: ${{ secrets.APP_ID }}
      APP_PRIVATE_KEY: ${{ secrets.APP_PRIVATE_KEY }}
      AGENT_TOKEN: ${{ secrets.AGENT_TOKEN }}
      LLM_ENV: ${{ secrets.SHIPYARD_LLM_ENV }}
```

**Self-hosted Claude or wrapper:** install the CLI and export `LANE_ANTHROPIC_KEY`
on the runner, or install a protected wrapper and select it instead:

```toml
[providers.local]
driver = "claude"
env_from = { ANTHROPIC_API_KEY = "LANE_ANTHROPIC_KEY" }
[providers.wrapper]
driver = "command"
command = ["/opt/shipyard/llm-wrapper"]
[[models]]
tier = "t1"
provider = "local" # or "wrapper"
model = "claude-sonnet-4-5"
[[roles]]
name = "plan"
tier = "t1"
```

**Organization shared baseline:** set `MODELS_TOML_URL` to an HTTPS org-owned
config (or place it in the runner lane cache); distribute provider credentials on
runners separately. Each repo can override a tier without copying the baseline:

```toml
inherit_runner = true
[[models]]
tier = "t2"
provider = "gateway" # defined in the shared config
model = "openai/gpt-4o-mini"
```


## Optional Repo Configuration (`.github/shipyard/config.toml`)

Shipyard can inherit `.github/shipyard/config.toml` and `models.toml` from
`<owner>/.github` on **main**. With `REPO` set, lane
callers fetch those files via the Contents API (using GitHub credentials as needed); REST-only scheduling, picking,
and reconciliation also fetch them from `main`. Set `SHIPYARD_ORG_CONFIG_DIR`
to a trusted local checkout of the org repository to use it instead. A missing
org file (404) is ignored; other fetch errors and invalid org TOML fail. Set
`[repo] inherit_org = false` in the repo config to opt out. `SHIPYARD_CONFIG`
continues to select the repository layer.

Organization tables are recursively merged with repository tables; repo scalars
and lists replace org values, except `trusted_bots`, `skip_labels`,
`strip_label_prefixes`, and `archetypes`, which are ordered unions (org first).
In particular, `required_checks` is replaced, not unioned. An inherited named
entry can be disabled with `enabled = false`.

Prompt values and pass `prompt` and `skills` paths may use `org:path/to/file`
to read from the org source rather than the consumer checkout. Org skill paths
may name a file or a directory bundle. Paths must be relative and cannot
traverse outside the org checkout or contain symlinks; each asset or bundle is
limited to 64 KiB in total. Remote assets are read from the `main` Git tree and
its immutable blobs, never from a pull request. Inline prompt text and ordinary
repo-relative paths retain their existing meaning. A repo can disable an
inherited pass with `enabled = false`.

`orchestration/scripts/pass/resolve-pass LABEL` reads the repo and org config
from `main` without a checkout (or uses `SHIPYARD_CONFIG` and
`SHIPYARD_ORG_CONFIG_DIR` when set). It emits JSON or `null` for a missing or
disabled pass. Org prompt references are replaced by their UTF-8 contents;
`skills` entries contain `source` and, for org assets, a `files` object mapping
bundle-relative filenames to base64-encoded bytes. Repo skill entries retain
only their `source` for the consumer to resolve in its own checkout.

Repositories can customize prompts, labels, and local proof checks without modifying Shipyard:

```toml
[repo]
branch_prefix = "shipyard" # namespace for new working, WIP, and dropped refs
trusted_bots = ["shipyard-agents[bot]"]
skip_labels = []
strip_label_prefixes = ["size:", "peer:", "verify:"]
gate_label = ""            # e.g. "rfc" or "language" for operator-gated design changes
gate_ruled_label = ""      # defaults to "<gate_label>:ruled"
low_priority_labels = []
required_checks = ["pr-review"] # check contexts that must pass before reconcile merges a managed PR
max_rounds = 3                  # fix rounds dispatched for failing required checks before bouncing
max_merge_rounds = 3            # merge-conflict recovery dispatches before bouncing
max_concurrent_prs = 4     # active managed PRs + claimed issues without a PR
default_tier = "t2"        # agent:<tier> applied to newly claimed issues
max_pick_cycles = 4        # circuit breaker: max status:pick entries per window before parking
max_bounces = 3            # circuit breaker: max bounce/reject transitions per window
max_agent_runs = 12        # circuit breaker: max agent-outcome runs per window
max_stage_runs = 8         # circuit breaker: max triage/plan/reject reviews per window

[prompts]
# Inline text or repo-relative path (also auto-loads .github/shipyard/prompts/<stage>.md)
agent = ".github/shipyard/prompts/agent.md"
review = ".github/shipyard/prompts/review.md"
triage = ".github/shipyard/prompts/triage.md"
plan = ".github/shipyard/prompts/plan.md"
```

Shipyard creates `shipyard/issue-<n>` branches by default. `[repo].branch_prefix` takes precedence over `SHIPYARD_BRANCH_PREFIX`; existing `agent/` branches remain recognized during migration.

`[repo].required_checks`, `[repo].max_rounds`, and `[repo].max_merge_rounds` drive PR reconciliation (see [PR reconciliation](#pr-reconciliation)); values must be a non-empty list of non-empty strings and positive integers respectively, and reconciliation refuses to act while any required check is pending. `[repo].max_pick_cycles` (default `4`), `[repo].max_bounces` (default `3`), `[repo].max_agent_runs` (default `12`), and `[repo].max_stage_runs` (default `8`) enforce a per-issue automation **circuit breaker** across `status-ready`, `status-pick`, `fleet pick`, `status-claimed`, `status-triage`, `status-plan`, `status-reject`, `pr-reconcile`, and `needs-ceo`: when an issue exceeds any cap, automation posts a `<!-- circuit-breaker ... -->` comment, strips automation labels, and parks the issue with `status:parked` + `needs:human` until an operator intervenes (removing `needs:human` and re-queuing starts a fresh window after the breaker comment). Set `[repo].implement = false` (default `true`; also supported per-repo in `clock`'s `repos.toml`) to enter **drain mode**: open PRs and already-claimed items continue running to completion and merging, while `status-pick`, `clock` pick-recovery dispatches, and CEO pick promotions stop claiming new picks (`status:ready` + `status:auto` items may still queue in unclaimed `status:pick` so restoring `implement = true` resumes cleanly).

If an executable `.github/shipyard/check-changed` exists in the repository, `run-agent` delegates local hand-in verification to it automatically.

If `.github/shipyard/setup-env` (fallback `.shipyard/setup-env`) exists on `refs/remotes/origin/main`, every lane-based Shipyard workflow runs it right after checkout via `orchestration/scripts/lane/setup-env`. The hook is read strictly from `refs/remotes/origin/main` (never from a PR branch), runs with GitHub/LLM tokens scrubbed and `REPO_DIR`, `SHIPYARD_REPO_DIR`, `SHIPYARD_STAGE`, `LIBRARY_HOME`, `GITHUB_ENV`, `GITHUB_PATH`, and `RUNNER_TEMP` available (`LANE_DIR` is optional on non-lane runners), and appends validated `GITHUB_ENV` / absolute `GITHUB_PATH` entries while blocking overwrites of protected Shipyard, runner, credential, or loader variables. Because `pr-review` runs with `cwd` in the PR working tree, hooks must not execute or source files from the working tree. Keep machine-local paths in runner `.env` and use `setup-env` for repo-owned environment policy.

### Periodic workflow dispatch

Declare schedules in `.github/shipyard/config.toml` (the named workflow must exist and support `workflow_dispatch`):

```toml
[workflows."needs-ceo.yml"]
every = "2h"

[workflows."needs-cto.yml"]
every = "1h"

[workflows."needs-cso.yml"]
every = "7d"

[workflows."pr-audit.yml"]
every = "30m"
enabled = true
ref = "main"
inputs = { max_prs = "5" }
```

The scheduled CTO batch reviews unaudited merged PRs since the last CTO cycle. Bug fixes become triage issues; architectural observations are advisory only. Query recent reports with `gh issue list --state closed --label cto-report`, then inspect their comments with `gh api repos/OWNER/REPO/issues/NUMBER/comments` for the separate `<!-- cto-arch-notes run:... -->` digest. Use `max_prs` to bound a batch (default 8).

`every` accepts positive integer minutes, hours, days or weeks (`m`, `h`, `d`, `w`), or `hourly`, `daily`, `weekly`. `enabled` defaults to true; `enabled = false` or `every = "off"` disables scheduling. `ref` defaults to `main` and `inputs` to an empty table; input values are passed as strings. Tables without `every` are metadata, not schedules.

A stateless hub/VPS scheduler can read these entries, query `GET /repos/{owner}/{repo}/actions/workflows/{file}/runs?per_page=1`, compare the latest run's creation time with the interval, and POST a `workflow_dispatch` with the configured `ref` and `inputs` when due. This avoids GitHub cron jitter without repository-specific scheduling code; serialize scheduler invocations to avoid duplicate dispatches, and handle API failures and pagination/history retention conservatively. CEO and CSO dispatches with no issue number open a report issue unless an open issue already has the corresponding needs label. The bootstrap templates make the dispatch issue input optional; existing callers that require it must be updated by a workflow-authorized maintainer. Public-repository trigger authorization and CSO escrow requirements still apply.

### Prompt overlays

Layer 1 is the built-in role prompt and its safety rules. Layer 2 loads `context.md` and `<role>.md` from each `orchestration/archetypes/<name>/` listed in `[repo].archetypes`. Layer 3 loads `.github/shipyard/AGENTS.md` (and `.github/shipyard/context.md` if present) plus `[context]` fields (`environment`, `trust_boundaries`, `sensitive_paths`, `invariants`). Layer 4 loads `.github/shipyard/prompts/<role>.md`, or the inline text or repo-relative file in `[prompts].<role>`, and the `[<role>]` section. Each overlay layer is capped at 4096 bytes. Overlays cannot override safety rules, schemas, read-only boundaries, or rulings. Review reads repository overlays and config from `origin/main`, not the pull request.

Available starter archetypes: `github-automation` (Actions trust boundaries), `cloudflare-worker` (edge and tenant isolation), `web-api` (API security), `compiler` (toolchain safety), and `ios-app` (mobile security). Enable packs with `[repo]` `archetypes = ["github-automation"]` in `.github/shipyard/config.toml`; list multiple names to compose them in order. Each pack supplies shared context and selected role checklists; missing role files are optional. All selected packs share the Layer 2 byte cap, so combining many can truncate later content.

Config resolution is `SHIPYARD_CONFIG`, `.github/shipyard/config.toml`, `.github/shipyard.toml`, then legacy `.shipyard/config.toml`. Local `run-agent`, `check-changed`, and `setup-env` hooks prefer `.github/shipyard/` with a legacy `.shipyard/` fallback.

### CSO security audits

Scaffold the caller with `--include-cso` and configure an enabled `cso` role in the runner's `models.toml` (for example, `[[roles]]`, `name = "cso"`, `tier = "t1"`). Apply `needs:cso` to an open tracking issue, optionally labeled `cso-report`, or dispatch the caller with an issue number. The runner audits main with read-only tools, the CSO skill, archetypes and main-branch repository overlays. It prioritizes changes since the latest closed report SHA, deduplicates open findings and files at most five per run.

```toml
[cso]
min_severity = "medium" # low, medium, high, critical; default low
auto_triage = false     # private-repo P0/P1 findings only
accepted_risks = ["src/legacy.py", "Accepted finding title"] # path, title, or finding key
```

Public repositories must set `cso.escrow_certificate` to a PEM X.509 encryption certificate in the main-branch TOML configuration (use a TOML multiline string). Generate an RSA certificate and keep its private key offline and accessible to security reviewers, for example `openssl req -x509 -newkey rsa:3072 -keyout cso-key.pem -out cso-cert.pem -days 3650 -subj /CN=CSO`. Do not commit the key. The runner needs OpenSSL and refuses public scans without a usable certificate. Before creating advisories it posts CMS-encrypted findings to the tracking issue, so a reviewer can recover the original findings even if the runner disappears. Anyone can see and retain the ciphertext; protect the private key and rotate it if compromised. Old escrow requires the old key.

To recover, concatenate the base64 code blocks from the escrow comments in part order into `escrow.b64`, then run `base64 -d < escrow.b64 > escrow.der`, verify `sha256sum escrow.der` matches the comment's SHA-256, and run `openssl cms -decrypt -binary -inform DER -in escrow.der -recip cso-cert.pem -inkey cso-key.pem -out findings.json` in a private location. Never publish the decrypted output. An encrypted copy is also written to the Actions log before issue posting. If posting escrow fails, recover it from that job log before its retention expires; the job fails rather than proceeding with disclosures. Resolve issue-write access before retrying.

Accepted risks are supplied to the model and exact path/title/key matches are suppressed. On private repositories, findings become labeled security issues. On public repositories, all findings (including high/critical) go only to draft private security advisories; if advisory creation fails, the tracking issue receives a redacted notice and `needs:human` for a private manual review. The existing reusable workflow's App token may lack advisory permissions; verify the chosen token's access before relying on advisory creation. This also protects against model severity misclassification. Reports contain counts, not finding details. Public-repository triggers must have write access or be a configured trusted bot. Treat repository content and overlays as untrusted; they cannot override safety rules.

## Bootstrapping a Consumer Repository

```bash
# 1. Sync standard Shipyard labels to the repository
./orchestration/bootstrap <owner>/<repo> --labels

# 2. Scaffold thin caller workflows
./orchestration/bootstrap <owner>/<repo> \
  --workflows /path/to/<repo>/.github/workflows \
  --runs-on '["self-hosted", "shipyard"]' --include-cso --include-status-pick

# Optional: also scaffold event-driven PR reconciliation (replaces the hub reconciler poll loop)
# ./orchestration/bootstrap <owner>/<repo> --workflows /path/to/<repo>/.github/workflows --include-pr-reconcile

# 3. Enable automatic branch cleanup on merge
gh api -X PATCH repos/<owner>/<repo> -F delete_branch_on_merge=true
```

`--include-status-pick` scaffolds an event-driven allocator caller: it runs when
`status:pick` is applied, any issue closes (waking newly unblocked work), or a PR
closes (filling the freed slot). It claims up to `[repo].max_concurrent_prs` by
adding `agent:<default_tier>` and `status:claimed`, so no separate hub polling
loop is required for a standalone repository.

## Declarative passes

Configure an enabled pass per label in `.github/shipyard/config.toml` on `main`:

```toml
[passes."pass:quality"]
enabled = true                           # default true
role = "auditor"                         # model role
# prompt = ".github/shipyard/prompts/quality.md" # default none; path, org: path, or inline text
skills = []                              # repo-relative or org: paths
child_labels = ["status:ready", "status:auto"]
# default_priority = "priority:p2"       # default unset (prompt falls back to priority:p2)
max_children = 10
max_rounds = 2
verify_commands = []                     # shell commands run during verification
on_complete_labels = []
```

The example values are defaults. Enabled pass labels are automatically added to
`skip_labels`, preventing ordinary automatic issue work on the pass parent.
Apply the configured label to an open parent: the audit may create scoped child
issues, attach them as `sub_issues`, and make the parent `blocked_by` those
children. Closing the last child wakes a verification pass; verification may
complete and close the parent, create another bounded round, or request human
review. A completed pass removes its trigger label and applies
`on_complete_labels`. Prompts and skills are read from trusted `main` or
configured organization assets; verification commands execute as shell code, so
only trusted maintainers should edit configuration. Public repository issue and
label triggers must be trusted.

Generate the optional caller with `orchestration/bootstrap <owner>/<repo>
--workflows .github/workflows --include-pass` (add `--ref` to pin the reusable
workflow). It listens for labeled/closed issues and manual `issue`/`label`
dispatches. The caller grants `checks: read` as required by the reusable pass
workflow. On public repositories, the account used by `clock` to dispatch must
also be trusted by the repository; otherwise the resolver rejects the wakeup.

## Discovery workflows

Apply `discovery` to a research issue to run a single-shot investigation instead
of a code-change PR. Discovery is inherited through parent issue ancestry, so
children of a discovery parent need not carry the label themselves. The agent
posts its findings as an issue comment, including a truncated diff of local
experiments, and discards those changes rather than opening a PR. An optional
`.github/shipyard/prompts/discovery.md` on trusted main supplies a per-repository
prompt overlay.

For autonomous multi-wave research, configure a declarative pass, for example:

```toml
[passes."pass:discovery"]
role = "auditor"
child_labels = ["discovery", "status:ready", "status:auto"]
max_children = 10
max_rounds = 3
verify_commands = []
```

Apply `pass:discovery` to a parent question. The audit plans scoped research
children; once they close, verification reads trusted child comments (including
reports, even with no PRs), and can plan follow-up waves up to `max_rounds` or
post a final synthesis on the parent and close it. Adding `discovery` to the
parent also enables discovery planning through ancestry. As with other passes,
reaching the round limit without completion routes the issue for human review.

## Portable clock and watchdog

Run `orchestration/clock` every five minutes from one machine for all repositories.
It needs Python 3.11+ (stdlib only), this checkout, and `gh` authenticated via
`GH_TOKEN` for GitHub. The token needs contents read, actions read/write, issues
read/write and pull requests read for the target repositories. For a compatible
forge such as DryDock, set `SHIPYARD_API_URL` and `SHIPYARD_API_TOKEN` instead;
all requests go through `orchestration/shipyard api`. Protect the token and the
host running the clock. No workflow YAML needs to be changed by the clock.

Choose repositories with repeatable `--repo owner/name`, comma-separated
`SHIPYARD_REPOS`, or `--repos-file /path/repos.toml`. Sources are combined and
deduplicated. For example:

```toml
[repos."example/one"]
enabled = true
clock = true       # cadence dispatch
reconciler = true  # safety sweeps

[repos."example/two"]
clock = false
```

Alternatively use `repos = ["example/one", "example/two"]`. Defaults for the
three table flags are true. Run
`orchestration/clock --repos-file /path/repos.toml --dry-run` to preview writes. `--no-cadence` and `--no-sweep` disable each
responsibility; `--force` ignores cadence age but never active runs. Cadences
come from each repository's `main:.github/shipyard/config.toml` `[workflows]`
table. A filename key schedules a single workflow as before. To share one file
across schedules, give each job a unique name and specify the workflow file.

```toml
[workflows.corpus-rust]
workflow = "corpus.yml"
enabled = true
every = "6h"
inputs = { target = "rust" }
```

Named schedules require a string dispatch input `shipyard_job` and
`run-name: ${{ inputs.shipyard_job }}` on the receiving workflow. Shipyard
supplies the name and matches it exactly against the GitHub run title.
Use named schedules for all jobs sharing that file. The history window
must cover the longest interval across those jobs. Set `enabled = false`
to stop new scheduled dispatches, including forced ticks, while retaining
the interval. This does not cancel runs or disable manual dispatch.

The watchdog recovers stale claims, labels orphaned managed PRs stuck,
and nudges eligible managed PRs when the corresponding caller exists. It also
checks configured pass labels when `pass.yml` exists: if no pass run is active,
it dispatches at most one open, unblocked, non-human-held, unfinished parent per
tick, after all children listed in its latest round are closed (or if it has
never run). Public repositories also require a trusted parent author and latest
label application. This sweep recovers dropped closed-issue webhooks; `--dry-run`
only previews dispatches and `--no-sweep` disables it.
Stranded event-driven stages are **off by default**. Opt in with
`--recover-stages` only when no external reconciler dispatches them; `--no-sweep`
disables this recovery and `--dry-run` previews it. The clock inspects existing
`status-triage.yml`, `status-plan.yml`, `status-reject.yml`, `needs-judge.yml`,
and `needs-cto.yml` callers. It dispatches at most six eligible, idle issues per
tick, without changing labels. Issues must be idle for at least 15 minutes and
have no active run for that issue. Eligibility includes trusted authors and label
actors on public repos, no assignee, peer or disallowed skip label, no open
sub-issues on an epic, and no open linked PR for the status stages. It rechecks
issue eligibility before dispatch. If the latest non-skipped run after the
current label application succeeded, it is treated as an intentional decline
and is not retried.

Run history is queried by success, failure and active status, not skipped runs.
Two distinct failed issues since the last workflow success trip a workflow-wide
breaker. While degraded, only one canary is dispatched after a 15, 30, then
60 minute failure backoff; candidates with the oldest (or no) failure go first.
Any later success resets the breaker. In healthy mode, two failures for the
same issue within six hours stop its fast retries and produce a warning; no
human or stranded label is applied. A failed API read prevents unsafe recovery
rather than guessing state.

For example, with credentials in a protected environment file and absolute paths,
a single VPS cron entry is:

```cron
*/5 * * * * set -a; . /etc/shipyard/clock.env; set +a; /opt/shipyard/orchestration/clock --repos-file /etc/shipyard/repos.toml >> /var/log/shipyard-clock.log 2>&1
```

Use `NAME=value` lines in `clock.env` and restrict it to the clock user. Run
only one scheduler instance to avoid concurrent dispatch races. As an
alternative, install these systemd units, then `systemctl enable --now
shipyard-clock.timer`:

```ini
# /etc/systemd/system/shipyard-clock.service
[Service]
Type=oneshot
User=shipyard
EnvironmentFile=/etc/shipyard/clock.env
ExecStart=/opt/shipyard/orchestration/clock --repos-file /etc/shipyard/repos.toml

# /etc/systemd/system/shipyard-clock.timer
[Timer]
OnBootSec=1min
OnUnitActiveSec=5min
Unit=shipyard-clock.service
[Install]
WantedBy=timers.target
```

For a container, schedule this one-shot command every five minutes on the host;
this example uses DryDock, so `gh` is not needed in the image:

```sh
docker run --rm --env-file /etc/shipyard/clock.env \
  -v /opt/shipyard:/src:ro -v /etc/shipyard/repos.toml:/repos.toml:ro \
  python:3.12-slim python /src/orchestration/clock --repos-file /repos.toml
```

For GitHub, use an image with Python 3.11+ and authenticated `gh`. The
repository's event-driven `status-pick.yml` and `pr-reconcile.yml` callers do
normal allocation and reconciliation; this clock supplies cadences and catches
dropped events. Together they replace custom hub reconciler and polling loops.
The callers must be installed in each target repository for their respective
nudges to run.

### Operator escalation ownership

Only operators and `needs:*` flows may add `needs:human`. Mechanical `status:*` stages, pass runners, and the clock route decisions to `needs:cto` or park them for CEO review instead.
