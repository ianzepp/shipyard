"""Six-theme visual styling and safe inline/code formatting for Shipyard carousels.

Shares the exact six visual worlds of Shipyard `reporting` (`studio-dark`,
`audit-broadsheet`, `lab-notebook`, `field-notebook`, `whiteboard-marker`,
`blueprint`) adapted for large-type, mobile-legible multi-slide decks and
swipeable LinkedIn/social carousels.
"""

from __future__ import annotations

import html
import re
from typing import Any

DEFAULT_THEME = "studio-dark"

ASPECT_PRESETS: dict[str, tuple[int, int, str]] = {
    "portrait": (1080, 1350, "4:5 LinkedIn / mobile feed carousel"),
    "square": (1080, 1080, "1:1 cross-platform social carousel"),
    "landscape": (1600, 900, "16:9 widescreen briefing / X image deck"),
}

THEMES: dict[str, dict[str, Any]] = {
    "studio-dark": {
        "id": "studio-dark",
        "name": "Studio Dark",
        "summary": "Carbon-obsidian developer canvas with coral-vermilion accents, emerald wins, and luminous IDE syntax.",
        "vars": {
            "--bg": "#0a0d12",
            "--surface": "#121824",
            "--surface-alt": "#172030",
            "--border": "#253044",
            "--border-strong": "#354560",
            "--ink": "#f1f5f9",
            "--ink-soft": "#cbd5e1",
            "--muted": "#8b9bb4",
            "--accent": "#ff6b4a",
            "--accent-tint": "rgba(255, 107, 74, 0.13)",
            "--positive": "#34d399",
            "--positive-tint": "rgba(52, 211, 153, 0.13)",
            "--amber": "#f59e0b",
            "--amber-tint": "rgba(245, 158, 11, 0.13)",
            "--code-bg": "#070a0f",
            "--code-head": "#0d131d",
            "--code-fg": "#e6edf3",
            "--code-out": "#34d399",
            "--tok-kw": "#ff7b72",
            "--tok-type": "#79c0ff",
            "--tok-fn": "#d2a8ff",
            "--tok-str": "#a5d6ff",
            "--tok-num": "#ffa657",
            "--tok-attr": "#f2cc60",
            "--tok-cmt": "#6e7f99",
            "--radius": "10px",
            "--top-bar": "4px solid #ff6b4a",
        },
        "bg_css": (
            "background-color: var(--bg);"
            "background-image: radial-gradient(circle at 86% 12%, rgba(255, 107, 74, 0.13), transparent 42%),"
            "radial-gradient(circle at 14% 88%, rgba(56, 189, 248, 0.08), transparent 45%),"
            "radial-gradient(circle, rgba(148, 163, 184, 0.11) 1px, transparent 1px);"
            "background-size: 100% 100%, 100% 100%, 26px 26px;"
        ),
    },
    "audit-broadsheet": {
        "id": "audit-broadsheet",
        "name": "Audit Broadsheet",
        "summary": "Archival graph-paper stock with sharp obsidian framing, vermilion rules, and deep teal wins.",
        "vars": {
            "--bg": "#f4f2ec",
            "--surface": "#ffffff",
            "--surface-alt": "#ece9e0",
            "--border": "#141414",
            "--border-strong": "#141414",
            "--ink": "#141414",
            "--ink-soft": "#2c2b28",
            "--muted": "#66635c",
            "--accent": "#d9381e",
            "--accent-tint": "#fdf1ee",
            "--positive": "#0e7a6d",
            "--positive-tint": "#edf7f5",
            "--amber": "#b86e00",
            "--amber-tint": "#fdf7eb",
            "--code-bg": "#161616",
            "--code-head": "#222220",
            "--code-fg": "#f2f0ea",
            "--code-out": "#5eead4",
            "--tok-kw": "#ff7a5c",
            "--tok-type": "#67d4c4",
            "--tok-fn": "#f3c979",
            "--tok-str": "#b9e4c9",
            "--tok-num": "#fca572",
            "--tok-attr": "#e5b869",
            "--tok-cmt": "#8e8a80",
            "--radius": "0px",
            "--top-bar": "6px solid #d9381e",
        },
        "bg_css": (
            "background-color: var(--bg);"
            "background-image: linear-gradient(to right, rgba(20,20,20,0.05) 1px, transparent 1px),"
            "linear-gradient(to bottom, rgba(20,20,20,0.05) 1px, transparent 1px);"
            "background-size: 28px 28px;"
        ),
    },
    "lab-notebook": {
        "id": "lab-notebook",
        "name": "Lab Notebook",
        "summary": "Monochromatic dark sepia ink and graphite on aged ruled parchment with zero bright color.",
        "vars": {
            "--bg": "#f1e9d7",
            "--surface": "#f8f2e4",
            "--surface-alt": "#e7dbc3",
            "--border": "#382b1f",
            "--border-strong": "#2a2017",
            "--ink": "#2a2017",
            "--ink-soft": "#3d3024",
            "--muted": "#685948",
            "--accent": "#2a2017",
            "--accent-tint": "rgba(42, 32, 23, 0.08)",
            "--positive": "#2a2017",
            "--positive-tint": "rgba(42, 32, 23, 0.06)",
            "--amber": "#4b3d2f",
            "--amber-tint": "rgba(75, 61, 47, 0.08)",
            "--code-bg": "#ebe1cc",
            "--code-head": "#dfd2b7",
            "--code-fg": "#2a2017",
            "--code-out": "#2a2017",
            "--tok-kw": "#1a120b",
            "--tok-type": "#3d3024",
            "--tok-fn": "#2a2017",
            "--tok-str": "#534435",
            "--tok-num": "#2a2017",
            "--tok-attr": "#4a3b2c",
            "--tok-cmt": "#766756",
            "--radius": "0px",
            "--top-bar": "4px double #2a2017",
        },
        "bg_css": (
            "background-color: var(--bg);"
            "background-image: repeating-linear-gradient(to bottom, transparent 0px, transparent 31px, rgba(98,79,55,0.14) 32px);"
        ),
    },
    "field-notebook": {
        "id": "field-notebook",
        "name": "Field Notebook",
        "summary": "Dot-grid survey linen with espresso ink, terracotta highlights, and sage wins.",
        "vars": {
            "--bg": "#f5efe1",
            "--surface": "#fcf9f1",
            "--surface-alt": "#ebe0c8",
            "--border": "#cfc2a9",
            "--border-strong": "#4a392c",
            "--ink": "#2b2119",
            "--ink-soft": "#413327",
            "--muted": "#6f5f4e",
            "--accent": "#b84722",
            "--accent-tint": "#faece5",
            "--positive": "#2e6b4f",
            "--positive-tint": "#eaf4ee",
            "--amber": "#b07314",
            "--amber-tint": "#fbf3e2",
            "--code-bg": "#261d16",
            "--code-head": "#33271e",
            "--code-fg": "#f5efe1",
            "--code-out": "#95d5b2",
            "--tok-kw": "#f28b66",
            "--tok-type": "#8ecae6",
            "--tok-fn": "#f3c06b",
            "--tok-str": "#b7e4c7",
            "--tok-num": "#f4a261",
            "--tok-attr": "#e9c46a",
            "--tok-cmt": "#9b8e7e",
            "--radius": "4px",
            "--top-bar": "5px solid #b84722",
        },
        "bg_css": (
            "background-color: var(--bg);"
            "background-image: radial-gradient(circle, rgba(74,54,36,0.17) 1.2px, transparent 1.2px);"
            "background-size: 22px 22px;"
        ),
    },
    "whiteboard-marker": {
        "id": "whiteboard-marker",
        "name": "Whiteboard Marker",
        "summary": "Porcelain dry-erase board with functional cobalt, crimson, and emerald marker strokes.",
        "vars": {
            "--bg": "#fbfcfd",
            "--surface": "#ffffff",
            "--surface-alt": "#eef4ff",
            "--border": "#cbd4e1",
            "--border-strong": "#1d5fd1",
            "--ink": "#1a2333",
            "--ink-soft": "#2e3a4e",
            "--muted": "#606d80",
            "--accent": "#1d5fd1",
            "--accent-tint": "#eef4ff",
            "--positive": "#157f3d",
            "--positive-tint": "#edf9f1",
            "--amber": "#d97706",
            "--amber-tint": "#fff9d2",
            "--code-bg": "#f4f7fb",
            "--code-head": "#e7eef8",
            "--code-fg": "#1a2333",
            "--code-out": "#157f3d",
            "--tok-kw": "#d12b2b",
            "--tok-type": "#1d5fd1",
            "--tok-fn": "#6d28d9",
            "--tok-str": "#157f3d",
            "--tok-num": "#b45309",
            "--tok-attr": "#0369a1",
            "--tok-cmt": "#64748b",
            "--radius": "12px",
            "--top-bar": "5px solid #1d5fd1",
        },
        "bg_css": (
            "background-color: var(--bg);"
            "background-image: radial-gradient(ellipse 480px 260px at 18% 12%, rgba(29,95,209,0.05) 0%, transparent 70%),"
            "radial-gradient(ellipse 420px 240px at 86% 84%, rgba(21,127,61,0.045) 0%, transparent 70%);"
        ),
    },
    "blueprint": {
        "id": "blueprint",
        "name": "Blueprint",
        "summary": "Prussian indigo cyanotype CAD drawing with crisp white/cyan geometry and amber callouts.",
        "vars": {
            "--bg": "#0e2240",
            "--surface": "rgba(10, 25, 49, 0.86)",
            "--surface-alt": "rgba(14, 36, 68, 0.92)",
            "--border": "rgba(102, 212, 255, 0.38)",
            "--border-strong": "#66d4ff",
            "--ink": "#eef7ff",
            "--ink-soft": "#bce3f7",
            "--muted": "#8abede",
            "--accent": "#f5a623",
            "--accent-tint": "rgba(245, 166, 35, 0.13)",
            "--positive": "#66d4ff",
            "--positive-tint": "rgba(102, 212, 255, 0.13)",
            "--amber": "#f5a623",
            "--amber-tint": "rgba(245, 166, 35, 0.13)",
            "--code-bg": "rgba(6, 16, 34, 0.94)",
            "--code-head": "rgba(102, 212, 255, 0.12)",
            "--code-fg": "#eef7ff",
            "--code-out": "#5ce6c8",
            "--tok-kw": "#f5a623",
            "--tok-type": "#66d4ff",
            "--tok-fn": "#eef7ff",
            "--tok-str": "#5ce6c8",
            "--tok-num": "#ffd166",
            "--tok-attr": "#9fd8f2",
            "--tok-cmt": "rgba(159, 216, 242, 0.6)",
            "--radius": "0px",
            "--top-bar": "4px solid #f5a623",
        },
        "bg_css": (
            "background-color: var(--bg);"
            "background-image: linear-gradient(to right, rgba(102,212,255,0.16) 1px, transparent 1px),"
            "linear-gradient(to bottom, rgba(102,212,255,0.16) 1px, transparent 1px),"
            "linear-gradient(to right, rgba(102,212,255,0.07) 1px, transparent 1px),"
            "linear-gradient(to bottom, rgba(102,212,255,0.07) 1px, transparent 1px);"
            "background-size: 120px 120px, 120px 120px, 24px 24px, 24px 24px;"
        ),
    },
}

