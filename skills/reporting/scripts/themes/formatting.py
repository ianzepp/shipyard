"""Shared safe HTML escaping and inline formatting helpers for report themes."""

from __future__ import annotations

import html
import re
from typing import Any

CODE_SPAN_RE = re.compile(r"`([^`]+)`")
BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
ITALIC_RE = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)")


def escape_html(value: Any) -> str:
    """Escape arbitrary values for safe HTML text/attribute insertion."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def format_inline(text: Any) -> str:
    """Safely render lightweight inline markdown (`code`, **bold**, *italic*).

    All raw input is HTML-escaped before any formatting tags are introduced, so
    arbitrary untrusted text can never inject raw HTML or scripts.
    """
    if text is None:
        return ""
    raw = str(text)

    # Split on backtick code spans first so asterisks inside code stay literal.
    parts: list[str] = []
    cursor = 0
    for match in CODE_SPAN_RE.finditer(raw):
        before = raw[cursor : match.start()]
        parts.append(_format_emphasis(escape_html(before)))
        code_text = escape_html(match.group(1))
        parts.append(f'<code class="inline-code">{code_text}</code>')
        cursor = match.end()

    if cursor < len(raw):
        parts.append(_format_emphasis(escape_html(raw[cursor:])))

    return "".join(parts)


def _format_emphasis(escaped_text: str) -> str:
    formatted = BOLD_RE.sub(r"<strong>\1</strong>", escaped_text)
    formatted = ITALIC_RE.sub(r"<em>\1</em>", formatted)
    return formatted


def clamp_pct(value: float, lo: float, hi: float) -> float:
    """Map a numeric value onto [0.0, 100.0] within [lo, hi]."""
    if hi <= lo:
        return 0.0
    pct = ((value - lo) / (hi - lo)) * 100.0
    if pct < 0.0:
        return 0.0
    if pct > 100.0:
        return 100.0
    return pct


_KEYWORDS = frozenset(
    {
        # Rust / Go / TS / Python / C-like
        "fn",
        "func",
        "def",
        "class",
        "struct",
        "enum",
        "trait",
        "impl",
        "interface",
        "type",
        "let",
        "mut",
        "const",
        "var",
        "static",
        "pub",
        "export",
        "import",
        "from",
        "as",
        "use",
        "mod",
        "package",
        "return",
        "yield",
        "async",
        "await",
        "if",
        "else",
        "elif",
        "match",
        "switch",
        "case",
        "for",
        "in",
        "while",
        "loop",
        "break",
        "continue",
        "where",
        "true",
        "false",
        "null",
        "None",
        "True",
        "False",
        "self",
        "Self",
        # Faber Latin surface keywords
        "functio",
        "structura",
        "ordo",
        "pactum",
        "fixum",
        "varia",
        "generis",
        "publica",
        "importa",
        "ex",
        "redde",
        "si",
        "aliter",
        "elige",
        "casus",
        "pro",
        "dum",
        "verum",
        "falsum",
        "nihil",
        "via",
        "kernel",
        "main",
        "require",
        "throw",
        "exclusive",
        "inclusive",
        "pass",
        "sit",
        "requirit",
        "iace",
        "itera",
        "ante",
        "usque",
        "incipit",
        "nota",
    }
)

_BUILTIN_TYPES = frozenset(
    {
        "i8",
        "i16",
        "i32",
        "i64",
        "i128",
        "isize",
        "u8",
        "u16",
        "u32",
        "u64",
        "u128",
        "usize",
        "f16",
        "bf16",
        "f32",
        "f64",
        "bool",
        "str",
        "string",
        "String",
        "int",
        "float",
        "void",
        "any",
        "Vec",
        "Option",
        "Result",
        "Tensor",
        "list",
        "map",
        "set",
        "tf16",
        "tf32",
        "tf64",
        # Faber Latin types
        "textus",
        "numerus",
        "fractus",
        "bivalens",
        "octetus",
        "vacuum",
        "lista",
    }
)

_TOKEN_RE = re.compile(
    r"(?P<comment>//[^\n]*|#[^\n]*)"
    r"|(?P<string>\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')"
    r"|(?P<attr>@\s*[A-Za-z_][A-Za-z0-9_]*)"
    r"|(?P<number>\b(?:0x[0-9a-fA-F_]+|\d+(?:_\d+)*(?:\.\d+(?:_\d+)*)?(?:[eE][+-]?\d+)?[a-zA-Z0-9_]*)\b)"
    r"|(?P<ident>\b[A-Za-z_][A-Za-z0-9_]*\b)"
)


def highlight_code_line(line: str, *, lang: str = "") -> str:
    """Safely escape and syntax-highlight a single line of source code."""
    if not line:
        return ""
    lang_norm = (lang or "").strip().lower()
    if lang_norm in {"text", "plain", "plaintext", "output"}:
        return escape_html(line)

    # Frontmatter delimiter in .fab or YAML/Markdown
    stripped = line.strip()
    if stripped == "---":
        return f'<span class="tok-cmt">{escape_html(line)}</span>'

    parts: list[str] = []
    cursor = 0
    for match in _TOKEN_RE.finditer(line):
        start, end = match.span()
        if start > cursor:
            parts.append(escape_html(line[cursor:start]))

        token_text = match.group(0)
        escaped = escape_html(token_text)
        if match.group("comment") is not None:
            parts.append(f'<span class="tok-cmt">{escaped}</span>')
        elif match.group("string") is not None:
            parts.append(f'<span class="tok-str">{escaped}</span>')
        elif match.group("attr") is not None:
            parts.append(f'<span class="tok-attr">{escaped}</span>')
        elif match.group("number") is not None:
            parts.append(f'<span class="tok-num">{escaped}</span>')
        else:
            # Identifier classification
            after = line[end:].lstrip()
            if token_text in _KEYWORDS:
                parts.append(f'<span class="tok-kw">{escaped}</span>')
            elif token_text in _BUILTIN_TYPES or (
                token_text[0].isupper() and not token_text.isupper()
            ):
                parts.append(f'<span class="tok-type">{escaped}</span>')
            elif after.startswith("(") or after.startswith("!("):
                parts.append(f'<span class="tok-fn">{escaped}</span>')
            else:
                parts.append(escaped)
        cursor = end

    if cursor < len(line):
        parts.append(escape_html(line[cursor:]))

    return "".join(parts)


def highlight_code(
    code: str,
    *,
    lang: str = "",
    line_numbers: bool = False,
    highlight_lines: list[int] | set[int] | None = None,
) -> str:
    """Render escaped, syntax-highlighted code lines with optional diff & line markers."""
    raw_lines = str(code or "").rstrip("\n").split("\n")
    hl_set = {int(x) for x in (highlight_lines or []) if isinstance(x, int) or str(x).isdigit()}
    is_diff = (lang or "").strip().lower() in {"diff", "patch"}

    rendered_lines: list[str] = []
    for idx, line in enumerate(raw_lines, start=1):
        row_classes = ["code-line"]
        if idx in hl_set:
            row_classes.append("is-hl")
        if is_diff:
            if line.startswith("+") and not line.startswith("+++"):
                row_classes.append("is-add")
            elif line.startswith("-") and not line.startswith("---"):
                row_classes.append("is-del")
            elif line.startswith("@@"):
                row_classes.append("is-hunk")

        gutter = (
            f'<span class="code-ln" aria-hidden="true">{idx:>2}</span>'
            if line_numbers
            else ""
        )
        content = highlight_code_line(line, lang=lang) if line else " "
        rendered_lines.append(
            f'<span class="{" ".join(row_classes)}">{gutter}'
            f'<span class="code-lc">{content}</span></span>'
        )

    return "".join(rendered_lines)
