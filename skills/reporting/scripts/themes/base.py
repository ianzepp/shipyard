"""Shared theme-agnostic HTML builder for Shipyard reporting themes.

Themes supply CSS, metadata, and optional ornament hooks while inheriting
consistent semantic markup, XSS-safe inline formatting, and responsive
broadsheet/document layout logic across all 8 block primitives.
"""

from __future__ import annotations

from typing import Any

from themes.formatting import clamp_pct, escape_html, format_inline, highlight_code

SHARED_CODE_CSS = r"""
/* ── Shared Code Block & Code Compare Primitives ─────────────────── */
.code-block-wrap,
.code-compare-wrap {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.code-compare-heading {
  font-family: var(--font-mono, monospace);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--code-heading, inherit);
  opacity: 0.85;
}

.code-compare-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  align-items: stretch;
}

.code-compare-grid.is-stack {
  grid-template-columns: minmax(0, 1fr);
}

.code-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  border: 1px solid var(--code-border, rgba(128, 128, 128, 0.35));
  background: var(--code-bg, #16181d);
  color: var(--code-fg, #e6edf3);
  overflow: hidden;
}

.code-card.tone-positive {
  border-color: var(--code-border-positive, var(--positive, #0e7a6d));
}

.code-card.tone-alert {
  border-color: var(--code-border-alert, var(--accent, #d9381e));
}

.code-card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding: 5px 10px;
  background: var(--code-head-bg, rgba(255, 255, 255, 0.05));
  border-bottom: 1px solid var(--code-border, rgba(128, 128, 128, 0.28));
  font-family: var(--font-mono, monospace);
  font-size: 9.6px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--code-head-fg, var(--code-fg, #cbd5e1));
}

.code-card-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.code-badge {
  flex-shrink: 0;
  padding: 1px 6px;
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.06em;
  border: 1px solid currentColor;
  color: var(--code-badge-neutral, #94a3b8);
}

.code-badge.tone-positive { color: var(--code-badge-positive, #34d399); }
.code-badge.tone-alert { color: var(--code-badge-alert, #f87171); }
.code-badge.tone-amber { color: var(--code-badge-amber, #fbbf24); }

.code-pre {
  margin: 0;
  padding: 9px 11px;
  font-family: var(--font-mono, monospace);
  font-size: 11px;
  line-height: 1.48;
  tab-size: 2;
  overflow-x: auto;
  flex: 1;
}

.code-line {
  display: flex;
  align-items: baseline;
  min-width: min-content;
  padding: 0 3px;
  margin: 0 -3px;
}

.code-line.is-hl {
  background: var(--code-hl-bg, rgba(255, 200, 60, 0.13));
  border-left: 2px solid var(--code-hl-bar, #f59e0b);
  padding-left: 5px;
}

.code-line.is-add {
  background: var(--code-add-bg, rgba(46, 160, 67, 0.16));
  color: var(--code-add-fg, inherit);
}

.code-line.is-del {
  background: var(--code-del-bg, rgba(248, 81, 73, 0.16));
  color: var(--code-del-fg, inherit);
}

.code-line.is-hunk {
  color: var(--tok-cmt, #8b949e);
}

.code-ln {
  user-select: none;
  flex-shrink: 0;
  width: 2.1em;
  padding-right: 0.75em;
  text-align: right;
  color: var(--code-ln, rgba(148, 163, 184, 0.5));
  font-variant-numeric: tabular-nums;
}

.code-lc {
  white-space: pre-wrap;
  word-break: break-word;
}

.tok-kw { color: var(--tok-kw, #ff7b72); font-weight: 600; }
.tok-type { color: var(--tok-type, #79c0ff); }
.tok-fn { color: var(--tok-fn, #d2a8ff); }
.tok-str { color: var(--tok-str, #a5d6ff); }
.tok-num { color: var(--tok-num, #ffa657); }
.tok-attr { color: var(--tok-attr, #f2cc60); }
.tok-cmt { color: var(--tok-cmt, #8b949e); font-style: italic; }

.code-output {
  padding: 5px 10px;
  border-top: 1px dashed var(--code-border, rgba(128, 128, 128, 0.3));
  background: var(--code-out-bg, rgba(0, 0, 0, 0.22));
  font-family: var(--font-mono, monospace);
  font-size: 10.3px;
  line-height: 1.4;
  color: var(--code-out-fg, #a7f3d0);
  white-space: pre-wrap;
}

.code-caption {
  font-size: 11px;
  line-height: 1.38;
  opacity: 0.84;
}

@media (max-width: 900px) {
  .code-compare-grid { grid-template-columns: 1fr; }
}
"""