CODE_SPAN_RE = re.compile(r"`([^`]+)`")
BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
ITALIC_RE = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)")

_KEYWORDS = frozenset(
    {
        "fn", "func", "def", "class", "struct", "enum", "trait", "impl",
        "interface", "type", "let", "mut", "const", "var", "static", "pub",
        "export", "import", "from", "as", "use", "mod", "package", "return",
        "yield", "async", "await", "if", "else", "elif", "match", "switch",
        "case", "for", "in", "while", "loop", "break", "continue", "where",
        "true", "false", "null", "None", "True", "False", "self", "Self",
        "functio", "structura", "ordo", "pactum", "fixum", "varia", "generis",
        "publica", "importa", "ex", "redde", "si", "aliter", "elige", "casus",
        "pro", "dum", "verum", "falsum", "nihil", "via", "kernel", "main",
        "require", "throw", "exclusive", "inclusive", "pass", "sit", "requirit",
        "iace", "itera", "ante", "usque", "incipit", "nota",
    }
)

_BUILTIN_TYPES = frozenset(
    {
        "i8", "i16", "i32", "i64", "i128", "isize", "u8", "u16", "u32", "u64",
        "u128", "usize", "f16", "bf16", "f32", "f64", "bool", "str", "string",
        "String", "int", "float", "void", "any", "Vec", "Option", "Result",
        "Tensor", "list", "map", "set", "tf16", "tf32", "tf64", "textus",
        "numerus", "fractus", "bivalens", "octetus", "vacuum", "lista",
    }
)

