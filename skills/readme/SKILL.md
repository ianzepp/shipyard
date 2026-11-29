---
name: readme
description: Design, modernize, and synchronize GitHub README.md files with live repository truth. Combines ground-truth drift auditing (git history, manifests, CLI help, links, badges) with modern GitHub-Flavored Markdown visual craft (above-the-fold hero, native Mermaid diagrams, <details> disclosure, GitHub alerts, theme-safe assets, archetype-adaptive layouts, and anti-slop restraint). Use when creating, updating, redesigning, or auditing a README.md.
---

# README

Design and maintain `README.md` as a repository's **front door**: visually
modern, natively interactive on GitHub, and **100% grounded in live code**.

## Modes

| Mode | Use when | Scope |
| --- | --- | --- |
| **Sync** | Code, CLI, config, or architecture moved ahead of `README.md` | Audit drift and update stale/missing sections while preserving existing voice and layout (upgrade flat sections where natural) |
| **Redesign** | `README.md` feels dated, wall-of-text, or hard to scan | Rethink hierarchy, visuals, interactivity, and copy from the ground up, grounded in live code |
| **Bootstrap** | Repo has no `README.md` or only a stub | Inspect the repo, pick the fitting archetype, and craft a complete first-class README |
| **Audit** | Read-only review before a release or PR | Report drift, broken links/anchors/badges, dark-mode hazards, and prioritized visual upgrades without editing |

If the user says *"update the README"* and the README is accurate-ish with clear
drift, default to **Sync** and call out optional redesign wins. If it is a wall
of plain text or visibly dated, propose or apply **Redesign** upgrades cleanly.

## Hard Constraints

- **Repo is ground truth:** verify every command, flag, install path, file link,
  badge target, and claim against live files, manifests, or `--help`. Never
  carry forward unverified prose from an older README.
- **Front door, not junk drawer:** keep `README.md` scannable (~120–350 lines
  target). Push deep API references, specs, changelogs, and runbooks into
  `docs/` and link cleanly.
- **GitHub-native & theme-safe:** use only GFM/HTML GitHub actually renders (no
  `<style>`, `<script>`, inline `<svg>`, or `style="..."` that GitHub strips).
  Every visual must read cleanly in both **light and dark** GitHub themes.
- **Anti-slop floor:** max 4–6 live, high-signal badges (uniform style); never
  prefix every heading/bullet with emojis; no vaporware roadmaps, unverified
  benchmarks, placeholder URLs, or fragile per-file inventories.

## Workflow

1. **Run the deterministic audit** *(when `README.md` exists)*:
   ```bash
   python3 <skill-dir>/scripts/readme-audit.py --repo <repo-root>
   ```
   Review commits since the last README touch, broken relative links/anchors,
   mismatched workflow badges, dark-mode hazards, `<details>` spacing bugs, and
   prose-wall flags.
2. **Ground in live repository truth:** inspect manifests (`Cargo.toml`,
   `package.json`, `pyproject.toml`, `go.mod`, `Makefile`/`justfile`,
   `.github/workflows/`, `Dockerfile`, `LICENSE`), entrypoints / CLI `--help`,
   `examples/`, and existing visual assets (`assets/`, `docs/`). See
   [references/sync-checklist.md](references/sync-checklist.md).
3. **Choose the archetype and visual tier:** match visual energy to the repo
   instead of forcing one template everywhere — **CLI tool**, **Library/SDK**,
   **Web/UI app**, **Skill pack/Framework/Monorepo**, or **Internal/Infra**
   ([references/archetypes.md](references/archetypes.md)) — and select the
   fitting visual tier:
   - **Tier 1 (Editorial):** crisp minimal Markdown, Mermaid, `<details>`,
     copy-clean code *(default for internal/infra/minimal libs)*.
   - **Tier 2 (Modern Interactive):** dual-theme wordmark, curated badges,
     Mermaid, scannable tables, `<details>`, GitHub Alerts *(default for most
     public repos)*.
   - **Tier 3 (Flagship Studio):** full-width custom/animated SVG hero, bespoke
     animated dual-theme SVG architecture/pipeline diagrams, 2×2 visual feature
     card grids with theme-neutral SVG icons, and optional `vhs`/MP4 demos
     *(for flagship public repos or when requested)*.
