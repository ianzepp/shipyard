# Modern GitHub README Design Patterns

Concrete, GitHub-safe GFM and HTML recipes for [readme](../SKILL.md). Every
pattern here renders natively on github.com in both light and dark themes with
zero JavaScript or stripped CSS.

## 1. Above-the-Fold Hero Blocks

Pick the hero that matches the repo's [archetype](archetypes.md).

### Editorial Hero (Libraries, CLIs, Compilers, Infra)

Crisp, scannable, zero fluff — gets straight to runnable proof:

```markdown
# my-tool

Fast, zero-dependency static analyzer for SQL migrations. Catches destructive
schema changes in CI before they touch production.

[![CI](https://github.com/owner/my-tool/actions/workflows/ci.yml/badge.svg)](https://github.com/owner/my-tool/actions/workflows/ci.yml)
[![Crates.io](https://img.shields.io/crates/v/my-tool?style=flat-square)](https://crates.io/crates/my-tool)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](LICENSE)

[Quick Start](#quick-start) · [Rules](#rules) · [Configuration](#configuration) · [Docs](docs/)
```

### Showcase Centered Hero (Public Apps, Frameworks, Flagship Tools)

Use `<div align="center">` paired with `<picture>` theme switching and a
single-row badge strip:

```html
<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.svg" />
  <img alt="Project Name" src="assets/logo-light.svg" width="260" />
</picture>

<h3>One-line outcome-oriented tagline that passes the 5-second test.</h3>

<p>
  <a href="https://github.com/owner/repo/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/owner/repo/actions/workflows/ci.yml/badge.svg" /></a>
  <a href="https://github.com/owner/repo/releases/latest"><img alt="Release" src="https://img.shields.io/github/v/release/owner/repo?style=flat-square" /></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/owner/repo?style=flat-square" /></a>
</p>

<p>
  <a href="#quick-start">Quick Start</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="docs/">Documentation</a>
</p>

</div>
```

Follow immediately with a **30-second proof** (terminal demo, `<picture>`
screenshot, runnable snippet + output, or compact Mermaid flow) before writing
background prose.

## 2. GitHub HTML Whitelist & Dark/Light Mode Safety

GitHub sanitizes Markdown HTML aggressively:

- **Allowed:** `<div align>`, `<p align>`, `<picture>`, `<source media srcset>`,
  `<img src alt width height align>`, `<details>`, `<summary>`, `<table>`,
  `<thead>`, `<tbody>`, `<tr>`, `<th>`, `<td>`, `<kbd>`, `<sub>`, `<sup>`,
  `<br>`, `<a href>`, `<h1>`–`<h6>`, `<strong>`, `<em>`, `<code>`, `<pre>`.
- **Stripped:** `<style>`, `<script>`, `<iframe>`, inline `<svg>`, `style="..."`
  attributes, custom CSS classes. Never rely on inline styles for spacing or
  colors.
- **Theme-aware media:** always use `<picture>` with `prefers-color-scheme`
  when a graphic has dark ink or light backgrounds (prefer `<picture>` over the
  older `#gh-dark-mode-only` / `#gh-light-mode-only` URL hash trick).
- **Avoid light-only transparent PNGs:** dark text/arrows on a transparent PNG
  vanish in dark mode. Either provide a dark/light `<picture>` pair or give
  screenshots a crisp subtle frame/background that reads well in both themes.

## 3. Native Interactivity with `<details><summary>`

`<details>` is GitHub's strongest interactive primitive: keep the happy path
visible and tuck secondary density behind expandable drawers.

> [!IMPORTANT]
> Always leave a **blank line** immediately after `</summary>` (and before
> `</details>`). Without it, GitHub renders nested Markdown tables, lists, and
> fenced code blocks as raw text.

### Multi-Platform Install Drawer

Show the primary install command directly, and fold secondary install methods:

````markdown
## Install

```bash
brew install owner/tap/tool
```

<details>
<summary>Other install methods (Cargo, Linux binary, Docker, from source)</summary>

**Cargo**
```bash
cargo install tool
```

**Prebuilt Linux binary**
```bash
curl -fsSL https://github.com/owner/tool/releases/latest/download/tool-linux-x86_64.tar.gz | tar -xz
```

**From source**
```bash
git clone https://github.com/owner/tool.git
cd tool && cargo build --release
```

</details>
````

### Collapsible Reference Table (CLI Flags / Env Vars / Config)

Show the 3–5 most common options inline; put the full matrix in `<details>`:

```markdown
<details>
<summary>All CLI flags and environment variables</summary>

| Flag | Env Var | Default | Purpose |
| --- | --- | --- | --- |
| `--config <path>` | `TOOL_CONFIG` | `./tool.toml` | Config file path |
| `--format <fmt>` | `TOOL_FORMAT` | `text` | Output format (`text`, `json`, `sarif`) |
| `--strict` | `TOOL_STRICT` | `false` | Treat warnings as errors |

</details>
```

