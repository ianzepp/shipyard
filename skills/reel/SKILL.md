---
name: reel
description: Generate short-form animated technical videos (H.264 yuv420p MP4 + poster PNG + interactive HTML5) for X (Twitter), LinkedIn, GitHub Releases, and launch pages. Compiles a verified JSON storyboard into a deterministic frame-stepped HTML5/JS timeline (live code typing, side-by-side locale/version reveals, animated lowering pipelines, racing benchmark counters/bars) captured via headless Chrome CDP + ffmpeg across Shipyard's 6 visual themes.
---

# Reel

Turn programming-language launches, compiler/runtime milestones, CLI workflows,
and benchmark wins into **locked-frame-rate short-form animated `.mp4` videos**
ready to upload directly to X (Twitter), LinkedIn, GitHub Releases, and docs.

## Architecture

1. **Theme-agnostic JSON storyboard** ([references/data-contract.md](references/data-contract.md))
   holding verified snippets, exact compiler/CLI outputs, pipeline stages, and
   measured benchmark counters.
2. **Deterministic time-stepped scene engine** (`window.__setTime(t)`): every
   visual state is a pure mathematical function of timestamp `t` — zero wall-clock
   jitter, zero dropped frames under CPU load, and playable live in any browser.
3. **Zero-dependency Python CDP + `ffmpeg` encoder** (`scripts/render-reel.py`):
   steps headless Chrome frame-by-frame over local DevTools WebSocket and pipes
   frames into `ffmpeg` (`libx264`, `-pix_fmt yuv420p`, `-movflags +faststart`)
   for universal playback across X, iOS/macOS QuickTime, Discord, and LinkedIn.

## Aspect Presets

| Preset | Dimensions | Target Channel |
| --- | --- | --- |
| `landscape` *(default)* | `1600 × 900` (`16:9`) | **X (Twitter) timeline**, GitHub READMEs/PRs, release posts |
| `hd` | `1920 × 1080` (`16:9`) | Full-HD YouTube / keynote / launch hero |
| `square` | `1080 × 1080` (`1:1`) | High-height X + LinkedIn feed video |
| `portrait` | `1080 × 1350` (`4:5`) | Mobile-first social feeds |
| `vertical` | `1080 × 1920` (`9:16`) | Vertical X video, Shorts, Reels |

## Animated Scene Types

| Scene Type | Motion Choreography | Ideal Duration |
| --- | --- | --- |
| `title_slam` | Poster-ready frame 0 + expanding accent rule + staggered pill pop-ins | `3.0 – 4.5s` |
| `code_type` | Live syntax-highlighted typing + blinking cursor + line focus bar + sliding terminal output | `5.0 – 7.5s` |
| `dual_code` | Left pane settle → center transformation badge → right pane glow + bottom takeaway | `5.0 – 7.0s` |
| `pipeline_flow` | Sequential lighting of 2–4 lowering/architecture stage cards + summary bar | `4.5 – 6.5s` |
| `metric_surge` | Tabular KPI counters counting `0 → target` + racing horizontal benchmark bars | `4.5 – 6.0s` |
| `end_card` | Release headline + typed quickstart command + staggered repo/docs link chips | `3.5 – 5.0s` |

## Hard Constraints

- **Hook in frame 0:** X and GitHub display frame 0 (or `--poster`) before
  autoplay starts. Always open with `title_slam` or an immediately legible
  headline — never fade in from an empty screen.
- **Compiler-verified code & real benchmarks:** verify every `.fab` / `.rs` /
  `.py` / `.ts` snippet with the real toolchain before animating it, and drive
  `metric_surge` strictly from measured runs.
- **Keep total runtime tight (`15–35s`):** 4–6 punchy scenes hold attention on X
  far better than 90-second walls of code (`≤ 12` lines per `code_type` scene).
- **Inspect key frames visually:** export `--poster` (and/or sample frames via
  `ffmpeg`) to verify contrast, zero text overflow, and clean layout before
  handing off the `.mp4`.
- **Clean repo trees:** write `.mp4`, `.png`, and `.html` artifacts only to the
  requested output folder or scratch directory.

## Workflow

1. **Gather verified repo truth:** inspect tags/commits, run the language/CLI
   checker on candidate snippets, and pull exact benchmark figures.
2. **Pick theme & aspect:** default to `studio-dark` + `landscape` (`1600×900`,
   30fps or 60fps) for X developer announcements (`--list-themes` lists all 6
   Shipyard themes).
3. **Author `reel.json`:** map 4–6 scenes following
   [references/data-contract.md](references/data-contract.md) (`--starter-spec`
   prints a working example).
4. **Validate & render:**
   ```bash
   python3 <skill-dir>/scripts/render-reel.py \
     --input reel.json \
     --output reel.html \
     --mp4 release-reel.mp4 \
     --poster release-poster.png \
     --strict
   ```
5. **Verify visually & technically:** inspect `release-poster.png` (and
   mid-scene frames if dense) and confirm duration/codec (`H.264 yuv420p`).
6. **Deliver:** provide clickable paths to `.mp4`, `.poster.png`, and
   interactive `.html`, plus concise X post copy (`≤ 280` chars or short thread
   hook).

## References

- [references/data-contract.md](references/data-contract.md) — JSON storyboard
  schema, all 6 animated scene types, and validation rules
- [scripts/render-reel.py](scripts/render-reel.py) — validator, HTML5 timeline
  compiler, and headless Chrome CDP + `ffmpeg` video encoder
