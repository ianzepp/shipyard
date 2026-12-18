---
name: onboard
description: Onboard a GitHub organization or repository onto Shipyard's automated GitHub Actions orchestration (GitHub App setup, runners, labels, caller workflows, config, and smoke test).
---

# Onboard

Onboard a new GitHub organization or repository so it runs Shipyard's event-driven issue-to-PR automation (`triage → plan → ready → pick → claimed → PR → pr-review → merge`) cleanly, securely, and with zero cross-org coupling.

```text
check access → install GitHub App (selected repos) → provision runners → bootstrap labels & workflows → configure .github/shipyard/config.toml → smoke test
```

## 1. Check Access & Repo Posture

Inspect the target org and repo(s) before changing anything:

```bash
gh api orgs/<owner>/memberships/$(gh api user -q .login) --jq '{role, state}'
gh api repos/<owner>/<repo> --jq '{private, default_branch, allow_squash_merge, delete_branch_on_merge, permissions}'
gh api repos/<owner>/<repo>/actions/permissions
```

Determine your access tier:
- **Org owner / App manager:** You can install the GitHub App directly, set org-level secrets, and register org-level runners.
- **Org member + repo admin:** You can register **repo-level** runners, set **repo-level** secrets, sync labels, and commit workflows independently. For the GitHub App, submit an installation request restricted to **Only select repositories** so an org owner approves it once.
- **Public repos (`private: false`):** Verify all self-hosted PR workflows gate on `github.event.pull_request.head.repo.full_name == github.repository` and keep `public = true` in your control plane so external fork PRs and untrusted issue authors never execute on self-hosted runners.

## 2. GitHub App Setup (Recommended)

Use a single GitHub App (installed per org on **Only select repositories**) so every org gets its own independent 5,000+ req/hr rate-limit bucket, clean `<app-slug>[bot]` attribution, and native GitHub Actions event chaining (`on: issues: [labeled]` and `on: pull_request`).

### Creating the App (one-time)
Create the App at `https://github.com/settings/apps/new`:
- **Where can this GitHub App be installed?** `Any account`
- **Webhook:** Unchecked (`Active: off`)
- **Repository permissions:**
  - `Actions`: Read & write
  - `Checks`: Read-only
  - `Contents`: Read & write
  - `Issues`: Read & write
  - `Metadata`: Read-only
  - `Pull requests`: Read & write
- Generate a private key (`.pem`), store it securely (`chmod 600`), and record the **App ID** and **App slug** (the bot login is `<slug>[bot]`).

### Installing on an Org (Repo-by-Repo Scope)
1. Open the App's **Install App** page, choose the target org, select **Only select repositories**, and pick only the repos you want automated.
2. If you are not an org owner, submit the request and have an org owner click **Approve** once.
3. Set the App secrets at org level (if org admin) or per repo (`gh secret set APP_ID` and `gh secret set APP_PRIVATE_KEY < key.pem`).

> **Temporary bridge without App approval:** If you have repo `admin` and need automation before an org owner approves the App, create a fine-grained PAT scoped strictly to the target repo(s) (`Contents/Issues/Pull requests/Actions: R/W`, `Metadata: R`) and store it as repo secret `AGENT_TOKEN`. Shipyard workflows automatically use `APP_ID`+`APP_PRIVATE_KEY` → `AGENT_TOKEN` → `github.token` in priority order.

## 3. Provision Self-Hosted Runners

GitHub self-hosted runners are scoped to one org or one repo.
- **Low-volume / repo-by-repo setup:** Register 1–2 multi-role repo runners per repo with label `shipyard` (runs with the default `runs_on: '["self-hosted", "shipyard"]'`). Two runners per repo allow an implementer round and a review/triage/check job to run concurrently.
- **High-throughput org setup:** Register role-specialized org runner pools and pass custom `runs_on` JSON arrays in your caller workflows (e.g. `'["self-hosted", "myorg-agent"]'`).

Ensure each runner host has `git`, `gh`, `python3`, the selected LLM CLI or wrapper, and access to a models configuration, and set these variables in the runner `.env`:
- `LANE_DIR` — persistent workspace directory for reused repo clones (optional; defaults to `$RUNNER_TEMP/shipyard-lane`).
- `MODELS_TOML` — path to `models.toml` (auto-discovered at `$LANE_DIR/../../cache/models.toml` or `~/.config/shipyard/models.toml`).
- `SHIPYARD_TRUSTED_BOTS` — comma-separated automation bot logins (e.g. `shipyard-agents[bot]`).
- `SHIPYARD_GIT_NAME` / `SHIPYARD_GIT_EMAIL` — commit author identity for agent commits.
- `SHIPYARD_MIRROR_BASE` — optional local LAN git mirror prefix for large repos.

