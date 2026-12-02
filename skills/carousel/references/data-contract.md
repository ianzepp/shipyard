# Carousel Data Contract

Theme-agnostic JSON specification consumed by
[render-carousel.py](../scripts/render-carousel.py). Run
`python3 <skill-dir>/scripts/render-carousel.py --starter-spec` for a copy-ready
skeleton.

## Top-Level Fields

| Field | Required | Type | Description |
| --- | --- | --- | --- |
| `series` | Yes | `string` | Running top-left header label across all slides (e.g., `"FABERLANG // v1.28 RELEASE"`). |
| `theme` | No | `string` | Theme ID (`studio-dark` default, `audit-broadsheet`, `lab-notebook`, `field-notebook`, `whiteboard-marker`, `blueprint`). |
| `aspect` | No | `string` | `portrait` (`1080×1350`, default), `square` (`1080×1080`), or `landscape` (`1600×900`). |
| `provenance` | Recommended | `string` | Default bottom-left source attribution (individual slides can override via `footnote`). |
| `stamp` | No | `string` | Closing badge rendered on the final slide's bottom-right corner. |
| `slides` | Yes | `array` | Ordered list of slide objects (`4–9` slides recommended). |

## Slide Object

```json
{
  "hero": false,
  "kicker": "SEALED LOCALES",
  "kicker_tone": "accent",
  "headline": "One grammar, localized reader surfaces",
  "subhead": "Optional 1-2 line framing sentence.",
  "footnote": "Optional per-slide footer override",
  "cue": "SWIPE ▸",
  "blocks": [ ... ]
}
```

## Slide Block Primitives

- **`hero_pills`**: `{ "type": "hero_pills", "items": [{ "text": "Zero Allocs", "tone": "positive" }] }`
- **`code_block`**: `{ "type": "code_block", "label": "main.fab", "lang": "faber", "badge": "faber check ✓", "tone": "positive", "line_numbers": true, "highlight_lines": [1], "code": "...", "output": "=> 42" }`
- **`code_compare`**: `{ "type": "code_compare", "layout": "stack", "left": { "label": "...", "code": "..." }, "right": { "label": "...", "tone": "positive", "code": "..." } }` (`layout`: `"stack"` default for portrait/square, `"split"` for side-by-side)
- **`kpi_grid`**: `{ "type": "kpi_grid", "items": [{ "value": "37", "label": "Quant formats", "detail": "GGUF + MLX", "tone": "positive" }] }`
- **`bar_chart`**: `{ "type": "bar_chart", "title": "THROUGHPUT", "max": 100, "items": [{ "label": "...", "value": 88, "display": "88 GB/s", "tone": "positive" }] }`
- **`flow_steps`**: `{ "type": "flow_steps", "direction": "column", "items": [{ "step": "01", "title": "Gradus (.fab)", "detail": "Device-neutral kernels", "tone": "positive" }] }`
- **`bullets`**: `{ "type": "bullets", "items": ["**Point:** concise factual detail."] }`
- **`receipts`**: `{ "type": "receipts", "items": [{ "ref": "v1.28", "tone": "positive", "text": "Postfix `static` (`generis`) callable modifier." }] }`
- **`callout`**: `{ "type": "callout", "tone": "positive", "lead": "WHY IT MATTERS", "body": "..." }`
- **`cta`**: `{ "type": "cta", "body": "Install & verify:", "command": "faber --version", "links": ["faberlang.dev"] }`
