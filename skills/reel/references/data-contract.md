# Reel Storyboard Data Contract

Theme-agnostic JSON storyboard consumed by
[render-reel.py](../scripts/render-reel.py). Run
`python3 <skill-dir>/scripts/render-reel.py --starter-spec` for a starter JSON
storyboard.

## Top-Level Fields

| Field | Required | Type | Description |
| --- | --- | --- | --- |
| `brand` | Yes | `string` | Persistent top-left header label (e.g., `"FABERLANG // v1.28"`). |
| `theme` | No | `string` | `studio-dark` *(default)*, `audit-broadsheet`, `lab-notebook`, `field-notebook`, `whiteboard-marker`, `blueprint`. |
| `aspect` | No | `string` | `landscape` (`1600×900`, default), `hd` (`1920×1080`), `square` (`1080×1080`), `portrait` (`1080×1350`), `vertical` (`1080×1920`). |
| `fps` | No | `integer` | Frame rate (`12–120`, default `30`; pass `60` for ultra-smooth motion). |
| `provenance` | Recommended | `string` | Persistent bottom-left attribution strip. |
| `stamp` | No | `string` | Persistent bottom-right badge. |
| `scenes` | Yes | `array` | Ordered list of animated scene objects (`15–35s` total recommended). |

## Scene Types

### 1. `title_slam`
```json
{
  "type": "title_slam",
  "duration": 3.8,
  "kicker": "RELEASE 1.28",
  "headline": "One Grammar. Native Metal.",
  "subhead": "Systems control and ML autograd in a single compiled language.",
  "pills": [
    { "text": "37 Quant Formats", "tone": "positive" },
    { "text": "Sealed Reader Locales", "tone": "accent" }
  ]
}
```

### 2. `code_type`
```json
{
  "type": "code_type",
  "duration": 6.0,
  "kicker": "LIVE SYNTAX",
  "headline": "Postfix callable discipline & native execution",
  "window_title": "norm.fab",
  "lang": "faber",
  "badge": "faber check ✓",
  "highlight_lines": [1],
  "code": "fn norm2(x: f64, y: f64) static -> f64 {\n    return (x * x + y * y).sqrt()\n}",
  "output": "$ faber run norm.fab  =>  5.0 (clif-jit · 0 allocs)"
}
```

### 3. `dual_code`
```json
{
  "type": "dual_code",
  "duration": 6.0,
  "kicker": "SEALED LOCALES",
  "headline": "English and Latin compile to the identical AST",
  "bridge": "SAME AST ▸",
  "left": { "label": "locale = \"en\"", "tag": "EN", "lang": "faber", "code": "fn add(a: i64, b: i64) -> i64 {\n    return a + b\n}" },
  "right": { "label": "locale = \"la\"", "tag": "LA", "lang": "faber", "code": "functio add(a: numerus, b: numerus) -> numerus {\n    redde a + b\n}" },
  "takeaway": "Compiler-enforced locale sealing (`PARSE040`) prevents mixed-surface drift."
}
```

### 4. `pipeline_flow`
```json
{
  "type": "pipeline_flow",
  "duration": 5.2,
  "kicker": "ARCHITECTURE",
  "headline": "Zero silent CPU fallbacks from source to silicon",
  "steps": [
    { "step": "01", "title": "Gradus (.fab)", "detail": "Device-neutral autograd & quant kernels" },
    { "step": "02", "title": "Radix MIR", "detail": "Static validation & policy dispatch" },
    { "step": "03", "title": "Cranelift JIT", "detail": "Fast native host execution" },
    { "step": "04", "title": "Metal & CUDA", "detail": "Verified GPU kernel execution" }
  ],
  "takeaway": "Strict separation between ML kernel source, compiler lowering, and device runtimes."
}
```

### 5. `metric_surge`
```json
{
  "type": "metric_surge",
  "duration": 5.2,
  "kicker": "VERIFIED BENCHMARKS",
  "headline": "Measured on Apple Silicon Metal & corpus suites",
  "kpis": [
    { "target": 37, "decimals": 0, "suffix": "", "label": "Quantized formats", "detail": "GGUF + MLX/Safetensors", "tone": "positive" },
    { "target": 10, "decimals": 0, "suffix": "", "label": "Physics simulations", "detail": "Oracle-verified", "tone": "accent" },
    { "target": 0, "decimals": 0, "suffix": "", "label": "Silent CPU fallbacks", "detail": "Hard runtime boundary", "tone": "positive" }
  ],
  "max_bar": 100,
  "bars": [
    { "label": "GGUF + MLX Quant Coverage", "value": 100, "display": "Waves A–F Complete", "tone": "positive" }
  ]
}
```

### 6. `end_card`
```json
{
  "type": "end_card",
  "duration": 4.0,
  "kicker": "GET STARTED",
  "headline": "Explore Faber 1.28 Today.",
  "command_label": "TERMINAL",
  "command": "faber --version && faber perf bench",
  "links": ["faberlang.dev", "github.com/faberlang/proof", "github.com/faberlang/gradus"]
}
```
