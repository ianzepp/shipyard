#!/usr/bin/env python3
"""Validate and render multi-slide LinkedIn/social carousels and technical decks.

Zero-dependency Python 3 CLI sharing Shipyard's 6 visual themes (`studio-dark`,
`audit-broadsheet`, `lab-notebook`, `field-notebook`, `whiteboard-marker`,
`blueprint`). Produces self-contained HTML5, swipeable multi-page LinkedIn PDFs,
and per-slide high-DPI PNG sequences via headless Chrome/Chromium.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from carousel_themes import (  # noqa: E402
    ASPECT_PRESETS,
    DEFAULT_THEME,
    THEMES,
    build_carousel_css,
    escape_html,
    format_inline,
    highlight_code,
)

SUPPORTED_BLOCKS = frozenset(
    {
        "hero_pills",
        "code_block",
        "code_compare",
        "kpi_grid",
        "bar_chart",
        "flow_steps",
        "bullets",
        "receipts",
        "callout",
        "cta",
    }
)

PLACEHOLDER_RE = re.compile(
    r"\b(?:TODO|TBD|FIXME|LOREM IPSUM|PLACEHOLDER)\b|\bXX+(?:\.\d+)?%",
    re.IGNORECASE,
)

CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _scan_placeholders(node: Any, path: str, warnings: list[str]) -> None:
    if isinstance(node, str):
        match = PLACEHOLDER_RE.search(node)
        if match:
            warnings.append(f"{path}: contains placeholder token '{match.group(0)}'")
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            _scan_placeholders(item, f"{path}[{idx}]", warnings)
    elif isinstance(node, dict):
        for key, val in node.items():
            _scan_placeholders(val, f"{path}.{key}" if path else str(key), warnings)


def validate_spec(spec: Any) -> tuple[list[str], list[str]]:
    """Validate a carousel JSON specification and return (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(spec, dict):
        return (["Top-level carousel spec must be a JSON object."], warnings)

    series = spec.get("series")
    if not isinstance(series, str) or not series.strip():
        errors.append("series: required non-empty header series/brand string.")

    theme_id = spec.get("theme")
    if theme_id is not None and theme_id not in THEMES:
        errors.append(
            f"theme: unknown theme '{theme_id}' (expected one of {', '.join(sorted(THEMES))})."
        )

    aspect = spec.get("aspect")
    if aspect is not None and aspect not in ASPECT_PRESETS:
        errors.append(
            f"aspect: unknown aspect '{aspect}' (expected one of {', '.join(sorted(ASPECT_PRESETS))})."
        )

    slides = spec.get("slides")
    if not isinstance(slides, list) or not slides:
        errors.append("slides: required non-empty list of slide objects.")
        return (errors, warnings)

    if len(slides) < 3:
        warnings.append(f"slides: only {len(slides)} slide(s); 4-9 slides recommended for carousels.")
    elif len(slides) > 12:
        warnings.append(f"slides: {len(slides)} slides may cause swipe fatigue (5-9 recommended).")

    for s_idx, slide in enumerate(slides):
        s_path = f"slides[{s_idx}]"
        if not isinstance(slide, dict):
            errors.append(f"{s_path}: must be an object.")
            continue

        headline = slide.get("headline")
        if not isinstance(headline, str) or not headline.strip():
            errors.append(f"{s_path}.headline: required non-empty string.")

        blocks = slide.get("blocks") or []
        if not isinstance(blocks, list):
            errors.append(f"{s_path}.blocks: must be a list when provided.")
            continue
        if len(blocks) > 3:
            warnings.append(
                f"{s_path}.blocks: {len(blocks)} blocks on one slide risks vertical clipping (1-2 recommended)."
            )

        for b_idx, block in enumerate(blocks):
            b_path = f"{s_path}.blocks[{b_idx}]"
            if not isinstance(block, dict):
                errors.append(f"{b_path}: must be an object.")
                continue
            btype = block.get("type")
            if btype not in SUPPORTED_BLOCKS:
                errors.append(
                    f"{b_path}.type: unsupported block type '{btype}' "
                    f"(expected one of {', '.join(sorted(SUPPORTED_BLOCKS))})."
                )
                continue
            _validate_block(block, btype, b_path, errors, warnings)

    if not spec.get("provenance"):
        warnings.append("provenance: omitted; add a provenance string documenting ground-truth sources.")

    _scan_placeholders(spec, "", warnings)
    return (errors, warnings)


def _validate_block(
    block: dict[str, Any],
    btype: str,
    b_path: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    if btype == "hero_pills":
        items = block.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{b_path}.items: required non-empty list.")

    elif btype == "code_block":
        code = block.get("code")
        if not isinstance(code, str) or not code.strip():
            errors.append(f"{b_path}.code: required non-empty code string.")
        elif len(code.splitlines()) > 16:
            warnings.append(f"{b_path}.code: {len(code.splitlines())} lines may crowd slide legibility (<=14 ideal).")

    elif btype == "code_compare":
        for side in ("left", "right"):
            pane = block.get(side)
            if not isinstance(pane, dict):
                errors.append(f"{b_path}.{side}: required object with 'label' and 'code'.")
                continue
            if not str(pane.get("label") or "").strip():
                errors.append(f"{b_path}.{side}.label: required non-empty label.")
            if not isinstance(pane.get("code"), str) or not pane["code"].strip():
                errors.append(f"{b_path}.{side}.code: required non-empty code string.")

    elif btype == "kpi_grid":
        items = block.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{b_path}.items: required non-empty list.")
            return
        for i, it in enumerate(items):
            if not isinstance(it, dict) or not str(it.get("value", "")).strip() or not str(it.get("label", "")).strip():
                errors.append(f"{b_path}.items[{i}]: requires non-empty 'value' and 'label'.")

    elif btype == "bar_chart":
        items = block.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{b_path}.items: required non-empty list.")
            return
        for i, it in enumerate(items):
            if not isinstance(it, dict) or not _is_number(it.get("value")) or float(it["value"]) < 0:
                errors.append(f"{b_path}.items[{i}].value: required non-negative number.")

    elif btype == "flow_steps":
        items = block.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{b_path}.items: required non-empty list.")
            return
        for i, it in enumerate(items):
            if not isinstance(it, dict) or not str(it.get("title", "")).strip():
                errors.append(f"{b_path}.items[{i}].title: required non-empty title.")

    elif btype == "bullets":
        items = block.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{b_path}.items: required non-empty list of strings.")

    elif btype == "receipts":
        items = block.get("items")
        if not isinstance(items, list) or not items:
            errors.append(f"{b_path}.items: required non-empty list.")
            return
        for i, it in enumerate(items):
            if not isinstance(it, dict) or not str(it.get("ref", "")).strip() or not str(it.get("text", "")).strip():
                errors.append(f"{b_path}.items[{i}]: requires non-empty 'ref' and 'text'.")

    elif btype == "callout":
        if not str(block.get("body") or block.get("lead") or "").strip():
            errors.append(f"{b_path}: callout requires 'lead' or 'body'.")

    elif btype == "cta":
        if not str(block.get("command") or block.get("body") or "").strip() and not block.get("links"):
            errors.append(f"{b_path}: cta requires 'command', 'body', or 'links'.")


def _render_code_card(pane: dict[str, Any], default_label: str = "") -> str:
    label = escape_html(pane.get("title") or pane.get("label") or default_label)
    lang = str(pane.get("lang") or "")
    badge = escape_html(pane.get("badge") or pane.get("tag") or (lang.upper() if lang else ""))
    tone = escape_html(pane.get("tone") or pane.get("badge_tone") or "neutral")
    code_html = highlight_code(
        str(pane.get("code") or ""),
        lang=lang,
        line_numbers=bool(pane.get("line_numbers", False)),
        highlight_lines=pane.get("highlight_lines"),
    )
    head_html = ""
    if label or badge:
        b_html = f'<span class="c-badge tone-{tone}">{badge}</span>' if badge else ""
        head_html = f'<div class="c-head"><span>{label}</span>{b_html}</div>'
    out = pane.get("output")
    out_html = f'<div class="c-out">{escape_html(out)}</div>' if out else ""
    return (
        f'<div class="c-card tone-{tone}">'
        f"{head_html}"
        f'<pre class="c-pre"><code>{code_html}</code></pre>'
        f"{out_html}"
        "</div>"
    )


def _render_block(block: dict[str, Any]) -> str:
    btype = block.get("type")
    if btype == "hero_pills":
        pills: list[str] = []
        for it in block.get("items") or []:
            if isinstance(it, dict):
                txt = escape_html(it.get("text") or it.get("label") or "")
                tone = escape_html(it.get("tone") or "neutral")
            else:
                txt = escape_html(it)
                tone = "neutral"
            pills.append(f'<span class="hero-pill tone-{tone}">{txt}</span>')
        return f'<div class="hero-pills">{"".join(pills)}</div>'

    if btype == "code_block":
        return _render_code_card(block)

    if btype == "code_compare":
        layout = str(block.get("layout") or "stack").lower()
        cls = "c-compare is-side" if layout == "split" else "c-compare"
        left = _render_code_card(block.get("left") or {}, "BEFORE")
        right = _render_code_card(block.get("right") or {}, "AFTER")
        return f'<div class="{cls}">{left}{right}</div>'

    if btype == "kpi_grid":
        items = block.get("items") or []
        cols_cls = "kpi-grid cols-3" if len(items) == 3 else "kpi-grid"
        boxes: list[str] = []
        for it in items:
            tone = escape_html(it.get("tone") or "neutral")
            val = escape_html(it.get("value") or "")
            lbl = format_inline(it.get("label") or "")
            det = it.get("detail")
            det_html = f'<div class="kpi-det">{format_inline(det)}</div>' if det else ""
            boxes.append(
                f'<div class="kpi-box"><div class="kpi-val tone-{tone}">{val}</div>'
                f'<div class="kpi-lbl">{lbl}</div>{det_html}</div>'
            )
        return f'<div class="{cols_cls}">{"".join(boxes)}</div>'

    if btype == "bar_chart":
        items = block.get("items") or []
        max_v = float(block.get("max") or max((float(x.get("value", 0)) for x in items), default=1.0)) or 1.0
        title = escape_html(block.get("title") or "")
        t_html = f'<div class="bar-group-title">{title}</div>' if title else ""
        rows: list[str] = []
        for it in items:
            val = max(0.0, float(it.get("value", 0.0)))
            pct = max(0.0, min(100.0, (val / max_v) * 100.0))
            disp = escape_html(it.get("display") or f"{val:g}")
            tone = escape_html(it.get("tone") or "neutral")
            lbl = format_inline(it.get("label") or "")
            rows.append(
                '<div class="bar-item">'
                f'<div class="bar-item-top"><span>{lbl}</span>'
                f'<span class="bar-item-val tone-{tone}">{disp}</span></div>'
                f'<div class="bar-track"><div class="bar-fill tone-{tone}" style="width:{pct:.2f}%"></div></div>'
                "</div>"
            )
        return f'<div class="bar-group">{t_html}{"".join(rows)}</div>'

    if btype == "flow_steps":
        items = block.get("items") or []
        layout = "flow-list is-row" if block.get("direction") == "row" else "flow-list"
        steps: list[str] = []
        for idx, it in enumerate(items, start=1):
            num = escape_html(it.get("step") or f"{idx:02d}")
            tone = escape_html(it.get("tone") or "neutral")
            title = format_inline(it.get("title") or "")
            desc = format_inline(it.get("detail") or it.get("body") or "")
            desc_html = f'<div class="flow-desc">{desc}</div>' if desc else ""
            steps.append(
                f'<div class="flow-step tone-{tone}">'
                f'<div class="flow-num">{num}</div>'
                f'<div class="flow-body"><div class="flow-title">{title}</div>{desc_html}</div>'
                "</div>"
            )
        return f'<div class="{layout}">{"".join(steps)}</div>'

    if btype == "bullets":
        lis = "".join(f"<li><span>{format_inline(x)}</span></li>" for x in (block.get("items") or []))
        return f'<ul class="slide-bullets">{lis}</ul>'

    if btype == "receipts":
        rows = []
        for it in block.get("items") or []:
            ref = escape_html(it.get("ref") or "")
            tone = escape_html(it.get("tone") or "accent")
            txt = format_inline(it.get("text") or "")
            rows.append(
                f'<div class="s-receipt"><div class="s-chip tone-{tone}">{ref}</div>'
                f'<div class="s-rtext">{txt}</div></div>'
            )
        return f'<div class="slide-receipts">{"".join(rows)}</div>'

    if btype == "callout":
        tone = escape_html(block.get("tone") or "accent")
        lead = escape_html(block.get("lead") or "")
        body = format_inline(block.get("body") or "")
        lead_html = f'<span class="slide-callout-lead">{lead}</span>' if lead else ""
        return f'<div class="slide-callout tone-{tone}">{lead_html}{body}</div>'

    if btype == "cta":
        parts: list[str] = []
        if block.get("body"):
            parts.append(f'<div class="slide-subhead" style="font-size:21px">{format_inline(block["body"])}</div>')
        if block.get("command"):
            parts.append(
                _render_code_card(
                    {
                        "label": block.get("command_label") or "QUICKSTART",
                        "lang": "sh",
                        "tone": "positive",
                        "code": block["command"],
                    }
                )
            )
        links = block.get("links") or []
        if links:
            l_html = "".join(f'<span class="cta-link">{escape_html(x)}</span>' for x in links)
            parts.append(f'<div class="cta-links">{l_html}</div>')
        return f'<div class="cta-card">{"".join(parts)}</div>'

    return ""


def render_slide_section(
    slide: dict[str, Any],
    idx: int,
    total: int,
    spec: dict[str, Any],
) -> str:
    series = escape_html(spec.get("series") or "SHIPYARD")
    is_hero = bool(slide.get("hero")) or (idx == 1 and slide.get("kind") == "hero")
    main_cls = "slide-main is-hero" if is_hero else "slide-main"

    kicker = slide.get("kicker")
    kicker_tone = escape_html(slide.get("kicker_tone") or "accent")
    kicker_html = (
        f'<div class="slide-kicker tone-{kicker_tone}">{escape_html(kicker)}</div>'
        if kicker
        else ""
    )

    headline = format_inline(slide.get("headline") or "")
    subhead = slide.get("subhead")
    subhead_html = f'<p class="slide-subhead">{format_inline(subhead)}</p>' if subhead else ""

    blocks = slide.get("blocks") or []
    blocks_html = (
        '<div class="slide-blocks">' + "".join(_render_block(b) for b in blocks) + "</div>"
        if blocks
        else ""
    )

    foot_left = escape_html(slide.get("footnote") or spec.get("provenance") or "")
    if idx < total:
        cue = escape_html(slide.get("cue") or "SWIPE ▸")
        right_html = f'<span class="slide-cue">{cue}</span>'
    else:
        stamp = escape_html(spec.get("stamp") or series)
        right_html = f'<span class="slide-stamp">{stamp}</span>'

    return (
        f'<section class="slide" data-slide="{idx}">'
        '<header class="slide-top">'
        f'<span class="slide-series"><span class="slide-series-dot"></span>{series}</span>'
        f'<span class="slide-counter">{idx:02d} / {total:02d}</span>'
        "</header>"
        f'<div class="{main_cls}">'
        f"{kicker_html}"
        f'<h1 class="slide-headline">{headline}</h1>'
        f"{subhead_html}"
        f"{blocks_html}"
        "</div>"
        '<footer class="slide-bottom">'
        f"<span>{foot_left}</span>"
        f"{right_html}"
        "</footer>"
        "</section>"
    )


def render_document(
    spec: dict[str, Any],
    *,
    theme_id: str | None = None,
    width: int = 1080,
    height: int = 1350,
    only_slide: int | None = None,
) -> str:
    tid = theme_id or spec.get("theme") or DEFAULT_THEME
    css = build_carousel_css(tid, width, height)
    slides = spec.get("slides") or []
    total = len(slides)
    body_cls = ' class="single-slide-mode"' if only_slide is not None else ""

    rendered: list[str] = []
    for i, s in enumerate(slides, start=1):
        if only_slide is not None and i != only_slide:
            continue
        rendered.append(render_slide_section(s, i, total, spec))

    title = escape_html(spec.get("title") or spec.get("series") or "Carousel")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width={width}, initial-scale=1" />
  <title>{title}</title>
  <style>{css}</style>
</head>
<body{body_cls}>
  <main class="deck">
    {"".join(rendered)}
  </main>
</body>
</html>
"""


def find_chrome_binary() -> str | None:
    for candidate in CHROME_CANDIDATES:
        if "/" in candidate:
            if Path(candidate).is_file():
                return candidate
        else:
            found = shutil.which(candidate)
            if found:
                return found
    return None


def export_carousel(
    spec: dict[str, Any],
    html_path: Path,
    *,
    theme_id: str,
    width: int,
    height: int,
    scale: float = 1.0,
    pdf_path: Path | None = None,
    png_dir: Path | None = None,
) -> list[str]:
    chrome = find_chrome_binary()
    if chrome is None:
        raise RuntimeError("Headless export requires Chrome or Chromium, which was not found.")

    written: list[str] = []
    if pdf_path is not None:
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path.resolve()}",
            html_path.resolve().as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0 or not pdf_path.exists():
            raise RuntimeError(f"Chrome PDF export failed: {res.stderr.strip()}")
        written.append(str(pdf_path))

    if png_dir is not None:
        png_dir.mkdir(parents=True, exist_ok=True)
        slides = spec.get("slides") or []
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            for idx in range(1, len(slides) + 1):
                single_html = render_document(
                    spec,
                    theme_id=theme_id,
                    width=width,
                    height=height,
                    only_slide=idx,
                )
                s_html_path = tmp_root / f"slide-{idx:02d}.html"
                s_html_path.write_text(single_html, encoding="utf-8")
                out_png = png_dir / f"slide-{idx:02d}.png"
                cmd = [
                    chrome,
                    "--headless=new",
                    "--disable-gpu",
                    "--hide-scrollbars",
                    f"--window-size={width},{height}",
                    f"--force-device-scale-factor={scale:g}",
                    f"--screenshot={out_png.resolve()}",
                    s_html_path.resolve().as_uri(),
                ]
                res = subprocess.run(cmd, capture_output=True, text=True, check=False)
                if res.returncode != 0 or not out_png.exists():
                    raise RuntimeError(
                        f"Chrome PNG export failed on slide {idx}: {res.stderr.strip()}"
                    )
                written.append(str(out_png))

    return written


def starter_spec() -> dict[str, Any]:
    return {
        "theme": DEFAULT_THEME,
        "aspect": "portrait",
        "series": "RUNTIME v2.4 // RELEASE BRIEFING",
        "provenance": "VERIFIED BENCHMARKS & GIT TAG v2.4.0",
        "stamp": "SHIPPED // v2.4.0",
        "slides": [
            {
                "kind": "hero",
                "hero": True,
                "kicker": "RELEASE ANNOUNCEMENT",
                "headline": "Zero-Copy Streaming Landed in Runtime 2.4.",
                "subhead": "Sub-millisecond frame dispatch, deterministic memory ceilings, and one-line migration.",
                "blocks": [
                    {
                        "type": "hero_pills",
                        "items": [
                            {"text": "-42% P99 Latency", "tone": "positive"},
                            {"text": "0 Heap Allocs / Frame", "tone": "accent"},
                            {"text": "Drop-In Upgrade", "tone": "neutral"},
                        ],
                    }
                ],
            },
            {
                "kicker": "BEFORE VS AFTER",
                "headline": "Eliminate intermediate buffer clones in one signature change",
                "blocks": [
                    {
                        "type": "code_compare",
                        "layout": "stack",
                        "left": {
                            "label": "v2.3 BUFFERED COPY",
                            "tag": "2 ALLOCS",
                            "tone": "alert",
                            "lang": "rust",
                            "code": "pub fn send_frame(buf: Vec<u8>) -> Result<(), Error> {\n    transport::write_owned(buf.clone())\n}",
                        },
                        "right": {
                            "label": "v2.4 BORROWED SLICE",
                            "tag": "0 ALLOCS",
                            "tone": "positive",
                            "lang": "rust",
                            "code": "pub fn send_frame(buf: &[u8]) -> Result<(), Error> {\n    transport::write_vectored(buf)\n}",
                        },
                    }
                ],
            },
            {
                "kicker": "MEASURED THROUGHPUT",
                "headline": "Sustained 1.84M msg/s on a single 8-core node",
                "blocks": [
                    {
                        "type": "kpi_grid",
                        "items": [
                            {"value": "1.84M", "label": "Messages / sec", "detail": "Up from 1.09M in v2.3", "tone": "positive"},
                            {"value": "0.61ms", "label": "P99 tail latency", "detail": "Down from 1.06ms", "tone": "accent"},
                        ],
                    },
                    {
                        "type": "bar_chart",
                        "title": "THROUGHPUT BY PAYLOAD TIER (MSG/S)",
                        "max": 2.0,
                        "items": [
                            {"label": "v2.4 Zero-Copy (64B)", "value": 1.84, "display": "1.84M/s", "tone": "positive"},
                            {"label": "v2.3 Owned Vec (64B)", "value": 1.09, "display": "1.09M/s", "tone": "neutral"},
                        ],
                    },
                ],
            },
            {
                "kicker": "UPGRADE IN 30 SECONDS",
                "headline": "Ready for production workloads today",
                "blocks": [
                    {
                        "type": "cta",
                        "body": "Pin **runtime 2.4.0** in `Cargo.toml` and run the migration check:",
                        "command": "cargo update -p runtime --precise 2.4.0\ncargo test --workspace",
                        "links": ["docs.example.dev/v2.4", "github.com/org/runtime"],
                    }
                ],
            },
        ],
    }


def resolve_dimensions(spec: dict[str, Any], args: argparse.Namespace) -> tuple[int, int]:
    aspect = args.aspect or spec.get("aspect") or "portrait"
    default_w, default_h, _ = ASPECT_PRESETS.get(aspect, ASPECT_PRESETS["portrait"])
    return (args.width or default_w, args.height or default_h)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Validate and render Shipyard multi-slide carousels (HTML, LinkedIn PDF, PNG slides)."
    )
    p.add_argument("--input", "-i", help="Path to carousel JSON spec (or '-' for stdin).")
    p.add_argument("--output", "-o", help="Output path for self-contained multi-slide HTML.")
    p.add_argument("--pdf", help="Output path for multi-page LinkedIn-ready PDF carousel.")
    p.add_argument("--png-dir", help="Directory to export per-slide PNGs (slide-01.png .. slide-NN.png).")
    p.add_argument("--theme", help=f"Theme override (default '{DEFAULT_THEME}').")
    p.add_argument("--aspect", choices=sorted(ASPECT_PRESETS), help="Aspect preset override.")
    p.add_argument("--width", type=int, help="Explicit slide width in px.")
    p.add_argument("--height", type=int, help="Explicit slide height in px.")
    p.add_argument("--scale", type=float, default=1.0, help="PNG device scale factor (default 1.0 for 1080p base).")
    p.add_argument("--validate-only", action="store_true", help="Validate spec JSON and exit.")
    p.add_argument("--strict", action="store_true", help="Treat warnings as errors.")
    p.add_argument("--list-themes", action="store_true", help="List registered themes and aspect presets.")
    p.add_argument("--starter-spec", action="store_true", help="Print a starter carousel JSON spec.")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_themes:
        print("Themes:")
        for tid in sorted(THEMES):
            mark = " (default)" if tid == DEFAULT_THEME else ""
            print(f"  {tid}{mark} — {THEMES[tid]['name']}: {THEMES[tid]['summary']}")
        print("\nAspect Presets:")
        for aid, (w, h, desc) in ASPECT_PRESETS.items():
            print(f"  {aid} ({w}x{h}) — {desc}")
        return 0

    if args.starter_spec:
        print(json.dumps(starter_spec(), indent=2))
        return 0

    if not args.input:
        parser.error("--input is required unless using --list-themes or --starter-spec.")

    try:
        raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
        spec = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error reading spec: {exc}", file=sys.stderr)
        return 2

    errors, warnings = validate_spec(spec)
    if args.theme and args.theme not in THEMES:
        errors.append(f"Unknown --theme '{args.theme}'.")

    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)

    if errors or (args.strict and warnings):
        return 1

    theme_id = args.theme or spec.get("theme") or DEFAULT_THEME
    width, height = resolve_dimensions(spec, args)

    if args.validate_only:
        print(
            json.dumps(
                {
                    "valid": True,
                    "theme": theme_id,
                    "slides": len(spec.get("slides", [])),
                    "width": width,
                    "height": height,
                    "warnings": warnings,
                },
                indent=2,
            )
        )
        return 0

    html_doc = render_document(spec, theme_id=theme_id, width=width, height=height)

    if not args.output and not args.pdf and not args.png_dir:
        sys.stdout.write(html_doc)
        return 0

    if args.output:
        html_path = Path(args.output)
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(html_doc, encoding="utf-8")
        print(f"Wrote HTML: {html_path}")
    else:
        base_target = Path(args.pdf) if args.pdf else (Path(args.png_dir) / "deck.html")
        html_path = base_target.with_suffix(".html")
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(html_doc, encoding="utf-8")
        print(f"Wrote HTML: {html_path}")

    if args.pdf or args.png_dir:
        try:
            written = export_carousel(
                spec,
                html_path,
                theme_id=theme_id,
                width=width,
                height=height,
                scale=args.scale,
                pdf_path=Path(args.pdf) if args.pdf else None,
                png_dir=Path(args.png_dir) if args.png_dir else None,
            )
            for out in written:
                print(f"Exported: {out}")
        except RuntimeError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 3

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