Other high-value uses for `<details>`: long sample outputs, troubleshooting
FAQs, migration notes, and expandable directory trees.

## 4. Native Mermaid Diagrams

GitHub renders `mermaid` code blocks natively in light and dark mode — far
easier to maintain than exported architecture PNGs and cleaner than wide ASCII
boxes.

### Design Rules

- **Prefer horizontal (`flowchart LR`)** for pipelines and request paths so the
  diagram fits comfortably in one viewport instead of creating a tall column.
- **Quote labels with punctuation:** wrap labels containing `()`, `[]`, `:`,
  `/`, or `<` in double quotes: `parse["Parse (AST)"]`.
- **Keep node count tight:** aim for 4–10 nodes; use `subgraph` to group
  layers cleanly. If a diagram needs 20+ nodes, summarize in the README and put
  the deep diagram in `docs/`.
- **Stay theme-neutral:** let GitHub's Mermaid theme handle light/dark fills.
  Avoid hardcoded white/black `style` fills that look broken in the opposite
  theme.

### Compact Pipeline Pattern

````markdown
```mermaid
flowchart LR
    A["Input Source"] --> B["Parse & Validate"]
    B --> C{"Check Mode"}
    C -- "check" --> D["Diagnostics"]
    C -- "build" --> E["Optimize & Emit"]
    E --> F["Artifact"]
```
````

### Sequence / Interaction Pattern

````markdown
```mermaid
sequenceDiagram
    participant CLI
    participant Server
    participant Worker
    CLI->>Server: POST /jobs (spec)
    Server-->>CLI: 202 Accepted (job_id)
    Server->>Worker: Dispatch slice
    Worker-->>Server: Verified result
```
````

When **compact ASCII** is still better: directory trees (`tree` output) or
ultra-compact CLI status/pipeline bars where monospace alignment is the whole
point.

## 5. GitHub Alerts (Callouts)

GitHub natively styles five semantic callouts:

```markdown
> [!NOTE]
> Useful background context the reader can skim safely.

> [!TIP]
> A practical shortcut or workflow win.

> [!IMPORTANT]
> Prerequisite or contract the reader needs before running commands.

> [!WARNING]
> Breaking behavior, caveat, or sharp edge requiring attention.

> [!CAUTION]
> Destructive or irreversible action risk.
```

**Restraint rules:** use 0–3 alerts across an entire README; keep each to 1–3
lines; **never** stack two alerts back-to-back or nest them inside each other.

## 6. Badge Craft

Badges are status telemetry, not wallpaper.

- **Cap at 4–6 badges** in a single visual row. If badges wrap onto 2–3 rows,
  cut them.
- **Keep style uniform:** pick one Shields style (`flat-square` or `flat` or
  `for-the-badge`) across all Shields badges.
- **Make every badge clickable:** link CI badges to the workflow page, version
  badges to the package registry or Releases, license badges to `LICENSE`.
- **High-signal badges only:** CI status (native GitHub Actions URL
  `https://github.com/<owner>/<repo>/actions/workflows/<file>/badge.svg`),
  latest version/release, package registry, license, docs/demo link.
- **Skip noise:** "Made with Love", "PRs Welcome", static hardcoded version or
  coverage badges, language-percent badges (GitHub already renders the language
  bar in the sidebar).

## 7. Copy-Ready Code, Real Output, and Diffs

GitHub adds a one-click Copy button to every fenced code block.

- **Omit `$ ` shell prompts** on copyable commands so pasting works cleanly:
  ````markdown
  ```bash
  my-tool check ./migrations
  ```
  ````
- **Separate command from sample output** (or tuck long output into `<details>`):
  ````markdown
  ```text
  PASS  001_create_users.sql
  FAIL  002_drop_email.sql:3  destructive DROP COLUMN without backfill guard
  ```
  ````
- **Use `diff` blocks** to show migrations or "before vs after" impact visually:
  ````markdown
  ```diff
  - retries = 3
  + [retry]
  + max_attempts = 3
  + backoff = "exponential"
  ```
  ````
- **Use `<kbd>`** for keyboard shortcuts: `Press <kbd>⌘</kbd> + <kbd>K</kbd> to open the palette.`

## 8. Scannable Tables & Side-by-Side Comparisons

Use tables to replace dense prose lists:

- **Routing / "Where to start" table:** `Situation | Start with`
- **Feature / support matrix:** concise labels or restrained semantic icons
  (`✅` / `🚧` / `—`)
- **Side-by-side Before / After code** *(requires HTML `<table>` because pure
  Markdown tables cannot hold multiline fenced blocks)*:

```html
<table>
<tr>
<th>Before</th>
<th>After</th>
</tr>
<tr>
<td>

```ts
// Verbose boilerplate
```

</td>
<td>

```ts
// Concise API
```

</td>
</tr>
</table>
```

*(Keep blank lines around fenced code blocks inside `<td>` so GitHub parses
them as highlighted Markdown.)*