_TOKEN_RE = re.compile(
    r"(?P<comment>//[^\n]*|#[^\n]*)"
    r"|(?P<string>\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')"
    r"|(?P<attr>@\s*[A-Za-z_][A-Za-z0-9_]*)"
    r"|(?P<number>\b(?:0x[0-9a-fA-F_]+|\d+(?:_\d+)*(?:\.\d+(?:_\d+)*)?(?:[eE][+-]?\d+)?[a-zA-Z0-9_]*)\b)"
    r"|(?P<ident>\b[A-Za-z_][A-Za-z0-9_]*\b)"
)


def escape_html(value: Any) -> str:
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def _format_emphasis(escaped_text: str) -> str:
    formatted = BOLD_RE.sub(r"<strong>\1</strong>", escaped_text)
    formatted = ITALIC_RE.sub(r"<em>\1</em>", formatted)
    return formatted


def format_inline(text: Any) -> str:
    if text is None:
        return ""
    raw = str(text)
    parts: list[str] = []
    cursor = 0
    for match in CODE_SPAN_RE.finditer(raw):
        parts.append(_format_emphasis(escape_html(raw[cursor : match.start()])))
        parts.append(f'<code class="inline-code">{escape_html(match.group(1))}</code>')
        cursor = match.end()
    if cursor < len(raw):
        parts.append(_format_emphasis(escape_html(raw[cursor:])))
    return "".join(parts)