def render_title_with_slashes(title: str) -> str:
    parts = title.split("//")
    if len(parts) == 1:
        return escape_html(title)
    escaped = [escape_html(p.strip()) for p in parts]
    return ' <span class="slash-sep">//</span> '.join(escaped)


def render_masthead(spec: dict[str, Any], *, hero_prefix: str = "", hero_suffix: str = "") -> str:
    title_html = render_title_with_slashes(str(spec.get("title", "REPORT")))
    meta_items = spec.get("meta") or []
    meta_parts: list[str] = []
    for item in meta_items:
        if isinstance(item, dict):
            val = escape_html(item.get("value", ""))
            lbl = escape_html(item.get("label", ""))
            if val and lbl:
                meta_parts.append(
                    f'<span class="meta-item"><span class="meta-val">{val}</span> {lbl}</span>'
                )
            elif val:
                meta_parts.append(
                    f'<span class="meta-item"><span class="meta-val">{val}</span></span>'
                )
            else:
                meta_parts.append(f'<span class="meta-item">{lbl}</span>')
        else:
            meta_parts.append(f'<span class="meta-item">{escape_html(item)}</span>')

    meta_html = ""
    if meta_parts:
        joined = '<span class="meta-dot" aria-hidden="true">&middot;</span>'.join(meta_parts)
        meta_html = f'<div class="masthead-meta">{joined}</div>'

    hero_html = ""
    hero = spec.get("hero_kpi")
    if isinstance(hero, dict) and hero.get("value") is not None:
        tone = escape_html(hero.get("tone", "alert"))
        val = escape_html(hero.get("value", ""))
        lbl = escape_html(hero.get("label", ""))
        hero_html = (
            '<div class="masthead-hero">'
            f"{hero_prefix}"
            f'<div class="masthead-hero-value tone-{tone}">{val}</div>'
            f'<div class="masthead-hero-label">{lbl}</div>'
            f"{hero_suffix}"
            "</div>"
        )

    return (
        '<header class="masthead">'
        '<div class="masthead-main">'
        f'<h1 class="masthead-title">{title_html}</h1>'
        f"{meta_html}"
        "</div>"
        f"{hero_html}"
        "</header>"
    )


def render_kpi_strip(block: dict[str, Any]) -> str:
    items = block.get("items") or []
    cols = max(1, min(len(items), 4))
    cells: list[str] = []
    for item in items:
        tone = escape_html(item.get("tone", "neutral"))
        val = escape_html(item.get("value", ""))
        lbl = format_inline(item.get("label", ""))
        detail = item.get("detail")
        detail_html = f'<div class="kpi-detail">{format_inline(detail)}</div>' if detail else ""
        cells.append(
            '<div class="kpi-cell">'
            f'<div class="kpi-value tone-{tone}">{val}</div>'
            f'<div class="kpi-label">{lbl}</div>'
            f"{detail_html}"
            "</div>"
        )
    return (
        f'<div class="kpi-strip" style="grid-template-columns: repeat({cols}, minmax(0, 1fr));">'
        + "".join(cells)
        + "</div>"
    )