## 9. Visual Rhythm & Restraint

- **Paragraph ceiling:** max 2–3 lines per paragraph. Break longer explanations
  into a 1-line lead-in + concise bullets with **bold lead-ins**.
- **Alternating cadence:** vary the visual element every 1–2 sections (prose →
  code → diagram → table → `<details>`). Avoid three heavy blocks in a row or
  four walls of prose in a row.
- **Emoji discipline:** default to **none on headings**. If a showcase repo uses
  icons, limit them to semantic table cells (`✅` / `🚧`) or a tiny consistent
  set — never emoji soup on every bullet.
- **Section budget:** 5–8 top-level `##` headings. Push deep guides into `docs/`
  and link from a concise `## Documentation` map.

## 10. Tier 3 (Flagship Studio): Animated SVGs, Diagrams & Feature Cards

Default to Markdown, Mermaid, and existing repo assets (Tiers 1–2). Escalate to
**Tier 3 (Flagship Studio)** when the user asks for higher visual polish or on
flagship public repositories.

### Pure CSS Animations Inside Repo-Local SVGs

GitHub strips `<style>` from Markdown HTML, **not** from repo-local `.svg` files
loaded via `<img>` or `<picture>`. That enables crisp, sub-30 KB vector
animations with zero JS and zero GIF blur:

- **High-craft subtle motion:** animated `stroke-dashoffset` signal flow along
  pipeline/architecture diagrams, gentle ambient motion in a hero scene (or a
  slow night→dawn→day→dusk crossfade), or blinking terminal cursors.
- **Required safeguards:**
  - Always include `@media (prefers-reduced-motion: reduce)` disabling motion.
  - Make frame `0%` a complete, balanced composition for static thumbnails and
    reduced-motion viewers.
  - **XML safety:** never put bare `&` inside SVG `<style>` comments or
    selectors — it breaks XML parsing and blanks the image.
  - **`<tspan>` whitespace:** SVG/XML collapses leading/trailing spaces between
    adjacent `<tspan>` tokens (breaking inline code cards like `let x` →
    `letx`). Set `xml:space="preserve"` and use `&#160;` around tokens inside
    syntax-highlighted SVG code snippets.
  - **True vector shapes:** avoid masking shapes with background-colored circles
    or rects; use real `<path>` geometry so gradients and animated backdrops
    never reveal ghost shapes.
  - **Org profile READMEs (`.github/profile/README.md`):** keep the `.github`
    repo public, store SVGs in `profile/assets/`, and reference them as
    `assets/<file>.svg` relative to `profile/`.
  - **System font stacks only:** GitHub's CSP blocks remote `@font-face` loads
    inside SVGs (`ui-sans-serif, system-ui, -apple-system, sans-serif` and
    `ui-monospace, SFMono-Regular, Menlo, monospace`).
  - **Always render & inspect before shipping:** convert every hand-authored SVG
    to PNG locally (e.g. `rsvg-convert -w 1200 asset.svg -o preview.png`) and
    inspect it visually to catch pill-width overflow, corner clipping, or layer
    overlaps.

### Dual-Theme Bespoke SVG Diagrams vs Mermaid

Use `<picture>` with `-dark.svg` / `-light.svg` when a flagship pipeline or
architecture diagram benefits from card typography, pill labels, subtle dot
grids, and animated flow arrows. Keep coordinates clean and symmetric, and
reserve bespoke SVGs for stable high-level architecture so they stay easy to
maintain.

### 2×2 Studio Feature Card Grid (GitHub-Safe HTML)

Pair a clean HTML `<table>` with `28–32px` theme-neutral SVG icons (crisp
full-chroma stroke on a translucent rounded badge, `fill-opacity="0.16"`,
`stroke-opacity="0.45"`, which reads cleanly on both dark and light GitHub
backgrounds without needing separate dark/light icon files):

```html
<table>
<tr>
<td width="50%" valign="top">
<img src="assets/icon-one.svg" width="28" height="28" align="left" alt="" />

**&nbsp; Capability One**

<br/>

One crisp sentence explaining the concrete win.

</td>
<td width="50%" valign="top">
<img src="assets/icon-two.svg" width="28" height="28" align="left" alt="" />

**&nbsp; Capability Two**

<br/>

One crisp sentence explaining the concrete win.

</td>
</tr>
</table>
```

### Video & Terminal Demos

- **Native GitHub HTML5 video:** drag-drop an `.mp4`/`.mov` into a GitHub
  issue/PR comment to get a `github.com/user-attachments/assets/...` URL and
  paste it on its own line in `README.md` for a crisp 60fps native player.
- **Reproducible CLI recordings:** write a short Charmbracelet `vhs`
  (`docs/demo.tape`) script so terminal GIF/MP4 demos regenerate cleanly when
  the CLI evolves.
- **Missing UI screenshots:** never invent broken image links; note in the final
  summary which 1–2 screenshots (ideally light + dark pair) would have the
  highest impact for the user to capture.
