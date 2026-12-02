# Report Data Contract

Theme-agnostic JSON specification consumed by
[render-report.py](../scripts/render-report.py). Keep all computed numbers,
denominators, and receipts in this JSON document so any registered visual theme
can render the same report without rewriting content.

Run `python3 <skill-dir>/scripts/render-report.py --starter-spec` for a
copy-ready starter skeleton.

## Top-Level Fields

| Field | Required | Type | Description |
| --- | --- | --- | --- |
| `title` | Yes | `string` | Primary masthead title. Use `//` to separate report scope and comparison subject (e.g., `"40-DAY AGENT AUDIT // RUNTIME A VS RUNTIME B"`). |
| `theme` | No | `string` | Theme ID (defaults to `"audit-broadsheet"`). CLI `--theme` overrides this field. |
| `meta` | No | `array` | Header metadata strip items. Each element is either a plain string (`"2026-10-28 .. 2026-11-29"`) or `{ "value": "6.5 GB", "label": "LOGS" }` so numeric tokens stand out over muted labels. |
| `hero_kpi` | No | `object` | Right-aligned masthead callout: `{ "value": "$2,828", "label": "QUOTA BURNED POLLING", "tone": "alert" }`. |
| `sections` | Yes | `array` | Ordered list of 1+ panel objects. |
| `footer` | Recommended | `object` | `{ "provenance": "SOURCE // DEDUPE BASIS // SCOPE", "stamp": "ORG // TAG" }`. |

## Section Object

```json
{
  "number": "01",
  "title": "QUOTA BURN, POLLING & CODE HYGIENE",
  "tag": "SYNTHETIC TESTS EXCLUDED",
  "tag_tone": "alert",
  "column": "left",
  "blocks": [ ... ]
}
```

- `number` *(optional)*: defaults to zero-padded 1-based index (`"01"`, `"02"`, ...).
- `tag` *(optional)*: short right-aligned qualifier badge in the panel header.
- `tag_tone`: `"alert"` *(default)* | `"neutral"` | `"positive"`.
- `column`: `"left"` | `"right"` | `"full"` | `"auto"` *(default)*.
  - When omitted across all sections: 1 panel renders full-width; 3 panels render
    in the classic broadsheet layout (Panel 01 left, Panels 02 & 03 stacked
    right); 2 or 4+ panels distribute across a balanced 2-column grid.
  - Mix `"full"` with `"left"` / `"right"` to build multi-band long-form
    documents.

## Semantic Tones

Use tones consistently across blocks so color remains a high-signal channel:

| Tone | Meaning |
| --- | --- |
| `neutral` | Baseline counts, factual totals, neutral benchmarks |
| `bold` | Emphasized neutral primary total (table cells) |
| `alert` | Waste, regressions, caps, errors, adverse findings |
| `positive` | Verified improvements, winning comparative values |
| `amber` | Caution, partial coverage, soft warnings |
| `muted` | Secondary context or low-priority friction |

## Safe Inline Formatting

Text fields that support narrative copy (`kpi.label`, `kpi.detail`, table
labels/values, `callout.body`, `receipts[].text`, `bar_list[].label`, `notes[]`)
are HTML-escaped first and then support three lightweight inline markers:

- `**bold**` → strong emphasis (key numbers, caps, durations)
- `*italic*` → emphasized phrasing
- `` `code` `` → monospace symbol, flag, or identifier

Raw HTML tags are always escaped, never executed.

## Block Primitives

### `kpi_strip`

2–4 headline metrics in a single bordered strip.

```json
{
  "type": "kpi_strip",
  "items": [
    {
      "value": "3.7%",
      "label": "Turns editing code",
      "detail": "(1,577 / 42,625)",
      "tone": "alert"
    }
  ]
}
```

### `stacked_bar`

100% proportional horizontal composition bar with an inline legend.

```json
{
  "type": "stacked_bar",
  "title": "TURN BREAKDOWN (42,625 API TURNS)",
  "callout": "11.2% OF QUOTA = PURE POLLING",
  "segments": [
    { "label": "Edit/Write", "pct": 3.7, "tone": "ink" },
    { "label": "Pure Polling", "pct": 7.7, "tone": "alert" },
    { "label": "Tool Errors", "pct": 3.8, "tone": "muted" },
    { "label": "Read / Bash / Text", "pct": 84.8, "tone": "neutral" }
  ]
}
```

- Segment `tone`: `"ink"` | `"alert"` | `"muted"` | `"neutral"` | `"positive"` | `"amber"`.
- Optional `display` overrides the formatted percentage string in the legend.
- Validator warns if segment `pct` values deviate from `100%` by more than `±0.6`.

### `comparison_table`

Side-by-side metric table with right-aligned tabular monospace columns.

```json
{
  "type": "comparison_table",
  "columns": ["Metric (40d, deduped)", "Runtime A", "Runtime B"],
  "rows": [
    {
      "label": "Productive Bash share",
      "values": [
        { "text": "39.1%", "tone": "alert" },
        { "text": "58.3%", "tone": "positive" }
      ]
    }
  ]
}
```