Verify runners show `online`:

```bash
gh api repos/<owner>/<repo>/actions/runners --jq '.runners[] | {name, status, labels: [.labels[].name]}'
```

## 4. Bootstrap the Repository

From a checkout of `ianzepp/shipyard`:

```bash
# 1. Sync the standard Shipyard label taxonomy
./orchestration/bootstrap <owner>/<repo> --labels

# 2. Scaffold thin caller workflows calling ianzepp/shipyard@main
./orchestration/bootstrap <owner>/<repo> \
  --workflows /path/to/<repo>/.github/workflows \
  --runs-on '["self-hosted", "shipyard"]'

# 3. Enable automatic branch deletion on squash merge
gh api -X PATCH repos/<owner>/<repo> -F delete_branch_on_merge=true
```

The standard set includes `needs-auditor.yml` and the `needs:auditor` label. Apply the label to a trusted issue describing a PR, code area, search pattern, or issue-research scope (or dispatch the caller with the issue number). The runner supplies bounded read-only snapshots and uses a credential-scrubbed model; it posts a report and closes the issue on success. On model/output failure it removes the label, posts a failure note, and leaves the issue open. Public-repo actors and authors must be trusted. Configure an enabled `auditor` model role or rely on the `pr-audit` → `cto` → `pr-review` fallback; `AUDITOR_ROLE` overrides selection.

Pass `--include-ceo`, `--include-cso`, `--include-audit`, and/or `--include-status-pick` to scaffold the optional callers. The status-pick caller is event-driven: it runs when `status:pick` is added, any issue closes, or a PR closes, and claims unblocked `status:pick` issues up to `[repo].max_concurrent_prs` with `agent:<default_tier>` plus `status:claimed`. For CSO, configure an enabled `cso` role in the runner models.toml, then label a tracking issue `needs:cso` (optionally `cso-report`) or dispatch the caller. Configure `[cso]` `min_severity`, `accepted_risks`, and `auto_triage` in `.github/shipyard/config.toml`. Public audits require a `[cso].escrow_certificate` PEM certificate and a securely held private key; encrypted findings are posted to the tracking issue before advisory creation. Public findings go to private advisories; advisory permission failures produce only a redacted `needs:human` notice for manual private review. See the CSO section of `orchestration/README.md` for configuration and token limitations.

### Model routing, drivers, and secret delivery

In the **consumer checkout**, run `/path/to/shipyard/orchestration/bootstrap --init-models`.
It never overwrites `.github/shipyard/models.toml`; `--all <owner>/<repo>` also
initializes it if absent, syncs labels and writes the default callers. Change the
placeholder models and wrapper path. Add roles for every enabled stage, such as
`triage`, `plan`, `pr-review`, `cto`, `judge`, `compact`, `ceo`, `cso`, and
`pr-audit` (the starter includes only two). Do not commit secret values.

