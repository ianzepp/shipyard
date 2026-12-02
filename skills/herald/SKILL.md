---
name: herald
description: Orchestrate and regenerate complete software/language release & launch media kits from live repository ground truth. Runs deterministic git/tag/manifest intake across single or multi-repo workspaces and drives Shipyard's reporting, carousel, and reel renderers to produce a synchronized Release Broadsheet (PNG/PDF), LinkedIn Carousel (multi-page PDF + slide PNGs), X Announcement Video (H.264 MP4 + poster PNG), and social post copy on every release.
---

# Herald

Turn any software milestone, programming-language release, or flagship project
launch into a **synchronized, ground-truth media kit** that can be deterministically
regenerated whenever a new version ships:

1. **Release / Changelog Broadsheet** (`reporting` → `broadsheet.png`, `broadsheet.pdf`, `broadsheet.html`)
2. **LinkedIn Info Carousel** (`carousel` → `linkedin-carousel.pdf` + `slides/slide-01..NN.png`)
3. **X Short-Form Animated Video** (`reel` → `x-reel.mp4` + `x-reel-poster.png`)
4. **Channel-Ready Copy** (`announcement.md` → GitHub release summary, X post/thread, LinkedIn caption)

## Modes

| Mode | Use when | Deliverable |
| --- | --- | --- |
| **Release Kit** *(default)* | Cutting or announcing a tagged/upcoming version (`vX.Y.Z`) | Full 3-channel media kit + `announcement.md` anchored to `<prev-tag>..<new-tag>` |
| **Project Showcase** | First-time public introduction of an established repo/language that lacks presentable material | Foundational launch kit spotlighting core thesis, killer syntax/ergonomics, architecture, and verified benchmarks |
| **Rebuild / Re-theme** | Specs already exist and numbers, version refs, or visual themes changed | Re-validated & re-rendered `dist/` via `herald-pack.py build [--theme <id>]` |

## Hard Constraints

- **Single source of verified truth:** gather commit ranges, version manifests,
  runnable code snippets, and benchmark numbers *once* (`herald-pack.py intake`
  + live CLI/compiler checks) so the broadsheet, LinkedIn slides, X video, and
  social copy never contradict one another.
- **Respect public/private repo boundaries:** in open-core or multi-repo
  workspaces, inspect `AGENTS.md` / repo visibility first. Never leak private
  internal paths, runner hostnames, or unshipped internal details into public
  marketing artifacts.
- **Compiler-checked snippets everywhere:** every code sample in
  `broadsheet.json`, `carousel.json`, and `reel.json` must pass the live
  language/build checker before rendering.
- **Visually inspect every channel:** inspect `broadsheet.png`, key `slides/*.png`,
  and `x-reel-poster.png` (plus video stream metadata) before handing off.
- **Zero tracked repo clutter:** write the release pack to the user-specified
  output folder (or an untracked scratch/release path), never polluting tracked
  source trees.

## Workflow

1. **Run deterministic release intake:**
   ```bash
   python3 <skill-dir>/scripts/herald-pack.py intake \
     --repo <primary-repo> \
     [--extra-repo <companion-repo>] \
     [--from-ref <prev-tag>] [--to-ref <target-ref>] \
     --output <pack-dir>/specs/intake.json
   ```
2. **Verify domain highlights & runnable examples:** inspect the project's docs,
   benchmarks, and CLI/compiler (`--version`, `check`, benchmark receipts) to
   select the 3–5 highest-signal stories for human developers (not raw commit
   dumps).
3. **Author synchronized channel specs in `<pack-dir>/specs/`**
   ([references/pack-layout.md](references/pack-layout.md)):
   - `broadsheet.json` (following [`../reporting/references/data-contract.md`](../reporting/references/data-contract.md))
   - `carousel.json` (following [`../carousel/references/data-contract.md`](../carousel/references/data-contract.md))
   - `reel.json` (following [`../reel/references/data-contract.md`](../reel/references/data-contract.md))
   - `announcement.md` (concise X post, LinkedIn caption, and GitHub Release summary)
4. **Build & validate the entire media kit in one pass:**
   ```bash
   python3 <skill-dir>/scripts/herald-pack.py build \
     --pack <pack-dir> \
     [--theme studio-dark] \
     --strict
   ```
5. **Visually inspect & tighten:** review `dist/broadsheet.png`,
   `dist/slides/slide-01.png` .. `slide-NN.png`, and `dist/x-reel-poster.png`
   for visual balance, legibility, and zero clipping; re-run `build` if any card
   needs tightening.
6. **Deliver:** present clickable paths to `dist/x-reel.mp4`,
   `dist/linkedin-carousel.pdf`, `dist/broadsheet.png`, and `announcement.md`,
   plus the one-line command to regenerate the kit on the next release.

## References

- [references/pack-layout.md](references/pack-layout.md) — release pack directory
  convention, cross-channel narrative mapping, and regeneration recipes
- [scripts/herald-pack.py](scripts/herald-pack.py) — multi-repo git intake &
  one-command `reporting` + `carousel` + `reel` pack builder