- `values` length must equal `len(columns) - 1`.
- Each cell may be a plain string (defaults to `neutral`) or `{ "text": "...", "tone": "..." }`.

### `callout`

Left-ruled highlight box for worst-case incidents, anchor quotes, or executive verdicts.

```json
{
  "type": "callout",
  "tone": "alert",
  "lead": "WORST OVERNIGHT SESSION (NOV 1-9)",
  "body": "1,104 polling turns (22%), 6.5h pure sleep, 214.5M cache-read burned:",
  "quote": "we still haven't tested a single optimization."
}
```

### `range_shifts`

Horizontal dumbbell tracks showing Baseline (`□`) → Candidate (`■`) shifts,
supporting both higher-is-better (`from < to`) and lower-is-better (`from > to`).

```json
{
  "type": "range_shifts",
  "items": [
    {
      "label": "1-GPU Decode Step (lower = faster)",
      "from": 68,
      "to": 50,
      "min": 10,
      "max": 80,
      "from_label": "Baseline 68 ms",
      "to_label": "Candidate 50 ms",
      "delta": "-26%",
      "delta_tone": "ink",
      "span_tone": "accent"
    }
  ],
  "legend": {
    "from": "Baseline handoff (a40ddaa)",
    "to": "Candidate build (74 commits, 3h)",
    "verified": "Bench harness verified"
  }
}
```

- `min` and `max` are optional; if omitted, the renderer computes padded bounds
  automatically. Provide explicit bounds when aligning multiple rows to a common
  visual scale.
- `delta_tone`: `"ink"` *(default)* | `"alert"` | `"positive"`.
- `span_tone`: `"accent"` *(default)* | `"positive"` | `"ink"`.

### `receipts`

Verified evidence ledger pairing compact monospace reference chips (`commit`,
`sha1 → sha2`, `PR #42`, `file.rs:114`) with 1–2 line factual findings.

```json
{
  "type": "receipts",
  "items": [
    {
      "ref": "fcf34ed → 2365ee9",
      "tone": "alert",
      "text": "Hardcoded **16K output cap** broke local vLLM and truncated 64K streams."
    }
  ]
}
```

### `bar_list`

Ranked horizontal bars for top error classes, cost drivers, or churn hotspots.

```json
{
  "type": "bar_list",
  "max": 100,
  "items": [
    { "label": "SSH timeout retries", "value": 64, "display": "64%", "tone": "alert" },
    { "label": "Tool schema errors", "value": 24, "display": "24%", "tone": "ink" }
  ]
}
```

### `notes`

Compact bulleted list for methodology caveats, next actions, or concise takeaways.

```json
{
  "type": "notes",
  "items": [
    "**Scope:** synthetic health-check runs excluded via `env != canary`.",
    "**Next step:** lock `Cargo.lock` hash into runner cache key before v2.4."
  ]
}
```

### `code_block`

Verified source snippet, compiler diagnostic, or CLI invocation with optional
line numbers, highlighted line indices, and pinned output strip.

```json
{
  "type": "code_block",
  "title": "POSTFIX GENERIS CALLABLE DISCIPLINE",
  "lang": "faber",
  "badge": "faber check ✓",
  "badge_tone": "positive",
  "line_numbers": true,
  "highlight_lines": [1],
  "code": "fn norm2(x: f64, y: f64) static -> f64 {\n    return (x * x + y * y).sqrt()\n}",
  "output": "=> 5.0 (clif-jit · 0 heap allocs)",
  "caption": "Verified with `faber check` against v1.28."
}
```

### `code_compare`

Side-by-side (`"layout": "split"`, default) or stacked (`"layout": "stack"`)
before/after syntax, migration diff, or multi-locale surface comparison.

```json
{
  "type": "code_compare",
  "title": "CALLABLE MODIFIER SYNTAX // v1.27 VS v1.28",
  "layout": "split",
  "left": {
    "label": "v1.27 PREFIX FORM",
    "tag": "LEGACY",
    "tone": "muted",
    "lang": "faber",
    "code": "static fn zero() -> i64 {\n    return 0\n}"
  },
  "right": {
    "label": "v1.28 POSTFIX DISCIPLINE",
    "tag": "CANONICAL",
    "tone": "positive",
    "lang": "faber",
    "code": "fn zero() static -> i64 {\n    return 0\n}"
  }
}
```

## Validation Rules

`render-report.py` validates every spec before rendering:

- **Errors (exit 1):** missing `title` or `sections`, unknown theme or block
  type, column/value length mismatches in `comparison_table`, non-numeric
  coordinates or `max <= min` in `range_shifts`, empty required lists/fields.
- **Warnings (fail under `--strict`):** `stacked_bar` segments not summing to
  `100% ± 0.6%`, >4 items in a single `kpi_strip`, omitted `footer`, or leftover
  placeholder strings (`TODO`, `TBD`, `FIXME`, `XX%`, `Lorem ipsum`).
