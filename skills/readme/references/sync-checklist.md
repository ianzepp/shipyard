# Ground-Truth Sync Checklist

Use this checklist in **Sync**, **Redesign**, **Bootstrap**, and **Audit** modes
to verify `README.md` against the live repository before writing or editing.

## 1. Git Drift Since Last README Touch

Run `readme-audit.py` (or inspect `git log` manually):

- Find the last commit that modified `README.md`.
- Scan commits since then for:
  - New or removed commands, subcommands, flags, APIs, skills, or packages.
  - Renamed binaries, crates, environment variables, or config files.
  - Changed prerequisites (Rust MSRV, Node/Python/Go version, system deps).
  - Breaking changes, new defaults, or deprecated features still advertised.
  - New or renamed `.github/workflows/` files affecting CI badges.

## 2. Manifests, Scripts & Metadata

Inspect whichever exist in the repo root (and workspace members):

| Ecosystem | Files to inspect | Facts to verify |
| --- | --- | --- |
| **Rust** | `Cargo.toml`, `rust-toolchain.toml` | Crate/bin names, feature flags, MSRV, license, install command |
| **JS / TS** | `package.json`, `tsconfig.json`, lockfile | Package name, `bin`, `scripts`, Node/Bun/pnpm requirement, license |
| **Python** | `pyproject.toml`, `setup.cfg` | Distribution name, console entrypoints, Python version, extras |
| **Go** | `go.mod`, `cmd/*` | Module path (`go install ...`), Go version, binary entrypoints |
| **Plugins / Skills** | `.claude-plugin/`, `skills/*/SKILL.md` | Plugin name, marketplace install steps, skill catalog count & names |
| **Ops / Build** | `Makefile`, `justfile`, `Dockerfile`, `docker-compose.yml`, `scripta/` | Build/test/run targets, exposed ports, container usage |
| **Legal / GitHub** | `LICENSE`, `.github/workflows/*`, `git remote -v` | Exact license name, real workflow filenames, `owner/repo` slug |

## 3. Commands, Flags & Code Examples

- **Run safe read-only checks** when cheap (e.g. `<bin> --help`,
  `just --list`, `make help`, `cargo metadata`) rather than guessing CLI flags.
- **Check every documented command:** binary name, subcommand spelling, flag
  names, default config paths, and script paths must match live code.
- **Check every code snippet:** imports, function/type names, and method
  signatures must match current public exports and `examples/` / tests.
- **Check sample output:** ensure illustrated CLI output or JSON shape reflects
  current behavior (not a removed v0 format).

## 4. Links, Anchors & Badges

- **Relative file links:** every `[label](path)` and image `src`/`srcset` must
  resolve to an existing file or directory in the repo.
- **Internal `#anchors`:** every `[label](#slug)` (including quick-jump bars)
  must match an actual heading's GitHub-generated slug.
- **Badges:** every GitHub Actions badge URL must match an existing workflow
  file in `.github/workflows/` and the repo's real `owner/repo` slug; every
  registry badge (crates.io, npm, PyPI) must match a published package name.
- **External URLs:** remove dead placeholders (`example.com`, `your-username`,
  `TODO`, broken doc links).

## 5. Visual Assets & Dark-Mode Audit

- Inspect existing images (`assets/`, `docs/`, `.github/`): reuse real visuals
  instead of leaving them unused or referencing deleted files.
- Flag transparent PNGs/SVGs with dark text/strokes that disappear in GitHub
  dark mode; upgrade to `<picture>` light/dark pairs where dark variants exist
  or note them for the user.
- Verify Mermaid diagrams parse cleanly (no unquoted parentheses/brackets in
  node labels) and still match current architecture.

## 6. Drift Prevention (What to Leave Out)

Keep `README.md` durable so it does not rot every commit:

- **Skip volatile counts and inventories:** don't list every file in `src/` or
  hardcode test counts / line counts.
- **Skip hardcoded release versions** in prose (use live badges or `latest`
  release links instead, unless pinning an MSRV/protocol version).
- **Skip duplicated encyclopedic docs:** summarize the 20% readers need on day
  one and link to `docs/` for the remaining 80%.
- **Skip ungrounded claims:** no benchmark numbers without a reproducible
  command/baseline in the repo, and no roadmap items not backed by real issues
  or plans.
