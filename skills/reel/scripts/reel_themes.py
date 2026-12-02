"""Six-theme visual styling and syntax highlighting for Shipyard animated reels.

Shares the exact six visual worlds of Shipyard `reporting` and `carousel`:
`studio-dark` (default), `audit-broadsheet`, `lab-notebook`, `field-notebook`,
`whiteboard-marker`, and `blueprint`.
"""

from __future__ import annotations

import html
import re
from typing import Any

DEFAULT_THEME = "studio-dark"

ASPECT_PRESETS: dict[str, tuple[int, int, str]] = {
    "landscape": (1600, 900, "16:9 X / Twitter, GitHub, YouTube widescreen"),
    "hd": (1920, 1080, "16:9 Full HD 1080p"),
    "square": (1080, 1080, "1:1 X / LinkedIn square feed"),
    "portrait": (1080, 1350, "4:5 mobile-first feed"),
    "vertical": (1080, 1920, "9:16 vertical video / Reels / Shorts"),
}

THEMES: dict[str, dict[str, Any]] = {
    "studio-dark": {
        "id": "studio-dark",
        "name": "Studio Dark",
        "summary": "Carbon-obsidian developer studio with coral-vermilion accents, emerald wins, and dark IDE syntax.",
        "vars": {
            "--bg": "#0a0d12",
            "--surface": "#121824",
            "--surface-alt": "#182132",
            "--border": "#263248",
            "--border-strong": "#3a4c6b",
            "--ink": "#f1f5f9",
            "--ink-soft": "#cbd5e1",
            "--muted": "#8b9bb4",
            "--accent": "#ff6b4a",
            "--accent-tint": "rgba(255, 107, 74, 0.14)",
            "--positive": "#34d399",
            "--positive-tint": "rgba(52, 211, 153, 0.14)",
            "--amber": "#f59e0b",
            "--code-bg": "#06090e",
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
        },
        "bg_css": (
            "background-color: var(--bg);"
            "background-image: radial-gradient(circle at 82% 16%, rgba(255, 107, 74, 0.15), transparent 42%),"
            "radial-gradient(circle at 15% 84%, rgba(56, 189, 248, 0.10), transparent 44%),"
            "radial-gradient(circle, rgba(148, 163, 184, 0.12) 1px, transparent 1px);"
            "background-size: 100% 100%, 100% 100%, 26px 26px;"
        ),
    },
    "audit-broadsheet": {
        "id": "audit-broadsheet",
        "name": "Audit Broadsheet",
        "summary": "Archival graph-paper canvas with sharp obsidian framing, vermilion rules, and deep teal wins.",
        "vars": {
            "--bg": "#f4f2ec",
            "--surface": "#ffffff",
            "--surface-alt": "#ebe8df",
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
        },
        "bg_css": (
            "background-color: var(--bg);"
            "background-image: linear-gradient(to right, rgba(20,20,20,0.055) 1px, transparent 1px),"
            "linear-gradient(to bottom, rgba(20,20,20,0.055) 1px, transparent 1px);"
            "background-size: 28px 28px;"
        ),
    },
    "lab-notebook": {
        "id": "lab-notebook",
        "name": "Lab Notebook",
        "summary": "Monochromatic dark sepia ink and graphite on warm aged ruled parchment.",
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
            "--accent-tint": "rgba(42, 32, 23, 0.09)",
            "--positive": "#2a2017",
            "--positive-tint": "rgba(42, 32, 23, 0.07)",
            "--amber": "#4b3d2f",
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
        },
        "bg_css": (
            "background-color: var(--bg);"
            "background-image: repeating-linear-gradient(to bottom, transparent 0px, transparent 31px, rgba(98,79,55,0.14) 32px);"
        ),
    },
    "field-notebook": {
        "id": "field-notebook",
        "name": "Field Notebook",
        "summary": "Dot-grid survey paper with espresso ink, terracotta highlights, and sage wins.",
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
            "--radius": "6px",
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
        "summary": "Porcelain dry-erase board with cobalt, crimson, and emerald marker accents.",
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
        },
        "bg_css": (
            "background-color: var(--bg);"
            "background-image: radial-gradient(ellipse 520px 280px at 18% 12%, rgba(29,95,209,0.06) 0%, transparent 70%),"
            "radial-gradient(ellipse 460px 260px at 86% 84%, rgba(21,127,61,0.05) 0%, transparent 70%);"
        ),
    },
    "blueprint": {
        "id": "blueprint",
        "name": "Blueprint",
        "summary": "Prussian indigo cyanotype CAD drawing with crisp white/cyan linework and amber callouts.",
        "vars": {
            "--bg": "#0e2240",
            "--surface": "rgba(10, 25, 49, 0.88)",
            "--surface-alt": "rgba(14, 36, 68, 0.94)",
            "--border": "rgba(102, 212, 255, 0.38)",
            "--border-strong": "#66d4ff",
            "--ink": "#eef7ff",
            "--ink-soft": "#bce3f7",
            "--muted": "#8abede",
            "--accent": "#f5a623",
            "--accent-tint": "rgba(245, 166, 35, 0.14)",
            "--positive": "#66d4ff",
            "--positive-tint": "rgba(102, 212, 255, 0.14)",
            "--amber": "#f5a623",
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


def format_inline(text: Any) -> str:
    if text is None:
        return ""
    raw = str(text)
    parts: list[str] = []
    cursor = 0
    for match in CODE_SPAN_RE.finditer(raw):
        before = escape_html(raw[cursor : match.start()])
        before = BOLD_RE.sub(r"<strong>\1</strong>", before)
        before = ITALIC_RE.sub(r"<em>\1</em>", before)
        parts.append(before)
        parts.append(f'<code class="inline-code">{escape_html(match.group(1))}</code>')
        cursor = match.end()
    if cursor < len(raw):
        tail = escape_html(raw[cursor:])
        tail = BOLD_RE.sub(r"<strong>\1</strong>", tail)
        tail = ITALIC_RE.sub(r"<em>\1</em>", tail)
        parts.append(tail)
    return "".join(parts)


def tokenize_code_lines(code: str, lang: str = "") -> list[list[dict[str, str]]]:
    """Tokenize code into `[[{\"cls\": ..., \"text\": ...}, ...], ...]` for live JS typing."""
    raw_lines = str(code or "").rstrip("\n").split("\n")
    lang_norm = (lang or "").strip().lower()
    is_plain = lang_norm in {"text", "plain", "plaintext", "output"}

    result: list[list[dict[str, str]]] = []
    for line in raw_lines:
        if not line:
            result.append([{"cls": "", "text": ""}])
            continue
        if is_plain:
            result.append([{"cls": "", "text": line}])
            continue
        if line.strip() == "---":
            result.append([{"cls": "tok-cmt", "text": line}])
            continue

        tokens: list[dict[str, str]] = []
        cur = 0
        for m in _TOKEN_RE.finditer(line):
            s, e = m.span()
            if s > cur:
                tokens.append({"cls": "", "text": line[cur:s]})
            tok = m.group(0)
            if m.group("comment") is not None:
                cls = "tok-cmt"
            elif m.group("string") is not None:
                cls = "tok-str"
            elif m.group("attr") is not None:
                cls = "tok-attr"
            elif m.group("number") is not None:
                cls = "tok-num"
            else:
                after = line[e:].lstrip()
                if tok in _KEYWORDS:
                    cls = "tok-kw"
                elif tok in _BUILTIN_TYPES or (tok[0].isupper() and not tok.isupper()):
                    cls = "tok-type"
                elif after.startswith("(") or after.startswith("!("):
                    cls = "tok-fn"
                else:
                    cls = ""
            tokens.append({"cls": cls, "text": tok})
            cur = e
        if cur < len(line):
            tokens.append({"cls": "", "text": line[cur:]})
        result.append(tokens)
    return result


def build_reel_css(theme_id: str, width: int, height: int) -> str:
    theme = THEMES[theme_id]
    vars_block = "\n".join(f"  {k}: {v};" for k, v in theme["vars"].items())
    is_narrow = width <= height
    pad = "48px 56px 52px" if is_narrow else "46px 68px 50px"
    hero_h1 = "62px" if is_narrow else "72px"
    scene_h2 = "44px" if is_narrow else "48px"
    code_font = "19px" if is_narrow else "21px"

    return f"""
:root {{
{vars_block}
  --w: {width}px;
  --h: {height}px;
  --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', 'Segoe UI', sans-serif;
  --font-mono: 'JetBrains Mono', 'SF Mono', 'IBM Plex Mono', ui-monospace, Menlo, Consolas, monospace;
}}

*, *::before, *::after {{ box-sizing: border-box; }}

html, body {{
  margin: 0;
  padding: 0;
  width: var(--w);
  height: var(--h);
  overflow: hidden;
  font-family: var(--font-sans);
  color: var(--ink);
  -webkit-font-smoothing: antialiased;
}}

.stage {{
  position: relative;
  width: var(--w);
  height: var(--h);
  overflow: hidden;
  border-top: 5px solid var(--accent);
  {theme['bg_css']}
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: {pad};
}}

.top-bar {{
  position: relative;
  z-index: 10;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--border);
  font-family: var(--font-mono);
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  color: var(--muted);
  flex-shrink: 0;
}}

.brand-tag {{
  display: inline-flex;
  align-items: center;
  gap: 10px;
  color: var(--ink);
}}

.brand-dot {{
  width: 10px;
  height: 10px;
  border-radius: 99px;
  background: var(--accent);
}}

.chapter-pill {{
  padding: 5px 14px;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--ink-soft);
  font-variant-numeric: tabular-nums;
}}

.scene-viewport {{
  position: relative;
  flex: 1;
  min-height: 0;
  width: 100%;
}}

.scene {{
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 24px;
  opacity: 0;
  pointer-events: none;
  will-change: transform, opacity;
}}

.kicker {{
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

.kicker.tone-positive {{
  color: var(--positive);
  background: var(--positive-tint);
  border-color: var(--positive);
}}

.hero-h1 {{
  margin: 0;
  font-size: {hero_h1};
  font-weight: 850;
  line-height: 1.05;
  letter-spacing: -0.03em;
  color: var(--ink);
}}

.hero-rule {{
  height: 5px;
  background: linear-gradient(90deg, var(--accent), var(--positive));
  border-radius: 3px;
  width: 0%;
}}

.scene-h2 {{
  margin: 0;
  font-size: {scene_h2};
  font-weight: 820;
  line-height: 1.1;
  letter-spacing: -0.025em;
  color: var(--ink);
}}

.subhead {{
  margin: 0;
  font-size: 25px;
  line-height: 1.42;
  color: var(--ink-soft);
  max-width: 92%;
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

.pill-row {{
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
}}

.pill {{
  padding: 11px 20px;
  background: var(--surface);
  border: 1.5px solid var(--border-strong);
  border-radius: var(--radius);
  font-family: var(--font-mono);
  font-size: 17px;
  font-weight: 750;
  color: var(--ink);
}}
.pill.tone-positive {{ border-color: var(--positive); color: var(--positive); background: var(--positive-tint); }}
.pill.tone-accent {{ border-color: var(--accent); color: var(--accent); background: var(--accent-tint); }}

/* Code Windows */
.code-win {{
  background: var(--code-bg);
  border: 1.5px solid var(--border-strong);
  border-radius: var(--radius);
  overflow: hidden;
  box-shadow: 0 18px 42px rgba(0, 0, 0, 0.28);
  display: flex;
  flex-direction: column;
}}
.code-win.tone-positive {{ border-color: var(--positive); }}

.code-win-bar {{
  display: flex;
  justify-content: space-between;
  align-items: center;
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

.win-dots {{
  display: inline-flex;
  gap: 7px;
  align-items: center;
  margin-right: 12px;
}}
.win-dot {{
  width: 10px;
  height: 10px;
  border-radius: 99px;
  background: var(--border-strong);
}}
.win-dot.d1 {{ background: var(--accent); }}
.win-dot.d2 {{ background: var(--amber); }}
.win-dot.d3 {{ background: var(--positive); }}

.win-badge {{
  padding: 3px 10px;
  border: 1px solid var(--positive);
  border-radius: 4px;
  color: var(--positive);
  font-size: 13px;
  font-weight: 800;
}}

.code-body {{
  margin: 0;
  padding: 20px 24px;
  font-family: var(--font-mono);
  font-size: {code_font};
  line-height: 1.52;
  color: var(--code-fg);
  min-height: 160px;
}}

.r-line {{
  display: flex;
  align-items: baseline;
  padding: 2px 8px;
  margin: 0 -8px;
  border-left: 3px solid transparent;
}}
.r-line.is-focus {{
  background: rgba(56, 189, 248, 0.13);
  border-left-color: var(--accent);
}}
.r-ln {{
  width: 2.0em;
  padding-right: 0.8em;
  text-align: right;
  opacity: 0.4;
  flex-shrink: 0;
}}
.r-lc {{ white-space: pre-wrap; }}

.cursor {{
  display: inline-block;
  width: 0.56em;
  height: 1.05em;
  vertical-align: text-bottom;
  background: var(--accent);
  margin-left: 2px;
}}

.tok-kw {{ color: var(--tok-kw); font-weight: 700; }}
.tok-type {{ color: var(--tok-type); }}
.tok-fn {{ color: var(--tok-fn); }}
.tok-str {{ color: var(--tok-str); }}
.tok-num {{ color: var(--tok-num); }}
.tok-attr {{ color: var(--tok-attr); }}
.tok-cmt {{ color: var(--tok-cmt); font-style: italic; }}

.term-out {{
  padding: 13px 22px;
  border-top: 1px dashed var(--border-strong);
  background: rgba(0, 0, 0, 0.28);
  font-family: var(--font-mono);
  font-size: 18px;
  font-weight: 700;
  color: var(--code-out);
}}

/* Dual Code Grid */
.dual-grid {{
  display: grid;
  grid-template-columns: {"1fr" if is_narrow else "1fr auto 1fr"};
  gap: 16px;
  align-items: center;
}}

.dual-bridge {{
  padding: 10px 14px;
  background: var(--accent-tint);
  border: 1.5px solid var(--accent);
  border-radius: var(--radius);
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--accent);
  text-align: center;
}}

.takeaway-bar {{
  padding: 14px 20px;
  background: var(--positive-tint);
  border: 1.5px solid var(--positive);
  border-left-width: 6px;
  border-radius: var(--radius);
  font-size: 20px;
  font-weight: 600;
  color: var(--ink);
}}

/* Pipeline Flow */
.pipe-grid {{
  display: grid;
  grid-template-columns: {"1fr" if is_narrow else "repeat(4, minmax(0, 1fr))"};
  gap: 16px;
}}

.pipe-card {{
  background: var(--surface);
  border: 1.5px solid var(--border);
  border-top: 4px solid var(--border-strong);
  border-radius: var(--radius);
  padding: 22px 20px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}}
.pipe-card.is-lit {{
  border-color: var(--positive);
  border-top-color: var(--accent);
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.22);
}}
.pipe-step {{
  font-family: var(--font-mono);
  font-size: 15px;
  font-weight: 800;
  color: var(--accent);
}}
.pipe-title {{
  font-size: 23px;
  font-weight: 800;
  color: var(--ink);
}}
.pipe-desc {{
  font-size: 17px;
  line-height: 1.4;
  color: var(--ink-soft);
}}

/* Metric Surge */
.surge-kpis {{
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}}
.surge-box {{
  background: var(--surface);
  border: 1.5px solid var(--border-strong);
  border-radius: var(--radius);
  padding: 20px 22px;
}}
.surge-num {{
  font-family: var(--font-mono);
  font-size: 50px;
  font-weight: 850;
  line-height: 1.0;
  font-variant-numeric: tabular-nums;
  color: var(--positive);
}}
.surge-num.tone-accent {{ color: var(--accent); }}
.surge-num.tone-neutral {{ color: var(--ink); }}
.surge-lbl {{
  margin-top: 8px;
  font-size: 18px;
  font-weight: 650;
  color: var(--ink);
}}
.surge-det {{
  margin-top: 3px;
  font-family: var(--font-mono);
  font-size: 13.5px;
  color: var(--muted);
}}

.surge-bars {{
  background: var(--surface);
  border: 1.5px solid var(--border);
  border-radius: var(--radius);
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 15px;
}}
.sbar-row {{ display: flex; flex-direction: column; gap: 6px; }}
.sbar-head {{
  display: flex;
  justify-content: space-between;
  font-size: 18px;
  font-weight: 650;
}}
.sbar-val {{
  font-family: var(--font-mono);
  font-weight: 800;
  color: var(--positive);
}}
.sbar-track {{
  width: 100%;
  height: 16px;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 4px;
  overflow: hidden;
}}
.sbar-fill {{
  height: 100%;
  width: 0%;
  background: linear-gradient(90deg, var(--accent), var(--positive));
}}
.sbar-fill.tone-neutral {{
  background: var(--muted);
}}

/* End Card */
.cta-links {{
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
}}
.cta-chip {{
  padding: 12px 22px;
  border: 1.5px solid var(--accent);
  border-radius: var(--radius);
  background: var(--surface);
  font-family: var(--font-mono);
  font-size: 18px;
  font-weight: 750;
  color: var(--ink);
}}

/* Bottom Bar & Progress */
.bottom-bar {{
  position: relative;
  z-index: 10;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-top: 14px;
  border-top: 1px solid var(--border);
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--muted);
  flex-shrink: 0;
}}

.progress-rail {{
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 6px;
  background: rgba(128, 128, 128, 0.16);
}}
.progress-fill {{
  height: 100%;
  width: 0%;
  background: linear-gradient(90deg, var(--accent), var(--positive));
}}

/* Interactive browser scrub bar (hidden during headless capture) */
.preview-controls {{
  position: fixed;
  right: 16px;
  bottom: 14px;
  z-index: 99;
  display: flex;
  gap: 8px;
  align-items: center;
  padding: 6px 12px;
  border-radius: 99px;
  background: rgba(10, 13, 18, 0.82);
  border: 1px solid rgba(255, 255, 255, 0.18);
  color: #fff;
  font-family: var(--font-mono);
  font-size: 12px;
  opacity: 0.25;
  transition: opacity 0.2s;
}}
.preview-controls:hover {{ opacity: 1; }}
html[data-capture="1"] .preview-controls {{ display: none !important; }}
"""