def highlight_code(
    code: str,
    *,
    lang: str = "",
    line_numbers: bool = False,
    highlight_lines: list[int] | None = None,
) -> str:
    raw_lines = str(code or "").rstrip("\n").split("\n")
    hl_set = {int(x) for x in (highlight_lines or []) if isinstance(x, int)}
    lang_norm = (lang or "").strip().lower()
    is_plain = lang_norm in {"text", "plain", "plaintext", "output"}
    is_diff = lang_norm in {"diff", "patch"}

    out: list[str] = []
    for idx, line in enumerate(raw_lines, start=1):
        cls = ["c-line"]
        if idx in hl_set:
            cls.append("is-hl")
        if is_diff:
            if line.startswith("+") and not line.startswith("+++"):
                cls.append("is-add")
            elif line.startswith("-") and not line.startswith("---"):
                cls.append("is-del")

        ln_html = f'<span class="c-ln">{idx:>2}</span>' if line_numbers else ""
        if not line:
            rendered = " "
        elif is_plain:
            rendered = escape_html(line)
        elif line.strip() == "---":
            rendered = f'<span class="tok-cmt">{escape_html(line)}</span>'
        else:
            segs: list[str] = []
            cur = 0
            for m in _TOKEN_RE.finditer(line):
                s, e = m.span()
                if s > cur:
                    segs.append(escape_html(line[cur:s]))
                tok = m.group(0)
                esc = escape_html(tok)
                if m.group("comment") is not None:
                    segs.append(f'<span class="tok-cmt">{esc}</span>')
                elif m.group("string") is not None:
                    segs.append(f'<span class="tok-str">{esc}</span>')
                elif m.group("attr") is not None:
                    segs.append(f'<span class="tok-attr">{esc}</span>')
                elif m.group("number") is not None:
                    segs.append(f'<span class="tok-num">{esc}</span>')
                else:
                    after = line[e:].lstrip()
                    if tok in _KEYWORDS:
                        segs.append(f'<span class="tok-kw">{esc}</span>')
                    elif tok in _BUILTIN_TYPES or (tok[0].isupper() and not tok.isupper()):
                        segs.append(f'<span class="tok-type">{esc}</span>')
                    elif after.startswith("(") or after.startswith("!("):
                        segs.append(f'<span class="tok-fn">{esc}</span>')
                    else:
                        segs.append(esc)
                cur = e
            if cur < len(line):
                segs.append(escape_html(line[cur:]))
            rendered = "".join(segs)

        out.append(f'<span class="{" ".join(cls)}">{ln_html}<span class="c-lc">{rendered}</span></span>')
    return "".join(out)