def render_stacked_bar(block: dict[str, Any]) -> str:
    title = escape_html(block.get("title", ""))
    callout = escape_html(block.get("callout", ""))
    segments = block.get("segments") or []

    total = sum(max(0.0, float(seg.get("pct", 0.0))) for seg in segments)
    norm = total if total > 0 else 100.0

    seg_bars: list[str] = []
    legend_items: list[str] = []
    for seg in segments:
        pct = max(0.0, float(seg.get("pct", 0.0)))
        width_pct = (pct / norm) * 100.0
        tone = escape_html(seg.get("tone", "neutral"))
        label = escape_html(seg.get("label", ""))
        display_pct = escape_html(seg.get("display", f"{pct:g}%"))
        seg_bars.append(
            f'<div class="stacked-bar-seg seg-{tone}" '
            f'style="width: {width_pct:.4f}%" '
            f'title="{label}: {display_pct}"></div>'
        )
        legend_items.append(
            '<span class="legend-item">'
            f'<span class="legend-swatch seg-{tone}" aria-hidden="true"></span>'
            f'<span>{label}</span> <span class="legend-pct">{display_pct}</span>'
            "</span>"
        )

    header_html = ""
    if title or callout:
        header_html = (
            '<div class="stacked-bar-header">'
            f"<span>{title}</span>"
            f'<span class="stacked-bar-callout">{callout}</span>'
            "</div>"
        )

    return (
        '<div class="stacked-bar-block">'
        f"{header_html}"
        f'<div class="stacked-bar-track" role="img" aria-label="{title}">'
        + "".join(seg_bars)
        + "</div>"
        '<div class="stacked-bar-legend">'
        + "".join(legend_items)
        + "</div>"
        "</div>"
    )


def render_comparison_table(block: dict[str, Any]) -> str:
    columns = block.get("columns") or []
    rows = block.get("rows") or []

    ths = "".join(f"<th>{escape_html(col)}</th>" for col in columns)
    trs: list[str] = []
    for row in rows:
        label = format_inline(row.get("label", ""))
        cells = row.get("values") or []
        tds = [f'<td class="col-label">{label}</td>']
        for cell in cells:
            if isinstance(cell, dict):
                text = format_inline(cell.get("text", ""))
                tone = escape_html(cell.get("tone", "neutral"))
            else:
                text = format_inline(cell)
                tone = "neutral"
            tds.append(f'<td class="col-val tone-{tone}">{text}</td>')
        trs.append("<tr>" + "".join(tds) + "</tr>")

    return (
        '<table class="cmp-table">'
        f"<thead><tr>{ths}</tr></thead>"
        f"<tbody>{''.join(trs)}</tbody>"
        "</table>"
    )


def render_callout(block: dict[str, Any], *, ornament: str = "") -> str:
    tone = escape_html(block.get("tone", "alert"))
    lead = escape_html(block.get("lead", ""))
    body = format_inline(block.get("body", ""))
    quote = block.get("quote")

    parts: list[str] = []
    if lead:
        lead_str = lead if lead.endswith(":") else f"{lead}:"
        parts.append(f'<span class="callout-lead">{lead_str}</span> ')
    if body:
        parts.append(body)
    if quote:
        q_escaped = escape_html(quote)
        if not (q_escaped.startswith("&quot;") and q_escaped.endswith("&quot;")):
            q_escaped = f"&ldquo;{q_escaped}&rdquo;"
        parts.append(f' <span class="callout-quote">{q_escaped}</span>')

    return f'<div class="callout tone-{tone}">{ornament}{"".join(parts)}</div>'


