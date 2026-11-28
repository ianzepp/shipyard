# Dependency Policy

Ecosystem dependency hygiene for `housekeeping` Step 1.3 or intentional
dependency upgrades.

## Global Rules

- Keep ecosystem lockfiles pinned; treat missing lockfiles in package-managed
  components as housekeeping debt.
- Configure minimum package release age / cooldown where supported (**7 days**
  default if the repo has no preference; narrow only for trusted packages).
- Never upgrade packages merely for freshness — only to restore installability,
  fix a build/lint/test blocker, or satisfy repo policy.
- Before any intentional version change, check primary advisories (ecosystem
  audit tooling, OSV, GitHub Advisories, vendor incident reports) for
  compromise, malware, or hijack; stop on suspicious signals; keep lockfiles
  pinned and note the reason in the report.
- **Lockfile drift:** keep expected lockfile changes from intentional
  reinstalls; treat unexpected lockfile drift during non-upgrade maintenance as
  a finding to inspect before keeping.

## Clean Environment (Build/Check Only — Never Tests)

Clean/wipe commands (`cargo clean`, removing `node_modules`) are opt-in only
when requested or a stale build/install is suspected. Never wipe shared global
caches by default.

| Ecosystem | Clean-env build/check | Release-age control |
| --- | --- | --- |
| Rust | `cargo check` / `cargo build` | Preserve `Cargo.lock` (note lack of native cooldown) |
| npm | `npm ci` + project build | `min-release-age` |
| pnpm | `pnpm install --frozen-lockfile` + build | `minimumReleaseAge` / `minimumReleaseAgeExclude` |
| Yarn | `yarn install --frozen-lockfile` + build | `npmMinimalAgeGate` / `npmPreapprovedPackages` |
| Bun | `bun install --frozen-lockfile` + build | `minimumReleaseAge` |
| Go | Repo-native refresh + `go build` | Pin `go.mod` / `go.sum` |
| Python (`uv`/Poetry/pip) | `uv sync` / `poetry install` / `pip install -r …` + check/build | `uv`: `exclude-newer`; `pip`: preserve existing timestamp gates |
