# README Archetypes

Match layout and visual energy to what the repository actually is. A systems
compiler should not look like a SaaS landing page, and a visual web app should
not open with a plain wall of text.

## Quick Classification

| Archetype | Signals in repo | Hero style | Primary 30-second proof |
| --- | --- | --- | --- |
| **CLI / Developer Tool** | `bin`, `cmd/`, `clap`/`cobra`/`click`, subcommands | Editorial or compact centered | Real command + crisp terminal output (or `vhs` GIF) |
| **Library / SDK / Language** | `lib.rs`, `src/index.ts`, `pyproject.toml` package, `examples/` | Editorial | Minimal runnable snippet + result |
| **Web App / UI Tool** | Frontend framework, components, screenshots, deploy config | Showcase centered | `<picture>` dark/light screenshot or short demo GIF |
| **Skill Pack / Framework / Monorepo** | Multiple `skills/`, `packages/`, `crates/`, plugin manifests | Hybrid (crisp hero + visual map) | Mermaid pipeline/architecture map + routing table |
| **Internal / Experimental / Infra** | Runbooks, terraform/systemd/docker ops, private or prototype repo | Strict editorial (minimal) | Status alert (`[!NOTE]`/`[!WARNING]`) + architecture Mermaid |

---

## 1. CLI / Developer Tool

**Tone:** crisp, practical, zero fluff. Readers want to see what running it
looks like, install it in one paste, and find the commands they need.

**Section blueprint:**
1. **Hero** — `# name`, 1–2 sentence pitch, 2–4 live badges, quick-jump links.
2. **Demo / First Run** — 1 copy-clean command + real output block (or terminal
   GIF if present).
3. **Install** — primary package manager visible; alternate OS / Cargo / Go /
   Docker / from-source methods in `<details>`.
4. **Usage / Commands** — compact command table (`Command | Purpose`) + 2–3
   high-value recipes.
5. **Configuration & Flags** — top 3–5 options inline; full flag/env table in
   `<details>`.
6. **How It Works** *(optional)* — compact `flowchart LR` Mermaid diagram if the
   pipeline is non-obvious.
7. **Development / License** — build & test commands, license link.

---

## 2. Library / SDK / Language

**Tone:** editorial, precise, evidence-first. Readers evaluate API ergonomics in
under 30 seconds before reading architecture details.

**Section blueprint:**
1. **Hero** — `# name`, 1-sentence value prop + target runtime/ecosystem,
   registry/CI/license badges.
2. **Quick Start** — install snippet + **complete, minimal runnable example**
   showing the core API (grounded in live exports/tests).
3. **Why / Key Capabilities** — 3–5 bold-lead bullets or a Before/After `diff`
   or comparison table.
4. **Architecture / Modules** — compact Mermaid diagram and/or module table
   linking to `docs/` and `examples/`.
5. **Benchmarks / Guarantees** *(only if backed by repo scripts/results)* —
   concise table + link to methodology/reproduction command.
6. **Development & License** — test/check commands, contribution/license links.

---

## 3. Web App / Full-Stack / UI Tool

**Tone:** visual showcase with fast local onboarding.

**Section blueprint:**
1. **Showcase Centered Hero** — `<picture>` dark/light logo (if present), crisp
   tagline, live demo / CI / release / license badges, quick-jump bar.
2. **Visual Preview** — `<picture>` light/dark screenshot or demo GIF right
   under the hero.
3. **Highlights** — scannable 2-column feature table or tight bold-lead bullets
   (what users can do, not internal framework trivia).
4. **Architecture / Stack** — compact Mermaid diagram showing frontend, API,
   workers, and storage.
5. **Local Development** — prerequisites (`> [!IMPORTANT]` if non-obvious),
   3-step clone/env/run block; full `.env` variable table inside `<details>`.
6. **Deployment** — primary deploy target visible, alternatives in `<details>`.
7. **License**.

---

## 4. Skill Pack / Plugin / Framework / Monorepo

**Tone:** structured navigator — readers need to see how the parts connect and
where to enter.

**Section blueprint:**
1. **Hero** — `# name`, clear system framing, badges, quick-jump bar.
2. **System Map / Pipeline** — native Mermaid diagram (or clean compact ASCII
   pipeline) showing how components flow together.
3. **Where to Start** — routing table (`Situation | Start with`) so newcomers
   pick an entry point immediately.
4. **Catalog** — concise table of packages/skills/crates with 1-line purpose and
   links to each component's README/SKILL.
5. **Install / Setup** — primary harness/tooling visible; alternate setups in
   `<details>`.
6. **Layout & Principles** — compact directory sketch (high-level only) + core
   design rules + license.

---

## 5. Internal / Experimental / Infra Repo

**Tone:** strict editorial, operational, low-ceremony. Skip marketing copy,
centered HTML heroes, and badge rows unless CI/status badges genuinely help.

**Section blueprint:**
1. **Header + Status Alert** — `# name`, 1–2 sentence charter, plus a
   `> [!NOTE]` or `> [!WARNING]` if experimental, internal-only, or
   host-specific.
2. **Architecture & Boundaries** — compact Mermaid diagram showing hosts,
   services, ports, or repo ownership boundaries.
3. **Common Commands / Runbook** — copy-ready build, test, deploy, and inspect
   commands.
4. **Configuration & Secrets** — env vars or config paths (never secret values)
   in a table or `<details>`.
5. **Related Repos / Docs** — direct links to sibling repos, dashboards, or
   `docs/`.