def build_carousel_css(theme_id: str, width: int, height: int) -> str:
    theme = THEMES[theme_id]
    vars_block = "\n".join(f"  {k}: {v};" for k, v in theme["vars"].items())
    is_landscape = width > height
    pad = "44px 56px 38px" if is_landscape else "54px 56px 46px"
    h1_size = "56px" if is_landscape else "62px"
    h2_size = "40px" if is_landscape else "44px"
    code_size = "18px" if is_landscape else "19px"

    return f"""
:root {{
{vars_block}
  --slide-w: {width}px;
  --slide-h: {height}px;
  --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', 'Segoe UI', sans-serif;
  --font-mono: 'JetBrains Mono', 'SF Mono', 'IBM Plex Mono', ui-monospace, Menlo, Consolas, monospace;
}}

*, *::before, *::after {{ box-sizing: border-box; }}

@page {{
  size: {width}px {height}px;
  margin: 0;
}}

html, body {{
  margin: 0;
  padding: 0;
  background: #05070a;
  color: var(--ink);
  font-family: var(--font-sans);
  -webkit-font-smoothing: antialiased;
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}}

.deck {{
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 28px;
  padding: 28px 0;
}}

body.single-slide-mode .deck {{
  padding: 0;
  gap: 0;
}}

.slide {{
  position: relative;
  width: var(--slide-w);
  height: var(--slide-h);
  padding: {pad};
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  overflow: hidden;
  border-top: var(--top-bar);
  {theme['bg_css']}
  break-after: page;
  page-break-after: always;
}}

.slide:last-child {{
  break-after: auto;
  page-break-after: auto;
}}

/* ── Top & Bottom Chrome ─────────────────────────────────────────── */
.slide-top {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  padding-bottom: 18px;
  border-bottom: 1px solid var(--border);
  font-family: var(--font-mono);
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  color: var(--muted);
  flex-shrink: 0;
}}

.slide-series {{
  color: var(--ink-soft);
  display: inline-flex;
  align-items: center;
  gap: 10px;
}}

.slide-series-dot {{
  width: 9px;
  height: 9px;
  border-radius: 99px;
  background: var(--accent);
  display: inline-block;
}}

.slide-counter {{
  padding: 4px 12px;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}}

.slide-main {{
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 24px;
  padding: 24px 0;
}}

.slide-main.is-hero {{
  justify-content: center;
  gap: 28px;
}}

.slide-kicker {{
  display: inline-flex;
  align-self: flex-start;
  padding: 6px 14px;
  font-family: var(--font-mono);
  font-size: 15px;
  font-weight: 800;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  color: var(--accent);
  background: var(--accent-tint);
  border: 1.5px solid var(--accent);
  border-radius: var(--radius);
}}

.slide-kicker.tone-positive {{
  color: var(--positive);
  background: var(--positive-tint);
  border-color: var(--positive);
}}

.slide-headline {{
  margin: 0;
  font-size: {h2_size};
  font-weight: 850;
  line-height: 1.11;
  letter-spacing: -0.025em;
  color: var(--ink);
}}

.slide-main.is-hero .slide-headline {{
  font-size: {h1_size};
  line-height: 1.06;
  letter-spacing: -0.03em;
}}

.slide-subhead {{
  margin: 0;
  font-size: 24px;
  line-height: 1.44;
  font-weight: 450;
  color: var(--ink-soft);
  max-width: 94%;
}}

.inline-code {{
  font-family: var(--font-mono);
  font-size: 0.88em;
  padding: 2px 7px;
  background: var(--code-bg);
  color: var(--tok-type);
  border: 1px solid var(--border);
  border-radius: 4px;
}}

/* ── Slide Widgets ───────────────────────────────────────────────── */
.slide-blocks {{
  display: flex;
  flex-direction: column;
  gap: 20px;
  min-height: 0;
}}

.hero-pills {{
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 4px;
}}

.hero-pill {{
  padding: 10px 18px;
  background: var(--surface);
  border: 1.5px solid var(--border-strong);
  border-radius: var(--radius);
  font-family: var(--font-mono);
  font-size: 16px;
  font-weight: 700;
  color: var(--ink);
}}

.hero-pill.tone-positive {{
  border-color: var(--positive);
  color: var(--positive);
  background: var(--positive-tint);
}}

.hero-pill.tone-accent {{
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-tint);
}}

/* Code Card & Compare */
.c-compare {{
  display: grid;
  grid-template-columns: 1fr;
  gap: 16px;
}}

.c-compare.is-side {{
  grid-template-columns: repeat(2, minmax(0, 1fr));
}}

.c-card {{
  background: var(--code-bg);
  border: 1.5px solid var(--border-strong);
  border-radius: var(--radius);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.16);
}}

.c-card.tone-positive {{ border-color: var(--positive); }}
.c-card.tone-accent, .c-card.tone-alert {{ border-color: var(--accent); }}

.c-head {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 11px 18px;
  background: var(--code-head);
  border-bottom: 1px solid var(--border);
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--muted);
}}

.c-badge {{
  padding: 3px 10px;
  border: 1px solid currentColor;
  border-radius: 4px;
  font-size: 13px;
  font-weight: 800;
  color: var(--ink-soft);
}}
.c-badge.tone-positive {{ color: var(--positive); }}
.c-badge.tone-accent, .c-badge.tone-alert {{ color: var(--accent); }}

.c-pre {{
  margin: 0;
  padding: 18px 20px;
  font-family: var(--font-mono);
  font-size: {code_size};
  line-height: 1.52;
  color: var(--code-fg);
  overflow: hidden;
}}

.c-line {{
  display: flex;
  align-items: baseline;
  padding: 1px 6px;
  margin: 0 -6px;
}}
.c-line.is-hl {{
  background: rgba(56, 189, 248, 0.13);
  border-left: 3px solid var(--accent);
  padding-left: 9px;
}}
.c-line.is-add {{ background: rgba(52, 211, 153, 0.15); }}
.c-line.is-del {{ background: rgba(255, 107, 74, 0.15); }}

.c-ln {{
  width: 2.1em;
  padding-right: 0.8em;
  text-align: right;
  opacity: 0.42;
  user-select: none;
  flex-shrink: 0;
}}
.c-lc {{ white-space: pre-wrap; word-break: break-word; }}

.tok-kw {{ color: var(--tok-kw); font-weight: 700; }}
.tok-type {{ color: var(--tok-type); }}
.tok-fn {{ color: var(--tok-fn); }}
.tok-str {{ color: var(--tok-str); }}
.tok-num {{ color: var(--tok-num); }}
.tok-attr {{ color: var(--tok-attr); }}
.tok-cmt {{ color: var(--tok-cmt); font-style: italic; }}

.c-out {{
  padding: 12px 18px;
  border-top: 1px dashed var(--border-strong);
  background: rgba(0, 0, 0, 0.22);
  font-family: var(--font-mono);
  font-size: 16px;
  font-weight: 600;
  color: var(--code-out);
}}

/* KPI Grid */
.kpi-grid {{
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}}
.kpi-grid.cols-3 {{
  grid-template-columns: repeat(3, minmax(0, 1fr));
}}

.kpi-box {{
  background: var(--surface);
  border: 1.5px solid var(--border);
  border-radius: var(--radius);
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}}
.kpi-val {{
  font-family: var(--font-mono);
  font-size: 46px;
  font-weight: 850;
  line-height: 1.0;
  letter-spacing: -0.03em;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
}}
.kpi-val.tone-positive {{ color: var(--positive); }}
.kpi-val.tone-accent, .kpi-val.tone-alert {{ color: var(--accent); }}
.kpi-val.tone-amber {{ color: var(--amber); }}

.kpi-lbl {{
  font-size: 19px;
  font-weight: 650;
  line-height: 1.3;
  color: var(--ink);
}}
.kpi-det {{
  font-family: var(--font-mono);
  font-size: 14px;
  color: var(--muted);
}}

/* Bar Chart */
.bar-group {{
  background: var(--surface);
  border: 1.5px solid var(--border);
  border-radius: var(--radius);
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}}
.bar-group-title {{
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--muted);
}}
.bar-item {{ display: flex; flex-direction: column; gap: 7px; }}
.bar-item-top {{
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  font-size: 19px;
  font-weight: 600;
}}
.bar-item-val {{
  font-family: var(--font-mono);
  font-size: 18px;
  font-weight: 800;
  color: var(--ink);
}}
.bar-item-val.tone-positive {{ color: var(--positive); }}
.bar-item-val.tone-accent {{ color: var(--accent); }}
.bar-track {{
  width: 100%;
  height: 16px;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 4px;
  overflow: hidden;
}}
.bar-fill {{ height: 100%; background: var(--ink-soft); }}
.bar-fill.tone-positive {{ background: var(--positive); }}
.bar-fill.tone-accent, .bar-fill.tone-alert {{ background: var(--accent); }}
.bar-fill.tone-amber {{ background: var(--amber); }}

/* Flow / Architecture Steps */
.flow-list {{
  display: flex;
  flex-direction: column;
  gap: 14px;
}}
.flow-list.is-row {{
  flex-direction: row;
  align-items: stretch;
}}
.flow-step {{
  flex: 1;
  background: var(--surface);
  border: 1.5px solid var(--border);
  border-left: 5px solid var(--accent);
  border-radius: var(--radius);
  padding: 18px 22px;
  display: flex;
  align-items: flex-start;
  gap: 18px;
}}
.flow-step.tone-positive {{ border-left-color: var(--positive); }}
.flow-num {{
  font-family: var(--font-mono);
  font-size: 20px;
  font-weight: 850;
  color: var(--accent);
  flex-shrink: 0;
  padding-top: 2px;
}}
.flow-step.tone-positive .flow-num {{ color: var(--positive); }}
.flow-body {{ display: flex; flex-direction: column; gap: 4px; }}
.flow-title {{ font-size: 21px; font-weight: 750; color: var(--ink); }}
.flow-desc {{ font-size: 18px; line-height: 1.4; color: var(--ink-soft); }}

/* Bullets & Receipts */
.slide-bullets {{
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 14px;
}}
.slide-bullets li {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 16px 20px;
  font-size: 20px;
  line-height: 1.42;
  color: var(--ink-soft);
  display: flex;
  gap: 14px;
  align-items: baseline;
}}
.slide-bullets li::before {{
  content: "▸";
  color: var(--accent);
  font-family: var(--font-mono);
  font-weight: 800;
  flex-shrink: 0;
}}
.slide-bullets strong {{ color: var(--ink); }}

.slide-receipts {{
  display: flex;
  flex-direction: column;
  gap: 13px;
}}
.s-receipt {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 15px 18px;
  display: grid;
  grid-template-columns: 180px 1fr;
  gap: 16px;
  align-items: center;
}}
.s-chip {{
  font-family: var(--font-mono);
  font-size: 15px;
  font-weight: 800;
  padding: 6px 10px;
  text-align: center;
  border-radius: 4px;
  border: 1px solid var(--accent);
  color: var(--accent);
  background: var(--accent-tint);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}
.s-chip.tone-positive {{
  border-color: var(--positive);
  color: var(--positive);
  background: var(--positive-tint);
}}
.s-rtext {{
  font-size: 19px;
  line-height: 1.38;
  color: var(--ink-soft);
}}
.s-rtext strong {{ color: var(--ink); }}

.slide-callout {{
  padding: 18px 22px;
  border: 1.5px solid var(--accent);
  border-left-width: 6px;
  border-radius: var(--radius);
  background: var(--accent-tint);
  font-size: 20px;
  line-height: 1.45;
  color: var(--ink);
}}
.slide-callout.tone-positive {{
  border-color: var(--positive);
  background: var(--positive-tint);
}}
.slide-callout-lead {{
  font-family: var(--font-mono);
  font-size: 15px;
  font-weight: 800;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--accent);
  display: block;
  margin-bottom: 4px;
}}
.slide-callout.tone-positive .slide-callout-lead {{ color: var(--positive); }}

.cta-card {{
  background: var(--surface-alt);
  border: 2px solid var(--border-strong);
  border-radius: var(--radius);
  padding: 26px 28px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}}
.cta-links {{
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 4px;
}}
.cta-link {{
  font-family: var(--font-mono);
  font-size: 17px;
  font-weight: 750;
  padding: 10px 18px;
  border-radius: var(--radius);
  background: var(--surface);
  border: 1.5px solid var(--accent);
  color: var(--ink);
}}

/* ── Bottom Footer ───────────────────────────────────────────────── */
.slide-bottom {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  padding-top: 18px;
  border-top: 1px solid var(--border);
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--muted);
  flex-shrink: 0;
}}

.slide-cue {{
  color: var(--accent);
  font-weight: 800;
  letter-spacing: 0.09em;
}}

.slide-stamp {{
  padding: 5px 13px;
  border: 1.5px solid var(--positive);
  border-radius: var(--radius);
  color: var(--positive);
  background: var(--positive-tint);
  font-weight: 800;
}}

@media print {{
  html, body {{ background: transparent; }}
  .deck {{ padding: 0; gap: 0; display: block; }}
}}
"""
