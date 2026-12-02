# Herald Pack Layout & Cross-Channel Mapping

Standard directory layout for repeatable release & showcase media packs:

```text
<pack-dir>/
  announcement.md          # Ready-to-post X copy, LinkedIn post copy, GitHub release blurb
  specs/
    intake.json            # Output of `herald-pack.py intake` (tags, SHAs, commit counts)
    broadsheet.json        # Consumed by `reporting/scripts/render-report.py`
    carousel.json          # Consumed by `carousel/scripts/render-carousel.py`
    reel.json              # Consumed by `reel/scripts/render-reel.py`
  dist/                    # Output of `herald-pack.py build --pack <pack-dir>`
    manifest.json
    broadsheet.html
    broadsheet.png         # Attach to GitHub Release / blog / X image
    broadsheet.pdf
    linkedin-carousel.html
    linkedin-carousel.pdf  # Upload directly to LinkedIn ("Add a document")
    slides/
      slide-01.png .. slide-NN.png
    x-reel.html
    x-reel.mp4             # Upload directly to X / LinkedIn native video
    x-reel-poster.png      # Custom video thumbnail
```

## Mapping One Ground Truth Across Three Channels

Each channel plays a distinct role — never copy-paste dense broadsheet tables
onto a phone carousel or video frame:

| Narrative Beat | Broadsheet (`reporting`) | LinkedIn Deck (`carousel`) | X Video (`reel`) |
| --- | --- | --- | --- |
| **Headline Hook** | Masthead `TITLE // VERSION` + `hero_kpi` | Slide 01 `hero` + 3 `hero_pills` | Scene 01 `title_slam` (`3.5s`) |
| **Flagship Syntax / API** | Panel 01 `code_compare` + `code_block` | Slides 02–03 (`code_compare`, `code_block`) | Scene 02–03 `code_type` + `dual_code` |
| **Architecture / Mechanism** | `callout` + `stacked_bar` | Slide 04 `flow_steps` | Scene 04 `pipeline_flow` |
| **Benchmarks & Deltas** | Panel 02 `range_shifts` + `comparison_table` | Slide 05 `kpi_grid` + `bar_chart` | Scene 05 `metric_surge` |
| **Commit / PR Receipts** | Panel 03 `receipts` ledger | Slide 06 `receipts` | Bottom provenance + Scene badges |
| **Install / Upgrade CTA** | Footer `provenance` + `stamp` | Final Slide `cta` | Final Scene `end_card` |
