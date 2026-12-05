# Shipyard Orchestration

Reusable, org-agnostic GitHub Actions workflows and pipeline scripts for turning GitHub issues into reviewed, merged pull requests across any organization or repository.

> Looking for an agent-executable onboarding runbook? See [`skills/onboard/SKILL.md`](../skills/onboard/SKILL.md).

## Reusable Workflows (`.github/workflows/shipyard-*.yml`)

| Workflow | Trigger Pattern | Purpose |
|---|---|---|
| `shipyard-status-triage.yml` | `issues: [labeled]` (`status:triage`) | Triage against `main` + open issues; routes to `status:ready`, `status:plan`, `needs:judge`, `needs:cto`, `status:parked` + `needs:human`, or closed |
| `shipyard-status-plan.yml` | `issues: [labeled]` (`status:plan`) | Single-pass spec clarification delta in `<!-- plan -->` body block → `status:ready` |
| `shipyard-status-ready.yml` | `issues: [labeled]` (`status:ready` + `status:auto`/`p0`/`p1`) | Deterministic zero-LLM promotion to `status:pick` |
| `shipyard-status-stuck.yml` | `pull_request: [labeled]` (`status:stuck`) / dispatch | Guarded, read-only model diagnosis and one-shot managed PR recovery |
| `shipyard-status-claimed.yml` | `issues: [labeled]` (`status:claimed`) | Event-driven round-1 implementation on an agent lane |
| `shipyard-agent.yml` | `workflow_dispatch` | Follow-up implement / fix / merge / part rounds |
| `shipyard-pr-review.yml` | `pull_request` | Read-only LLM PR review (`blocking` vs `follow-up`) |
| `shipyard-needs-cso.yml` | `issues: [labeled]` (`needs:cso`) | Security ruling and automated routing |
| `shipyard-needs-cto.yml` | `issues: [labeled]` (`needs:cto`) | Binding technical ruling + automated routing |
| `shipyard-needs-judge.yml` | `issues: [labeled]` (`needs:judge`) | Binding review-dispute adjudication on failed PRs |
| `shipyard-status-reject.yml` | `issues: [labeled]` (`status:reject`) | Reviews `no-change-open` agent rejections + scrubs illegal `Done when` items |
| `shipyard-needs-auditor.yml` | `issues: [labeled]` (`needs:auditor`) or dispatch | Read-only research of an issue-defined scope, followed by a report and close |
| `shipyard-needs-compact.yml` | `issues: [labeled]` (`needs:compact` / long `needs:human`) | Compacts noisy issues into clean replacements preserving dependency edges |
| `shipyard-needs-cso.yml` | `issues: [labeled]` (`needs:cso`) or `workflow_dispatch` | Threat-model-first security audit and private disclosure |
| `shipyard-needs-ceo.yml` | `issues: [labeled]` (`needs:ceo`) | Repo-wide pipeline health & backlog orchestration pass |
| `shipyard-pr-audit.yml` | `workflow_dispatch` | Holistic post-merge PR audit against live `main` |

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

## Optional Repo Configuration (`.github/shipyard/config.toml`)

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

[prompts]
# Inline text or repo-relative path (also auto-loads .github/shipyard/prompts/<stage>.md)
agent = ".github/shipyard/prompts/agent.md"
review = ".github/shipyard/prompts/review.md"
triage = ".github/shipyard/prompts/triage.md"
plan = ".github/shipyard/prompts/plan.md"
```

Shipyard creates `shipyard/issue-<n>` branches by default. `[repo].branch_prefix` takes precedence over `SHIPYARD_BRANCH_PREFIX`; existing `agent/` branches remain recognized during migration.

If an executable `.github/shipyard/check-changed` exists in the repository, `run-agent` delegates local hand-in verification to it automatically.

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
  --runs-on '["self-hosted", "shipyard"]' --include-cso

# 3. Enable automatic branch cleanup on merge
gh api -X PATCH repos/<owner>/<repo> -F delete_branch_on_merge=true
```