4. **Compose above the fold** *(first viewport wins or loses the reader)*:
   - **5-second pitch:** clear name + 1–2 sentence value proposition stating what
     it is, who it's for, and why it exists (zero buzzword filler).
   - **Curated badge strip** *(0–6 live badges, clickable, uniform style)* +
     **quick-jump anchor bar** when the README exceeds ~120 lines.
   - **30-second proof:** put a concrete visual hook *immediately* below the
     pitch — a runnable snippet with real output, a `<picture>` dark/light
     screenshot/GIF, or a compact Mermaid pipeline — before long background prose.
5. **Design for native GitHub interactivity & rhythm:**
   - **`<details><summary>` drawers** for secondary density: alternate OS /
     package-manager installs, full CLI flag or env-var tables, sample outputs,
     troubleshooting FAQs, and directory layouts. *(Always put a blank line
     after `</summary>` so nested Markdown renders on GitHub.)*
   - **Native `mermaid` diagrams** for architecture, pipelines, state machines,
     and request flows (quote labels with `()`, `[]`, `:`; prefer compact
     `flowchart LR` over tall vertical towers; avoid hardcoded theme colors).
   - **GitHub Alerts** (`> [!NOTE]`, `[!TIP]`, `[!IMPORTANT]`, `[!WARNING]`,
     `[!CAUTION]`) sparingly for real prerequisites, breaking changes, or caveats
     — max 1–3 per README, never stacked consecutively.
   - **Scannable tables & copy-clean code:** use tables for feature matrices,
     decision routing, and Before/After comparisons; omit `$ ` prompts in
     copyable shell snippets (or separate command from output); use `diff`
     blocks for upgrades and migrations; use `<kbd>` for shortcuts.
   - **Visual rhythm:** cap paragraphs at 2–3 lines; alternate prose, visuals,
     code, tables, and `<details>` blocks. See
     [references/design-patterns.md](references/design-patterns.md).
6. **Handle visual assets intentionally:** default to Markdown, Mermaid, crisp
   code/output blocks, and existing repo images. For **Tier 3 (Flagship
   Studio)** or when asked, craft lightweight repo-local SVGs (dual-theme
   `<picture>` banners/diagrams, subtle CSS `@keyframes` animations with
   `prefers-reduced-motion`, or theme-neutral mini card icons) or `vhs` demo
   recipes — and **always render & visually inspect generated SVGs** (e.g., via
   `rsvg-convert`) before shipping so text pills, layers, and margins never
   clip. Never invent broken image paths.
7. **Verify before finishing:** re-run `readme-audit.py` and confirm zero broken
   links, dead `#anchors`, workflow badge mismatches, or `<details>` bugs. Spot-
   check documented commands against live code (`--help` or safe dry runs).
8. **Report concisely:** summarize (a) drift synced from repo truth, (b) visual
   and interactive upgrades applied, and (c) any high-leverage manual assets
   (e.g. a UI screenshot or terminal GIF) worth capturing next.

## Design Taste

- **Favor:** 5-second clarity; immediate proof before backstory; progressive
  disclosure via `<details>`; Mermaid diagrams over brittle ASCII walls;
  `<picture>` dark/light media switching; copy-ready commands; bold-lead bullets
  and compact tables; auto-updating live badges; links to `docs/` and
  `examples/`.
- **Avoid:** walls of prose; badge cemeteries; emoji prefixes on every heading;
  inline CSS / `<style>` tags (stripped by GitHub); light-only transparent PNGs;
  `$ ` prefixes that break one-click copy; nested or stacked GitHub alerts;
  hardcoded version numbers or file trees that rot every commit; marketing hype
  unsupported by code.

## Audit Script

`<skill-dir>` is this skill's install path (Claude Code plugin:
`${CLAUDE_PLUGIN_ROOT}/skills/readme`):

```bash
python3 <skill-dir>/scripts/readme-audit.py --repo <repo-root> [--readme README.md] [--json]
```

Read-only helper reporting git drift since the last README commit, detected
manifests and workflows, broken relative links and internal `#anchors`, workflow
badge mismatches, GitHub rendering/dark-mode hazards, and structural metrics.
Findings are signals to inspect, not blind auto-fix rules.

## References

- [references/design-patterns.md](references/design-patterns.md) — GitHub-safe
  hero blocks, `<picture>` dark/light switching, `<details>` drawers, Mermaid
  recipes, alerts, badges, tables, and SVG/demo guidelines
- [references/archetypes.md](references/archetypes.md) — section blueprints and
  visual tone by repository type
- [references/sync-checklist.md](references/sync-checklist.md) — ecosystem-aware
  ground-truth drift audit checklist
- [scripts/readme-audit.py](scripts/readme-audit.py) — deterministic drift,
  link/anchor, badge, and GitHub-rendering audit helper