def render_range_shifts(block: dict[str, Any]) -> str:
    items = block.get("items") or []
    rows_html: list[str] = []

    for item in items:
        label = escape_html(item.get("label", ""))
        from_val = float(item.get("from", 0.0))
        to_val = float(item.get("to", 0.0))

        lo = item.get("min")
        hi = item.get("max")
        if lo is None or hi is None:
            span = abs(to_val - from_val) or max(abs(from_val), abs(to_val), 1.0)
            if lo is None:
                lo = min(0.0, min(from_val, to_val) - span * 0.25)
            if hi is None:
                hi = max(from_val, to_val) + span * 0.25
        lo_f = float(lo)
        hi_f = float(hi)

        from_pct = 4.0 + clamp_pct(from_val, lo_f, hi_f) * 0.92
        to_pct = 4.0 + clamp_pct(to_val, lo_f, hi_f) * 0.92
        span_left = min(from_pct, to_pct)
        span_width = abs(to_pct - from_pct)

        from_text = escape_html(item.get("from_label", f"{from_val:g}"))
        to_text = escape_html(item.get("to_label", f"{to_val:g}"))
        delta_text = escape_html(item.get("delta", ""))
        delta_tone = escape_html(item.get("delta_tone", "ink"))
        span_tone = escape_html(item.get("span_tone", "accent"))

        delta_html = (
            f'<span class="shift-delta tone-{delta_tone}">{delta_text}</span>'
            if delta_text
            else ""
        )

        rows_html.append(
            '<div class="shift-row">'
            '<div class="shift-head">'
            f'<div class="shift-label">{label}</div>'
            '<div class="shift-meta">'
            f'<span class="shift-values">{from_text} &rarr; '
            f'<span class="shift-to">{to_text}</span></span>'
            f"{delta_html}"
            "</div>"
            "</div>"
            '<div class="shift-track-wrap" aria-hidden="true">'
            '<div class="shift-rail">'
            f'<div class="shift-span tone-{span_tone}" '
            f'style="left: {span_left:.2f}%; width: {span_width:.2f}%;"></div>'
            f'<div class="shift-marker shift-marker-from" style="left: {from_pct:.2f}%;"></div>'
            f'<div class="shift-marker shift-marker-to" style="left: {to_pct:.2f}%;"></div>'
            "</div>"
            "</div>"
            "</div>"
        )

    legend = block.get("legend") or {}
    from_key = escape_html(legend.get("from", ""))
    to_key = escape_html(legend.get("to", ""))
    verified = escape_html(legend.get("verified", ""))
    footer_html = ""
    if from_key or to_key or verified:
        key_parts: list[str] = []
        if from_key:
            key_parts.append(
                '<span class="shift-key">'
                '<span class="key-box key-box-from" aria-hidden="true"></span>'
                f"{from_key}</span>"
            )
        if to_key:
            key_parts.append(
                '<span class="shift-key">'
                '<span class="key-box key-box-to" aria-hidden="true"></span>'
                f"{to_key}</span>"
            )
        keys_joined = ' <span class="shift-dot" aria-hidden="true">&middot;</span> '.join(key_parts)
        footer_html = (
            '<div class="shift-footer">'
            f'<div class="shift-legend">{keys_joined}</div>'
            f'<div class="shift-verified">{verified}</div>'
            "</div>"
        )

    return '<div class="range-shifts">' + "".join(rows_html) + footer_html + "</div>"


def render_receipts(block: dict[str, Any]) -> str:
    items = block.get("items") or []
    rows: list[str] = []
    for item in items:
        ref = escape_html(item.get("ref", ""))
        tone = escape_html(item.get("tone", "alert"))
        text = format_inline(item.get("text", ""))
        rows.append(
            '<div class="receipt-row">'
            f'<div class="receipt-chip tone-{tone}" title="{ref}">{ref}</div>'
            f'<div class="receipt-text">{text}</div>'
            "</div>"
        )
    return '<div class="receipts-list">' + "".join(rows) + "</div>"


def render_bar_list(block: dict[str, Any]) -> str:
    items = block.get("items") or []
    explicit_max = block.get("max")
    max_val = (
        float(explicit_max)
        if explicit_max is not None
        else max((float(it.get("value", 0.0)) for it in items), default=1.0)
    )
    if max_val <= 0:
        max_val = 1.0

    rows: list[str] = []
    for item in items:
        label = format_inline(item.get("label", ""))
        val = max(0.0, float(item.get("value", 0.0)))
        display = escape_html(item.get("display", f"{val:g}"))
        tone = escape_html(item.get("tone", "ink"))
        width_pct = clamp_pct(val, 0.0, max_val)
        rows.append(
            '<div class="bar-row">'
            '<div class="bar-row-head">'
            f'<span class="bar-row-label">{label}</span>'
            f'<span class="bar-row-val">{display}</span>'
            "</div>"
            '<div class="bar-row-track">'
            f'<div class="bar-row-fill tone-{tone}" style="width: {width_pct:.2f}%;"></div>'
            "</div>"
            "</div>"
        )
    return '<div class="bar-list">' + "".join(rows) + "</div>"


def render_notes(block: dict[str, Any]) -> str:
    items = block.get("items") or []
    lis = "".join(f"<li>{format_inline(item)}</li>" for item in items)
    return f'<ul class="notes-list">{lis}</ul>'


