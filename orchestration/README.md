# Shipyard Orchestration

Reusable, org-agnostic GitHub Actions workflows and pipeline scripts for turning GitHub issues into reviewed, merged pull requests across any organization or repository.

## Reusable Workflows (`.github/workflows/shipyard-*.yml`)

| Workflow | Trigger Pattern | Purpose |
|---|---|---|
| `shipyard-status-triage.yml` | `issues: [labeled]` (`status:triage`) | Triage against `main` + open issues; routes to `status:ready`, `status:plan`, `needs:judge`, `needs:cto`, `status:parked` + `needs:human`, or closed |
| `shipyard-status-plan.yml` | `issues: [labeled]` (`status:plan`) | Single-pass spec clarification delta in `<!-- plan -->` body block → `status:ready` |
| `shipyard-status-ready.yml` | `issues: [labeled]` (`status:ready` + `status:auto`/`p0`/`p1`) | Deterministic zero-LLM promotion to `status:pick` |
| `shipyard-status-claimed.yml` | `issues: [labeled]` (`status:claimed`) | Event-driven round-1 implementation on an agent lane |
| `shipyard-agent.yml` | `workflow_dispatch` | Follow-up implement / fix / merge / part rounds |
| `shipyard-pr-review.yml` | `pull_request` | Read-only LLM PR review (`blocking` vs `follow-up`) |
| `shipyard-needs-cto.yml` | `issues: [labeled]` (`needs:cto`) | Binding technical ruling + automated routing |
| `shipyard-needs-judge.yml` | `issues: [labeled]` (`needs:judge`) | Binding review-dispute adjudication on failed PRs |
| `shipyard-status-reject.yml` | `issues: [labeled]` (`status:reject`) | Reviews `no-change-open` agent rejections + scrubs illegal `Done when` items |
| `shipyard-needs-compact.yml` | `issues: [labeled]` (`needs:compact` / long `needs:human`) | Compacts noisy issues into clean replacements preserving dependency edges |
| `shipyard-needs-ceo.yml` | `issues: [labeled]` (`needs:ceo`) | Repo-wide pipeline health & backlog orchestration pass |
| `shipyard-pr-audit.yml` | `workflow_dispatch` | Holistic post-merge PR audit against live `main` |

## Authentication Modes

Every event-chaining workflow resolves credentials automatically in priority order:

1. **GitHub App (recommended for org-admin setups):** Set `APP_ID` and `APP_PRIVATE_KEY` secrets (org or repo level). Each job mints a least-privilege, repo-scoped installation token via `actions/create-github-app-token@v2`.
2. **Fine-Grained PAT (self-service for repo admins without org admin):** Set `AGENT_TOKEN` as a repo secret scoped to the target repository (`Contents: R/W`, `Issues: R/W`, `Pull requests: R/W`, `Actions: R/W`, `Metadata: R`). Enables full `on: issues: [labeled]` and `on: pull_request` event chaining.
3. **`github.token` fallback:** Used automatically for read-only calls (`GH_READ_TOKEN`), PR review posting (so reviews always post as a bot), and single-step runs when neither App secrets nor `AGENT_TOKEN` are set.

## Runner Configuration

Pass `runs_on` as a JSON array string (default `'["self-hosted", "shipyard"]'`). A single repo-level runner labeled `shipyard` can handle all roles for a low-volume repo, or an org can pass role-specific pools (e.g. `'["self-hosted", "org-agent"]'`).

Optional runner `.env` variables:
* `LANE_DIR` — persistent workspace directory for reused repo clones (defaults to `$RUNNER_TEMP/shipyard-lane`).
* `MODELS_TOML` — path to `models.toml` (auto-discovered at `$LANE_DIR/../../cache/models.toml` or `~/.config/shipyard/models.toml`).
* `SHIPYARD_TRUSTED_BOTS` — comma-separated list of automation bot logins (e.g. `my-org-agents[bot]`).
* `SHIPYARD_GIT_NAME` / `SHIPYARD_GIT_EMAIL` — commit identity for agent commits.
* `SHIPYARD_MIRROR_BASE` — optional local LAN git mirror prefix (e.g. `git@mirror.local:`) to speed up unshallowing large repos.

## Optional Repo Configuration (`.shipyard/config.toml`)

Repositories can customize prompts, labels, and local proof checks without modifying Shipyard:

```toml
[repo]
trusted_bots = ["my-org-agents[bot]"]
skip_labels = []
strip_label_prefixes = ["size:", "peer:", "verify:"]
gate_label = ""            # e.g. "rfc" or "language" for operator-gated design changes
gate_ruled_label = ""      # defaults to "<gate_label>:ruled"
low_priority_labels = []

[prompts]
# Inline text or repo-relative path (also auto-loads .shipyard/prompts/<stage>.md)
agent = ".shipyard/prompts/agent.md"
review = ".shipyard/prompts/review.md"
triage = ".shipyard/prompts/triage.md"
plan = ".shipyard/prompts/plan.md"
```

If an executable `.shipyard/check-changed` exists in the repository, `run-agent` delegates local hand-in verification to it automatically.

## Bootstrapping a Consumer Repository

```bash
# 1. Sync standard Shipyard labels to the repository
./orchestration/bootstrap owner/repo --labels

# 2. Scaffold thin caller workflows
./orchestration/bootstrap owner/repo \
  --workflows /path/to/repo/.github/workflows \
  --runs-on '["self-hosted", "shipyard"]'
```
