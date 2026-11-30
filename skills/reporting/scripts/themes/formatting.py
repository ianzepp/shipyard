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