def _render_single_code_card(
    pane: dict[str, Any],
    *,
    default_title: str = "",
) -> str:
    title = escape_html(pane.get("title") or pane.get("label") or default_title)
    lang = str(pane.get("lang") or "")
    badge = escape_html(pane.get("badge") or pane.get("tag") or (lang.upper() if lang else ""))
    badge_tone = escape_html(pane.get("badge_tone") or pane.get("tone") or "neutral")
    card_tone = escape_html(pane.get("tone") or "neutral")
    line_numbers = bool(pane.get("line_numbers", False))
    highlight_lines = pane.get("highlight_lines") or []
    code_html = highlight_code(
        str(pane.get("code") or ""),
        lang=lang,
        line_numbers=line_numbers,
        highlight_lines=highlight_lines,
    )

    head_html = ""
    if title or badge:
        badge_html = (
            f'<span class="code-badge tone-{badge_tone}">{badge}</span>'
            if badge
            else ""
        )
        head_html = (
            '<div class="code-card-head">'
            f'<span class="code-card-title">{title}</span>'
            f"{badge_html}"
            "</div>"
        )

    out_raw = pane.get("output")
    out_html = (
        f'<div class="code-output">{escape_html(out_raw)}</div>'
        if out_raw is not None and str(out_raw).strip()
        else ""
    )

    return (
        f'<div class="code-card tone-{card_tone}">'
        f"{head_html}"
        f'<pre class="code-pre"><code>{code_html}</code></pre>'
        f"{out_html}"
        "</div>"
    )


def render_code_block(block: dict[str, Any]) -> str:
    card = _render_single_code_card(block)
    caption = block.get("caption")
    cap_html = (
        f'<div class="code-caption">{format_inline(caption)}</div>'
        if caption
        else ""
    )
    return f'<div class="code-block-wrap">{card}{cap_html}</div>'


def render_code_compare(block: dict[str, Any]) -> str:
    heading = escape_html(block.get("title") or "")
    head_html = f'<div class="code-compare-heading">{heading}</div>' if heading else ""
    layout = str(block.get("layout") or "split").strip().lower()
    grid_cls = "code-compare-grid is-stack" if layout == "stack" else "code-compare-grid"
    left_card = _render_single_code_card(block.get("left") or {}, default_title="BEFORE")
    right_card = _render_single_code_card(block.get("right") or {}, default_title="AFTER")
    caption = block.get("caption")
    cap_html = (
        f'<div class="code-caption">{format_inline(caption)}</div>'
        if caption
        else ""
    )
    return (
        '<div class="code-compare-wrap">'
        f"{head_html}"
        f'<div class="{grid_cls}">{left_card}{right_card}</div>'
        f"{cap_html}"
        "</div>"
    )


def render_panel(
    section: dict[str, Any],
    index: int,
    *,
    callout_ornament: str = "",
    panel_prefix: str = "",
    title_sep: str = "//",
) -> str:
    num = section.get("number")
    num_str = escape_html(num) if num else f"{index:02d}"
    title = escape_html(section.get("title", "SECTION"))
    tag = escape_html(section.get("tag", ""))
    tag_tone = escape_html(section.get("tag_tone", "alert"))

    tag_html = f'<span class="panel-tag tone-{tag_tone}">{tag}</span>' if tag else ""

    blocks_html: list[str] = []
    for block in section.get("blocks") or []:
        btype = block.get("type", "")
        if btype == "kpi_strip":
            blocks_html.append(render_kpi_strip(block))
        elif btype == "stacked_bar":
            blocks_html.append(render_stacked_bar(block))
        elif btype == "comparison_table":
            blocks_html.append(render_comparison_table(block))
        elif btype == "callout":
            blocks_html.append(render_callout(block, ornament=callout_ornament))
        elif btype == "range_shifts":
            blocks_html.append(render_range_shifts(block))
        elif btype == "receipts":
            blocks_html.append(render_receipts(block))
        elif btype == "bar_list":
            blocks_html.append(render_bar_list(block))
        elif btype == "notes":
            blocks_html.append(render_notes(block))
        elif btype == "code_block":
            blocks_html.append(render_code_block(block))
        elif btype == "code_compare":
            blocks_html.append(render_code_compare(block))

    return (
        '<section class="panel">'
        f"{panel_prefix}"
        '<div class="panel-header">'
        f'<h2 class="panel-title"><span class="panel-num">{num_str}</span> '
        f'<span class="panel-sep">{escape_html(title_sep)}</span> {title}</h2>'
        f"{tag_html}"
        "</div>"
        f'<div class="panel-body">{"".join(blocks_html)}</div>'
        "</section>"
    )