`[providers.<name>]` sets `driver`, optionally `api`, `base_url`, `base_url_env`,
`api_key_env`, literal non-secret `env`, `env_from` (child name → source name),
`extra_args`, `usage_limit`, or `command` argv. `[[models]]` associates `tier`,
`provider`, `model` and optional `alias`, `route`, `reasoning`, `budget_min`, `order`,
`enabled`; explicit aliases name models for dispatch selectors and busy counting.
Duplicate model IDs across providers are auto-qualified as `provider/model`;
`[[roles]]` maps a role `name` to a `tier`, or directly to a provider
and model. Enabled candidates are ordered by `order` (default 99). See the
[model routing reference](../../orchestration/README.md#model-routing-and-credentials)
for the full schema and runnable examples.

Resolution: repo file → existing `MODELS_TOML` (or `SHIPYARD_MODELS_TOML`) →
HTTPS `MODELS_TOML_URL` → `$LANE_DIR/../../cache/models.toml`, then
`$LANE_DIR/cache/models.toml` → XDG `shipyard/models.toml`. An unavailable URL is
an error. The URL result is cached in runner temp; `MODELS_TOML_TOKEN` is an
optional bearer token. A repo file replaces the fallback unless it starts with
`inherit_runner = true`: provider fields merge by name, and repo model tiers and
role names replace all fallback rows with the same identity.

On PR events the LLM drivers read repo models from trusted `origin/main` (or the
explicit trusted ref), never PR-head config; fallback must be outside the untrusted
checkout. This prevents PR config changes from injecting a command or changing
routing, but is not a sandbox for PR code. Maintain public PR trigger gates and
protect main, runner configuration, credentials and wrapper scripts.

Choose a driver per provider:
- `pi`: invokes pi JSON mode; optional `api`, `base_url_env`, `api_key_env` create
  a temporary gateway definition.
- `claude`: local Claude CLI; `codex`: local Codex CLI. Install/authenticate the
  selected CLI. Role mode restricts tools/sandbox; implementation mode can write.
- `command`: trusted configuration only; direct argv, prompt on stdin, pi NDJSON
  or plain text on stdout. The wrapper gets `SHIPYARD_MODE`, `SHIPYARD_ROLE`,
  `SHIPYARD_MODEL`, `SHIPYARD_REASONING`, `SHIPYARD_PROMPT_FILE`,
  `SHIPYARD_SCHEMA_FILE` and `SHIPYARD_READ_ONLY` (`1` for roles, `0` otherwise).
  The wrapper is responsible for enforcing read-only operation.

**Runner channel:** on self-hosted studios, VPS, Fly.io or RunPod, provision keys
and proxy URLs in the lane environment; `api_key_env`, `base_url_env`, and
`env_from` reference variable names. Required variables must be nonempty. The child
inherits runner environment apart from scrubbed GitHub/Git credentials; isolate
runner secrets accordingly.

**Actions secret channel:** `SHIPYARD_LLM_ENV` can contain a JSON string mapping
or `KEY=VALUE` lines; it overlays runner values and referenced variables are
copied into the provider environment. A cross-org reusable workflow should receive
one generic secret explicitly via `secrets:`, not `secrets: inherit` across orgs or
provider-specific workflow inputs. Map App/authentication secrets explicitly too.
**Limitation:** the reusable workflows in this revision do not declare `LLM_ENV`
or export it as `SHIPYARD_LLM_ENV` to LLM steps; the commented generated caller
mapping is a template only. Do not enable it until a reusable workflow revision
adds that support. Use the runner channel in the meantime.

Three configurations (add remaining required tiers and roles):

1. **Standalone gateway:** use a `pi` provider with `api = "openai-completions"`,
   `base_url_env = "OPENROUTER_BASE_URL"`, `api_key_env = "OPENROUTER_API_KEY"`,
   and a `t2` model such as `openai/gpt-4o-mini`. Set `SHIPYARD_LLM_ENV` to
   `{"OPENROUTER_BASE_URL":"https://openrouter.ai/api/v1","OPENROUTER_API_KEY":"<key>"}`.
   When the reusable workflow supports it, replace caller `secrets: inherit` with
   the explicit mappings in the generated comment, including
   `LLM_ENV: ${{ secrets.SHIPYARD_LLM_ENV }}`. Until then use runner variables.
2. **Local CLI or wrapper:** `[providers.local]` with `driver = "claude"` and
   `env_from = { ANTHROPIC_API_KEY = "LANE_ANTHROPIC_KEY" }`; set that source on
   the runner and route a model to `local`. Alternatively use `driver = "command"`
   and `command = ["/opt/shipyard/llm-wrapper"]` with a protected installed script.
3. **Shared organization baseline:** provision an HTTPS `MODELS_TOML_URL` or lane
   cache on each runner; keep credentials local. In each repo override only a tier:

   ```toml
   inherit_runner = true
   [[models]]
   tier = "t2"
   provider = "gateway" # defined in shared config
   model = "openai/gpt-4o-mini"
   ```

### Optional `.github/shipyard/config.toml`
Commit `.github/shipyard/config.toml` in the target repo to declare trusted bot logins, custom skip/gate labels, or repo-specific prompt addenda:

```toml
[repo]
trusted_bots = ["shipyard-agents[bot]"]
skip_labels = []
strip_label_prefixes = ["size:", "peer:", "verify:"]
gate_label = ""            # e.g. "rfc" or "language" for operator-gated design changes
gate_ruled_label = ""      # defaults to "<gate_label>:ruled"
required_checks = ["pr-review"] # check contexts that must pass before reconcile merges a managed PR
max_rounds = 3                  # fix rounds dispatched for failing required checks before bouncing
max_merge_rounds = 3            # merge-conflict recovery dispatches before bouncing
max_concurrent_prs = 4     # active managed PRs + claimed issues without a PR
default_tier = "t2"        # agent:<tier> applied to newly claimed issues

[prompts]
agent = ".github/shipyard/prompts/agent.md"
review = ".github/shipyard/prompts/review.md"
triage = ".github/shipyard/prompts/triage.md"
plan = ".github/shipyard/prompts/plan.md"
```

If an executable `.github/shipyard/check-changed` script exists in the repo, `run-agent` delegates local hand-in verification to it automatically (otherwise it validates `.commit-message` and runs `cargo fmt` + `cargo check --locked --all-targets` on touched Rust crates if `Cargo.toml` is present). If `.github/shipyard/setup-env` exists on `origin/main`, lane workflows run it after checkout (from `origin/main` only, with tokens scrubbed) to apply repo-owned `GITHUB_ENV` / `GITHUB_PATH` settings.

### Declarative passes

Add a pass to `.github/shipyard/config.toml` on `main`, for example:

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

These values are the defaults. Enabled pass labels automatically join
`skip_labels`. A labeled parent receives an audit; planned child issues are
attached as `sub_issues` and as `blocked_by` dependencies. When the children
close, the parent wakes for verification, which can complete and close it,
create another bounded round, or request `needs:human`. Completion removes the
pass label and applies `on_complete_labels`. Only trusted maintainers should
edit prompts, skills, and verification shell commands; public issue and label
triggers must be trusted.

Scaffold the optional caller with `./orchestration/bootstrap <owner>/<repo>
--workflows .github/workflows --include-pass`. It listens for labeled/closed
issues and manual `issue`/`label` dispatches. The caller grants `checks: read`
for the reusable pass workflow. On public repositories, the account used by
`clock` to dispatch must be trusted by the repository. With safety sweeps enabled,
`clock` recovers dropped close webhooks by dispatching at most one eligible,
unblocked, unfinished pass parent per tick when its latest round's children are
closed (or it has never run); it skips active runs and human holds. `--dry-run`
previews and `--no-sweep` disables this recovery.

### Event-driven PR reconciliation

Scaffold the optional caller with `./orchestration/bootstrap <owner>/<repo> --workflows .github/workflows --include-pr-reconcile`. It writes `pr-reconcile.yml` delegating to `ianzepp/shipyard/.github/workflows/shipyard-pr-reconcile.yml@<ref>`, which reconciles managed PRs inside Actions and replaces the hub reconciler's 90s PR polling loop for that repository. Triggers: `workflow_run` (`CI`, `PR review`, `completed`) reconciles the associated PR or sweeps all open managed PRs when the run has none; `push` to `main` sweeps open managed PRs, including bounded merge-conflict recovery; `workflow_dispatch` takes an optional `pr` number for a targeted run or full sweep. Passing PRs are squash-merged, failing required checks dispatch `fix` rounds up to `[repo].max_rounds`, conflicts dispatch merge recovery up to `[repo].max_merge_rounds`, and exhausted rounds bounce the issue to `needs:human`. Required checks come from `[repo].required_checks` (default `["pr-review"]`). After enabling it, set `reconciler = false` for the repo in the hub `repos.toml` so the polling loop does not race the event-driven merges and dispatches.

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

## 5. Wire Control Plane & Smoke-Test

1. Register the org's App installation (or PAT) and target repo in your scheduler/reconciler config (`repos.toml`), setting `public = true` for public repos and matching `required_checks` (default `["pr-review"]`).
2. Run read-only dry-runs of your slot allocator and reconciler against `<owner>/<repo>` to verify auth and rate-limit isolation.
3. Open one small, genuinely useful issue on `<owner>/<repo>` labeled `status:auto` + `status:triage` and verify the full end-to-end chain:
   - `Status Triage` runs as `<app-slug>[bot]` and transitions to `status:ready`
   - `Status Ready` chains immediately and promotes to `status:pick`
   - Slot allocator claims (`status:claimed`) → `Status Claimed` opens `shipyard/issue-<n>` PR (customize the namespace with `[repo].branch_prefix` in `.github/shipyard/config.toml`)
   - `PR review` runs and passes → reconciler squash-merges and deletes the branch (hub reconciler, or `pr-reconcile.yml` when event-driven reconciliation is enabled)

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| Label transition does not trigger downstream workflow | Job wrote with `GITHUB_TOKEN` (GitHub suppresses Actions recursion) | Verify `APP_ID` + `APP_PRIVATE_KEY` (or `AGENT_TOKEN`) secrets exist on the repo/org |
| `403 Resource not accessible by integration` on reads | Caller workflow missing `issues` / `pull-requests` permissions | Re-run `./orchestration/bootstrap` so callers declare `issues: write` and `pull-requests: read` |
| `403 Resource not accessible by integration` on `/commits/<sha>/statuses` in a private repo | `pr-reconcile.yml` or `status-stuck.yml` caller missing `statuses: read` | Add `statuses: read` to the caller's `permissions`, or re-run `./orchestration/bootstrap` |
| Public repo skips automation on bot-labeled issue | Bot login not in `trusted_bots` | Add `<app-slug>[bot]` to `.github/shipyard/config.toml` and `SHIPYARD_TRUSTED_BOTS` in runner `.env` |
| `Status Claimed` / `Agent` fails to find `models.toml` | `MODELS_TOML` not set and not in `$LANE_DIR/../../cache/models.toml` | Export `MODELS_TOML` in the runner's `.env` |
