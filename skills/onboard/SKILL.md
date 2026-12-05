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

Ensure each runner host has `git`, `gh`, `python3`, `pi` (configured for your LLM providers), and `models.toml`, and set these variables in the runner `.env`:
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

Pass `--include-ceo`, `--include-cso`, and/or `--include-audit` to scaffold the optional callers. For CSO, configure an enabled `cso` role in the runner models.toml, then label a tracking issue `needs:cso` (optionally `cso-report`) or dispatch the caller. Configure `[cso]` `min_severity`, `accepted_risks`, and `auto_triage` in `.github/shipyard/config.toml`. Public audits require a `[cso].escrow_certificate` PEM certificate and a securely held private key; encrypted findings are posted to the tracking issue before advisory creation. Public findings go to private advisories; advisory permission failures produce only a redacted `needs:human` notice for manual private review. See the CSO section of `orchestration/README.md` for configuration and token limitations.

### Optional `.github/shipyard/config.toml`
Commit `.github/shipyard/config.toml` in the target repo to declare trusted bot logins, custom skip/gate labels, or repo-specific prompt addenda:

```toml
[repo]
trusted_bots = ["shipyard-agents[bot]"]
skip_labels = []
strip_label_prefixes = ["size:", "peer:", "verify:"]
gate_label = ""            # e.g. "rfc" or "language" for operator-gated design changes
gate_ruled_label = ""      # defaults to "<gate_label>:ruled"

[prompts]
agent = ".github/shipyard/prompts/agent.md"
review = ".github/shipyard/prompts/review.md"
triage = ".github/shipyard/prompts/triage.md"
plan = ".github/shipyard/prompts/plan.md"
```

If an executable `.github/shipyard/check-changed` script exists in the repo, `run-agent` delegates local hand-in verification to it automatically (otherwise it validates `.commit-message` and runs `cargo fmt` + `cargo check --locked --all-targets` on touched Rust crates if `Cargo.toml` is present).

### Periodic workflow dispatch

Declare schedules in `.github/shipyard/config.toml` (the named workflow must exist and support `workflow_dispatch`):

```toml
[workflows."needs-ceo.yml"]
every = "2h"

[workflows."needs-cso.yml"]
every = "7d"

[workflows."pr-audit.yml"]
every = "30m"
enabled = true
ref = "main"
inputs = { max_prs = "5" }
```

`every` accepts positive integer minutes, hours, days or weeks (`m`, `h`, `d`, `w`), or `hourly`, `daily`, `weekly`. `enabled` defaults to true; `enabled = false` or `every = "off"` disables scheduling. `ref` defaults to `main` and `inputs` to an empty table; input values are passed as strings. Tables without `every` are metadata, not schedules.

A stateless hub/VPS scheduler can read these entries, query `GET /repos/{owner}/{repo}/actions/workflows/{file}/runs?per_page=1`, compare the latest run's creation time with the interval, and POST a `workflow_dispatch` with the configured `ref` and `inputs` when due. This avoids GitHub cron jitter without repository-specific scheduling code; serialize scheduler invocations to avoid duplicate dispatches, and handle API failures and pagination/history retention conservatively. CEO and CSO dispatches with no issue number open a report issue unless an open issue already has the corresponding needs label. The bootstrap templates make the dispatch issue input optional; existing callers that require it must be updated by a workflow-authorized maintainer. Public-repository trigger authorization and CSO escrow requirements still apply.

### Prompt overlays

Layer 1 is the built-in role prompt and its safety rules. Layer 2 loads `context.md` and `<role>.md` from each `orchestration/archetypes/<name>/` listed in `[repo].archetypes`. Layer 3 loads `.github/shipyard/context.md` and `[context]` fields (`environment`, `trust_boundaries`, `sensitive_paths`, `invariants`). Layer 4 loads `.github/shipyard/prompts/<role>.md`, or the inline text or repo-relative file in `[prompts].<role>`, and the `[<role>]` section. Each overlay layer is capped at 4096 bytes. Overlays cannot override safety rules, schemas, read-only boundaries, or rulings. Review reads repository overlays and config from `origin/main`, not the pull request.

Available starter archetypes: `github-automation` (Actions trust boundaries), `cloudflare-worker` (edge and tenant isolation), `web-api` (API security), `compiler` (toolchain safety), and `ios-app` (mobile security). Enable packs with `[repo]` `archetypes = ["github-automation"]` in `.github/shipyard/config.toml`; list multiple names to compose them in order. Each pack supplies shared context and selected role checklists; missing role files are optional. All selected packs share the Layer 2 byte cap, so combining many can truncate later content.

Config resolution is `SHIPYARD_CONFIG`, `.github/shipyard/config.toml`, `.github/shipyard.toml`, then legacy `.shipyard/config.toml`. Local `run-agent` and `check-changed` hooks prefer `.github/shipyard/` with a legacy `.shipyard/` fallback.

## 5. Wire Control Plane & Smoke-Test

1. Register the org's App installation (or PAT) and target repo in your scheduler/reconciler config (`repos.toml`), setting `public = true` for public repos and matching `required_checks` (default `["pr-review"]`).
2. Run read-only dry-runs of your slot allocator and reconciler against `<owner>/<repo>` to verify auth and rate-limit isolation.
3. Open one small, genuinely useful issue on `<owner>/<repo>` labeled `status:auto` + `status:triage` and verify the full end-to-end chain:
   - `Status Triage` runs as `<app-slug>[bot]` and transitions to `status:ready`
   - `Status Ready` chains immediately and promotes to `status:pick`
   - Slot allocator claims (`status:claimed`) → `Status Claimed` opens `shipyard/issue-<n>` PR (customize the namespace with `[repo].branch_prefix` in `.github/shipyard/config.toml`)
   - `PR review` runs and passes → reconciler squash-merges and deletes the branch

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| Label transition does not trigger downstream workflow | Job wrote with `GITHUB_TOKEN` (GitHub suppresses Actions recursion) | Verify `APP_ID` + `APP_PRIVATE_KEY` (or `AGENT_TOKEN`) secrets exist on the repo/org |
| `403 Resource not accessible by integration` on reads | Caller workflow missing `issues` / `pull-requests` permissions | Re-run `./orchestration/bootstrap` so callers declare `issues: write` and `pull-requests: read` |
| Public repo skips automation on bot-labeled issue | Bot login not in `trusted_bots` | Add `<app-slug>[bot]` to `.github/shipyard/config.toml` and `SHIPYARD_TRUSTED_BOTS` in runner `.env` |
| `Status Claimed` / `Agent` fails to find `models.toml` | `MODELS_TOML` not set and not in `$LANE_DIR/../../cache/models.toml` | Export `MODELS_TOML` in the runner's `.env` |