def render_sections(
    sections: list[dict[str, Any]],
    *,
    callout_ornament: str = "",
    panel_prefix: str = "",
    title_sep: str = "//",
) -> str:
    if not sections:
        return ""

    indexed = [(idx + 1, sec) for idx, sec in enumerate(sections)]
    has_explicit_cols = any(sec.get("column") in ("left", "right", "full") for _, sec in indexed)

    def make_panel(sec: dict[str, Any], idx: int) -> str:
        return render_panel(
            sec,
            idx,
            callout_ornament=callout_ornament,
            panel_prefix=panel_prefix,
            title_sep=title_sep,
        )

    if not has_explicit_cols:
        if len(indexed) == 1:
            return f'<main class="grid-stack">{make_panel(indexed[0][1], 1)}</main>'
        if len(indexed) == 3:
            left_html = make_panel(indexed[0][1], 1)
            right_html = make_panel(indexed[1][1], 2) + make_panel(indexed[2][1], 3)
            return (
                '<main class="grid-stack">'
                '<div class="dossier-columns">'
                f'<div class="dossier-col">{left_html}</div>'
                f'<div class="dossier-col">{right_html}</div>'
                "</div>"
                "</main>"
            )
        left_parts: list[str] = []
        right_parts: list[str] = []
        for idx, sec in indexed:
            if idx % 2 == 1:
                left_parts.append(make_panel(sec, idx))
            else:
                right_parts.append(make_panel(sec, idx))
        return (
            '<main class="grid-stack">'
            '<div class="dossier-columns">'
            f'<div class="dossier-col">{"".join(left_parts)}</div>'
            f'<div class="dossier-col">{"".join(right_parts)}</div>'
            "</div>"
            "</main>"
        )

    chunks: list[str] = []
    left_buf: list[str] = []
    right_buf: list[str] = []

    def flush_band() -> None:
        if not left_buf and not right_buf:
            return
        chunks.append(
            '<div class="dossier-columns">'
            f'<div class="dossier-col">{"".join(left_buf)}</div>'
            f'<div class="dossier-col">{"".join(right_buf)}</div>'
            "</div>"
        )
        left_buf.clear()
        right_buf.clear()

    for idx, sec in indexed:
        col = sec.get("column", "auto")
        panel_html = make_panel(sec, idx)
        if col == "full":
            flush_band()
            chunks.append(panel_html)
        elif col == "left":
            left_buf.append(panel_html)
        elif col == "right":
            right_buf.append(panel_html)
        else:
            if len(left_buf) <= len(right_buf):
                left_buf.append(panel_html)
            else:
                right_buf.append(panel_html)

    flush_band()
    return f'<main class="grid-stack">{"".join(chunks)}</main>'


def render_footer(spec: dict[str, Any]) -> str:
    footer = spec.get("footer")
    if not isinstance(footer, dict):
        return ""
    provenance = escape_html(footer.get("provenance", ""))
    stamp = escape_html(footer.get("stamp", ""))
    if not provenance and not stamp:
        return ""
    stamp_html = f'<div class="footer-stamp">{stamp}</div>' if stamp else ""
    return (
        '<footer class="sheet-footer">'
        f'<div class="footer-provenance">{provenance}</div>'
        f"{stamp_html}"
        "</footer>"
    )


def build_html_document(
    spec: dict[str, Any],
    *,
    css: str,
    sheet_prefix: str = "",
    sheet_suffix: str = "",
    callout_ornament: str = "",
    panel_prefix: str = "",
    hero_prefix: str = "",
    hero_suffix: str = "",
    title_sep: str = "//",
) -> str:
    doc_title = escape_html(spec.get("title", "Report"))
    masthead = render_masthead(spec, hero_prefix=hero_prefix, hero_suffix=hero_suffix)
    body_grid = render_sections(
        spec.get("sections") or [],
        callout_ornament=callout_ornament,
        panel_prefix=panel_prefix,
        title_sep=title_sep,
    )
    footer = render_footer(spec)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{doc_title}</title>
  <style>{SHARED_CODE_CSS}
{css}</style>
</head>
<body>
  <div class="sheet">
    {sheet_prefix}
    {masthead}
    {body_grid}
    {footer}
    {sheet_suffix}
  </div>
</body>
</html>
"""
