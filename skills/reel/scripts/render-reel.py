#!/usr/bin/env python3
"""Validate and render short-form animated technical videos (MP4 + HTML5 + Poster).

Zero-dependency Python 3 CLI that compiles a verified JSON storyboard into a
deterministic HTML5/JS scene timeline (`window.__setTime(t)`), steps frames via
headless Chrome DevTools Protocol (CDP), and encodes X/LinkedIn-ready H.264
`yuv420p` MP4 video via `ffmpeg`.
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from cdp_client import CDPClient, wait_for_page_ws_url  # noqa: E402
from reel_themes import (  # noqa: E402
    ASPECT_PRESETS,
    DEFAULT_THEME,
    THEMES,
    build_reel_css,
    escape_html,
    format_inline,
    tokenize_code_lines,
)

SUPPORTED_SCENES = frozenset(
    {
        "title_slam",
        "code_type",
        "dual_code",
        "pipeline_flow",
        "metric_surge",
        "end_card",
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

DEVTOOLS_RE = re.compile(r"DevTools listening on ws://127\.0\.0\.1:(\d+)/")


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
    """Validate a reel storyboard JSON spec and return (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(spec, dict):
        return (["Top-level reel spec must be a JSON object."], warnings)

    brand = spec.get("brand")
    if not isinstance(brand, str) or not brand.strip():
        errors.append("brand: required non-empty header brand/series string.")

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

    fps = spec.get("fps")
    if fps is not None and (not isinstance(fps, int) or fps < 12 or fps > 120):
        errors.append("fps: must be an integer between 12 and 120.")

    scenes = spec.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        errors.append("scenes: required non-empty list of scene objects.")
        return (errors, warnings)

    total_dur = 0.0
    for idx, scene in enumerate(scenes):
        s_path = f"scenes[{idx}]"
        if not isinstance(scene, dict):
            errors.append(f"{s_path}: must be an object.")
            continue

        stype = scene.get("type")
        if stype not in SUPPORTED_SCENES:
            errors.append(
                f"{s_path}.type: unsupported scene type '{stype}' "
                f"(expected one of {', '.join(sorted(SUPPORTED_SCENES))})."
            )
            continue

        dur = scene.get("duration", 4.5)
        if not _is_number(dur) or float(dur) < 1.0 or float(dur) > 25.0:
            errors.append(f"{s_path}.duration: must be between 1.0 and 25.0 seconds.")
        else:
            total_dur += float(dur)

        if not str(scene.get("headline") or "").strip():
            errors.append(f"{s_path}.headline: required non-empty string.")

        _validate_scene(scene, stype, s_path, errors, warnings)

    if total_dur > 60.0:
        warnings.append(
            f"scenes: total duration is {total_dur:.1f}s; short-form X reels perform best at 15-40s."
        )
    if not spec.get("provenance"):
        warnings.append("provenance: omitted; add provenance citing verified repo/benchmark truth.")

    _scan_placeholders(spec, "", warnings)
    return (errors, warnings)


def _validate_scene(
    scene: dict[str, Any],
    stype: str,
    s_path: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    if stype == "code_type":
        code = scene.get("code")
        if not isinstance(code, str) or not code.strip():
            errors.append(f"{s_path}.code: required non-empty code string.")
        elif len(code.splitlines()) > 14:
            warnings.append(f"{s_path}.code: {len(code.splitlines())} lines may crowd video frame (<=12 ideal).")

    elif stype == "dual_code":
        for side in ("left", "right"):
            pane = scene.get(side)
            if not isinstance(pane, dict) or not str(pane.get("label") or "").strip() or not str(pane.get("code") or "").strip():
                errors.append(f"{s_path}.{side}: requires 'label' and non-empty 'code'.")

    elif stype == "pipeline_flow":
        steps = scene.get("steps")
        if not isinstance(steps, list) or len(steps) < 2:
            errors.append(f"{s_path}.steps: requires at least 2 pipeline step objects.")

    elif stype == "metric_surge":
        kpis = scene.get("kpis")
        bars = scene.get("bars")
        if (not isinstance(kpis, list) or not kpis) and (not isinstance(bars, list) or not bars):
            errors.append(f"{s_path}: metric_surge requires 'kpis' and/or 'bars'.")
        for i, kpi in enumerate(kpis or []):
            if not isinstance(kpi, dict) or not _is_number(kpi.get("target")) or not str(kpi.get("label") or "").strip():
                errors.append(f"{s_path}.kpis[{i}]: requires numeric 'target' and non-empty 'label'.")
        for i, bar in enumerate(bars or []):
            if not isinstance(bar, dict) or not _is_number(bar.get("value")) or not str(bar.get("label") or "").strip():
                errors.append(f"{s_path}.bars[{i}]: requires numeric 'value' and non-empty 'label'.")

    elif stype == "end_card":
        if not str(scene.get("command") or "").strip() and not scene.get("links"):
            errors.append(f"{s_path}: end_card requires 'command' or 'links'.")


def _render_static_code_lines(code: str, lang: str = "") -> str:
    tokenized = tokenize_code_lines(code, lang)
    lines_html: list[str] = []
    for idx, line_tokens in enumerate(tokenized, start=1):
        spans = []
        for tok in line_tokens:
            esc = escape_html(tok["text"])
            spans.append(f'<span class="{tok["cls"]}">{esc}</span>' if tok["cls"] else esc)
        content = "".join(spans) if spans else " "
        lines_html.append(
            f'<div class="r-line"><span class="r-ln">{idx:>2}</span>'
            f'<span class="r-lc">{content}</span></div>'
        )
    return "".join(lines_html)


def _render_scene_dom(scene: dict[str, Any], idx: int) -> tuple[str, dict[str, Any]]:
    stype = scene["type"]
    dur = float(scene.get("duration", 4.5))
    chapter = scene.get("chapter") or scene.get("kicker") or stype.replace("_", " ").upper()
    kicker = scene.get("kicker")
    kicker_tone = escape_html(scene.get("kicker_tone") or "accent")
    k_html = f'<div class="kicker tone-{kicker_tone}">{escape_html(kicker)}</div>' if kicker else ""
    sub = scene.get("subhead")
    sub_html = f'<p class="subhead anim-sub">{format_inline(sub)}</p>' if sub else ""

    meta: dict[str, Any] = {
        "index": idx,
        "type": stype,
        "duration": dur,
        "chapter": str(chapter),
    }

    if stype == "title_slam":
        pills_html = ""
        pills = scene.get("pills") or []
        if pills:
            p_items = []
            for p_idx, p in enumerate(pills):
                if isinstance(p, dict):
                    txt = escape_html(p.get("text") or p.get("label") or "")
                    tone = escape_html(p.get("tone") or "neutral")
                else:
                    txt = escape_html(p)
                    tone = "neutral"
                p_items.append(f'<span class="pill tone-{tone} anim-pill" data-pi="{p_idx}">{txt}</span>')
            pills_html = f'<div class="pill-row">{"".join(p_items)}</div>'

        dom = (
            f'<section class="scene" id="scene-{idx}">'
            f"{k_html}"
            f'<h1 class="hero-h1 anim-h1">{format_inline(scene["headline"])}</h1>'
            '<div class="hero-rule anim-rule"></div>'
            f"{sub_html}"
            f"{pills_html}"
            "</section>"
        )
        return dom, meta

    if stype == "code_type":
        lang = str(scene.get("lang") or "")
        tokenized = tokenize_code_lines(scene.get("code") or "", lang)
        meta["tokens"] = tokenized
        meta["highlight_lines"] = [int(x) for x in (scene.get("highlight_lines") or [])]
        meta["has_output"] = bool(scene.get("output"))

        label = escape_html(scene.get("window_title") or scene.get("label") or "main.fab")
        badge = escape_html(scene.get("badge") or (lang.upper() if lang else "VERIFIED"))
        out_html = (
            f'<div class="term-out anim-out">{escape_html(scene["output"])}</div>'
            if scene.get("output")
            else ""
        )
        dom = (
            f'<section class="scene" id="scene-{idx}">'
            f"{k_html}"
            f'<h2 class="scene-h2">{format_inline(scene["headline"])}</h2>'
            '<div class="code-win tone-positive">'
            '<div class="code-win-bar">'
            f'<span><span class="win-dots"><span class="win-dot d1"></span><span class="win-dot d2"></span><span class="win-dot d3"></span></span>{label}</span>'
            f'<span class="win-badge">{badge}</span>'
            "</div>"
            f'<div class="code-body" id="code-body-{idx}"></div>'
            f"{out_html}"
            "</div>"
            "</section>"
        )
        return dom, meta

    if stype == "dual_code":
        left = scene["left"]
        right = scene["right"]
        bridge = escape_html(scene.get("bridge") or "SAME AST ▸")
        left_code = _render_static_code_lines(left.get("code") or "", left.get("lang") or "")
        right_code = _render_static_code_lines(right.get("code") or "", right.get("lang") or "")
        l_badge = escape_html(left.get("tag") or left.get("lang", "").upper())
        r_badge = escape_html(right.get("tag") or right.get("lang", "").upper())
        takeaway = scene.get("takeaway")
        tk_html = f'<div class="takeaway-bar anim-tk">{format_inline(takeaway)}</div>' if takeaway else ""

        dom = (
            f'<section class="scene" id="scene-{idx}">'
            f"{k_html}"
            f'<h2 class="scene-h2">{format_inline(scene["headline"])}</h2>'
            '<div class="dual-grid">'
            '<div class="code-win anim-left">'
            f'<div class="code-win-bar"><span>{escape_html(left.get("label"))}</span><span class="win-badge">{l_badge}</span></div>'
            f'<div class="code-body" style="min-height:130px">{left_code}</div>'
            "</div>"
            f'<div class="dual-bridge anim-bridge">{bridge}</div>'
            '<div class="code-win tone-positive anim-right">'
            f'<div class="code-win-bar"><span>{escape_html(right.get("label"))}</span><span class="win-badge">{r_badge}</span></div>'
            f'<div class="code-body" style="min-height:130px">{right_code}</div>'
            "</div>"
            "</div>"
            f"{tk_html}"
            "</section>"
        )
        return dom, meta

    if stype == "pipeline_flow":
        steps = scene.get("steps") or []
        cards: list[str] = []
        for s_i, st in enumerate(steps):
            step_num = escape_html(st.get("step") or f"0{s_i + 1}")
            cards.append(
                f'<div class="pipe-card anim-pipe" data-si="{s_i}">'
                f'<div class="pipe-step">{step_num}</div>'
                f'<div class="pipe-title">{format_inline(st.get("title"))}</div>'
                f'<div class="pipe-desc">{format_inline(st.get("detail") or "")}</div>'
                "</div>"
            )
        takeaway = scene.get("takeaway")
        tk_html = f'<div class="takeaway-bar anim-tk">{format_inline(takeaway)}</div>' if takeaway else ""
        dom = (
            f'<section class="scene" id="scene-{idx}">'
            f"{k_html}"
            f'<h2 class="scene-h2">{format_inline(scene["headline"])}</h2>'
            f"{sub_html}"
            f'<div class="pipe-grid">{"".join(cards)}</div>'
            f"{tk_html}"
            "</section>"
        )
        return dom, meta

    if stype == "metric_surge":
        kpis = scene.get("kpis") or []
        bars = scene.get("bars") or []
        kpi_meta = []
        kpi_boxes = []
        for k_i, k in enumerate(kpis):
            target = float(k.get("target", 0))
            decimals = int(k.get("decimals", 0))
            prefix = str(k.get("prefix") or "")
            suffix = str(k.get("suffix") or "")
            tone = escape_html(k.get("tone") or "positive")
            kpi_meta.append({"target": target, "decimals": decimals, "prefix": prefix, "suffix": suffix})
            det = f'<div class="surge-det">{format_inline(k["detail"])}</div>' if k.get("detail") else ""
            kpi_boxes.append(
                f'<div class="surge-box anim-kpi" data-ki="{k_i}">'
                f'<div class="surge-num tone-{tone}" id="kpi-val-{idx}-{k_i}">{escape_html(prefix)}0{escape_html(suffix)}</div>'
                f'<div class="surge-lbl">{format_inline(k.get("label"))}</div>'
                f"{det}"
                "</div>"
            )
        kpi_html = f'<div class="surge-kpis">{"".join(kpi_boxes)}</div>' if kpi_boxes else ""

        max_bar = float(scene.get("max_bar") or max((float(b.get("value", 0)) for b in bars), default=1.0)) or 1.0
        bar_meta = []
        bar_rows = []
        for b_i, b in enumerate(bars):
            val = max(0.0, float(b.get("value", 0.0)))
            pct = max(0.0, min(100.0, (val / max_bar) * 100.0))
            bar_meta.append({"pct": pct})
            disp = escape_html(b.get("display") or f"{val:g}")
            tone = escape_html(b.get("tone") or "positive")
            bar_rows.append(
                '<div class="sbar-row">'
                f'<div class="sbar-head"><span>{format_inline(b.get("label"))}</span>'
                f'<span class="sbar-val anim-bval" data-bi="{b_i}">{disp}</span></div>'
                f'<div class="sbar-track"><div class="sbar-fill tone-{tone}" id="bar-fill-{idx}-{b_i}"></div></div>'
                "</div>"
            )
        bar_html = f'<div class="surge-bars">{"".join(bar_rows)}</div>' if bar_rows else ""
        meta["kpis"] = kpi_meta
        meta["bars"] = bar_meta

        dom = (
            f'<section class="scene" id="scene-{idx}">'
            f"{k_html}"
            f'<h2 class="scene-h2">{format_inline(scene["headline"])}</h2>'
            f"{kpi_html}"
            f"{bar_html}"
            "</section>"
        )
        return dom, meta

    # end_card
    cmd = str(scene.get("command") or "")
    meta["tokens"] = tokenize_code_lines(cmd, "sh") if cmd else []
    cmd_win = ""
    if cmd:
        c_label = escape_html(scene.get("command_label") or "QUICKSTART")
        cmd_win = (
            '<div class="code-win tone-positive">'
            f'<div class="code-win-bar"><span>{c_label}</span><span class="win-badge">READY</span></div>'
            f'<div class="code-body" style="min-height:92px" id="code-body-{idx}"></div>'
            "</div>"
        )
    links = scene.get("links") or []
    l_html = (
        '<div class="cta-links">'
        + "".join(
            f'<span class="cta-chip anim-pill" data-pi="{i}">{escape_html(x)}</span>'
            for i, x in enumerate(links)
        )
        + "</div>"
        if links
        else ""
    )
    dom = (
        f'<section class="scene" id="scene-{idx}">'
        f"{k_html}"
        f'<h1 class="hero-h1">{format_inline(scene["headline"])}</h1>'
        f"{sub_html}"
        f"{cmd_win}"
        f"{l_html}"
        "</section>"
    )
    return dom, meta


JS_ENGINE = r"""
(function() {
  const scenes = TIMELINE.scenes;
  const totalDuration = TIMELINE.totalDuration;
  const sceneEls = scenes.map((_, i) => document.getElementById('scene-' + i));
  const chapterEl = document.getElementById('chapter-pill');
  const progEl = document.getElementById('progress-fill');
  const timeReadout = document.getElementById('time-readout');

  function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
  function prog(p, a, b) { return b <= a ? 1 : clamp((p - a) / (b - a), 0, 1); }
  function easeOutCubic(x) { return 1 - Math.pow(1 - x, 3); }
  function easeOutQuart(x) { return 1 - Math.pow(1 - x, 4); }
  function escHtml(s) {
    return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  // Precompute cumulative character counts for typed code scenes
  scenes.forEach((sc) => {
    if (sc.tokens && sc.tokens.length) {
      let total = 0;
      sc.tokens.forEach((line) => {
        line.forEach((tok) => { total += tok.text.length; });
        total += 1; // newline beat
      });
      sc.totalChars = Math.max(1, total);
    }
  });

  function renderTypedCode(sc, charBudget, focusReady, cursorOn) {
    const container = document.getElementById('code-body-' + sc.index);
    if (!container || !sc.tokens) return;
    let rem = charBudget;
    const hlSet = new Set(sc.highlight_lines || []);
    const htmlLines = [];
    for (let li = 0; li < sc.tokens.length; li++) {
      if (rem <= 0 && li > 0) break;
      const lineTokens = sc.tokens[li];
      let lineHtml = '';
      for (let ti = 0; ti < lineTokens.length; ti++) {
        if (rem <= 0) break;
        const tok = lineTokens[ti];
        const take = Math.min(rem, tok.text.length);
        const slice = escHtml(tok.text.slice(0, take));
        lineHtml += tok.cls ? ('<span class="' + tok.cls + '">' + slice + '</span>') : slice;
        rem -= take;
      }
      const isCurrentLine = rem <= 1 && charBudget < sc.totalChars;
      if (isCurrentLine && cursorOn) {
        lineHtml += '<span class="cursor"></span>';
      }
      rem -= 1;
      const isFocus = focusReady && hlSet.has(li + 1);
      const cls = isFocus ? 'r-line is-focus' : 'r-line';
      const ln = String(li + 1).padStart(2, ' ');
      htmlLines.push('<div class="' + cls + '"><span class="r-ln">' + ln + '</span><span class="r-lc">' + (lineHtml || ' ') + '</span></div>');
    }
    container.innerHTML = htmlLines.join('');
  }

  function updateSceneContent(sc, el, tScene, dur) {
    const p = clamp(tScene / dur, 0, 1);

    if (sc.type === 'title_slam') {
      const rule = el.querySelector('.anim-rule');
      if (rule) rule.style.width = (easeOutQuart(prog(p, 0.02, 0.35)) * 46) + '%';
      const sub = el.querySelector('.anim-sub');
      if (sub) {
        const sp = easeOutCubic(prog(p, 0.06, 0.28));
        sub.style.opacity = String(0.25 + 0.75 * sp);
        sub.style.transform = 'translateY(' + ((1 - sp) * 14).toFixed(2) + 'px)';
      }
      el.querySelectorAll('.anim-pill').forEach((pill, i) => {
        const pp = easeOutCubic(prog(p, 0.14 + i * 0.09, 0.34 + i * 0.09));
        pill.style.opacity = String(pp);
        pill.style.transform = 'translateY(' + ((1 - pp) * 16).toFixed(2) + 'px) scale(' + (0.94 + 0.06 * pp).toFixed(3) + ')';
      });
    } else if (sc.type === 'code_type') {
      const typeEnd = sc.has_output ? 0.56 : 0.72;
      const tp = prog(p, 0.04, typeEnd);
      const chars = Math.floor(tp * sc.totalChars);
      const focusReady = p >= typeEnd + 0.04;
      const cursorOn = Math.floor(tScene * 3.2) % 2 === 0;
      renderTypedCode(sc, chars, focusReady, cursorOn);
      const out = el.querySelector('.anim-out');
      if (out) {
        const op = easeOutCubic(prog(p, 0.62, 0.74));
        out.style.opacity = String(op);
        out.style.transform = 'translateY(' + ((1 - op) * 12).toFixed(2) + 'px)';
      }
    } else if (sc.type === 'dual_code') {
      const lp = easeOutCubic(prog(p, 0.0, 0.20));
      const bp = easeOutCubic(prog(p, 0.18, 0.32));
      const rp = easeOutCubic(prog(p, 0.26, 0.48));
      const tkp = easeOutCubic(prog(p, 0.50, 0.66));
      const lw = el.querySelector('.anim-left');
      const bw = el.querySelector('.anim-bridge');
      const rw = el.querySelector('.anim-right');
      const tk = el.querySelector('.anim-tk');
      if (lw) { lw.style.opacity = String(lp); lw.style.transform = 'translateX(' + ((1 - lp) * -22).toFixed(2) + 'px)'; }
      if (bw) { bw.style.opacity = String(bp); bw.style.transform = 'scale(' + (0.88 + 0.12 * bp).toFixed(3) + ')'; }
      if (rw) { rw.style.opacity = String(rp); rw.style.transform = 'translateX(' + ((1 - rp) * 22).toFixed(2) + 'px)'; }
      if (tk) { tk.style.opacity = String(tkp); tk.style.transform = 'translateY(' + ((1 - tkp) * 14).toFixed(2) + 'px)'; }
    } else if (sc.type === 'pipeline_flow') {
      const cards = el.querySelectorAll('.anim-pipe');
      const n = Math.max(1, cards.length);
      cards.forEach((card, i) => {
        const start = 0.05 + i * (0.48 / n);
        const cp = easeOutCubic(prog(p, start, start + 0.18));
        card.style.opacity = String(cp);
        card.style.transform = 'translateY(' + ((1 - cp) * 20).toFixed(2) + 'px)';
        if (p >= start + 0.08) card.classList.add('is-lit');
        else card.classList.remove('is-lit');
      });
      const tk = el.querySelector('.anim-tk');
      if (tk) {
        const tkp = easeOutCubic(prog(p, 0.58, 0.74));
        tk.style.opacity = String(tkp);
        tk.style.transform = 'translateY(' + ((1 - tkp) * 12).toFixed(2) + 'px)';
      }
    } else if (sc.type === 'metric_surge') {
      (sc.kpis || []).forEach((k, i) => {
        const kp = easeOutQuart(prog(p, 0.05 + i * 0.08, 0.52 + i * 0.08));
        const val = k.target * kp;
        const numEl = document.getElementById('kpi-val-' + sc.index + '-' + i);
        if (numEl) numEl.textContent = k.prefix + val.toFixed(k.decimals) + k.suffix;
      });
      (sc.bars || []).forEach((b, i) => {
        const bp = easeOutQuart(prog(p, 0.12 + i * 0.10, 0.62 + i * 0.10));
        const fillEl = document.getElementById('bar-fill-' + sc.index + '-' + i);
        if (fillEl) fillEl.style.width = (b.pct * bp).toFixed(2) + '%';
      });
    } else if (sc.type === 'end_card') {
      if (sc.tokens && sc.tokens.length) {
        const tp = prog(p, 0.06, 0.50);
        const chars = Math.floor(tp * sc.totalChars);
        renderTypedCode(sc, chars, false, Math.floor(tScene * 3.2) % 2 === 0);
      }
      el.querySelectorAll('.anim-pill').forEach((pill, i) => {
        const pp = easeOutCubic(prog(p, 0.30 + i * 0.10, 0.52 + i * 0.10));
        pill.style.opacity = String(pp);
        pill.style.transform = 'translateY(' + ((1 - pp) * 14).toFixed(2) + 'px)';
      });
    }
  }

  window.__setTime = function(tRaw) {
    const t = clamp(tRaw, 0, totalDuration - 0.0001);
    let activeIdx = 0;
    let accum = 0;
    for (let i = 0; i < scenes.length; i++) {
      const d = scenes[i].duration;
      if (t < accum + d || i === scenes.length - 1) {
        activeIdx = i;
        break;
      }
      accum += d;
    }

    const sc = scenes[activeIdx];
    const tScene = clamp(t - accum, 0, sc.duration);
    const fadeWindow = 0.24;

    sceneEls.forEach((el, i) => {
      if (i !== activeIdx) {
        el.style.opacity = '0';
        el.style.transform = 'translateY(0px)';
        return;
      }
      let alpha = 1.0;
      let shiftY = 0.0;
      if (activeIdx > 0 && tScene < fadeWindow) {
        const e = easeOutCubic(tScene / fadeWindow);
        alpha = e;
        shiftY = (1 - e) * 18;
      } else if (activeIdx < scenes.length - 1 && sc.duration - tScene < fadeWindow) {
        const e = easeOutCubic((sc.duration - tScene) / fadeWindow);
        alpha = e;
        shiftY = (1 - e) * -12;
      }
      el.style.opacity = String(alpha);
      el.style.transform = 'translateY(' + shiftY.toFixed(2) + 'px)';
      updateSceneContent(sc, el, tScene, sc.duration);
    });

    const chNum = String(activeIdx + 1).padStart(2, '0') + ' / ' + String(scenes.length).padStart(2, '0');
    if (chapterEl) chapterEl.textContent = chNum + ' // ' + sc.chapter;
    if (progEl) progEl.style.width = ((t / totalDuration) * 100).toFixed(3) + '%';
    if (timeReadout) timeReadout.textContent = t.toFixed(1) + 's / ' + totalDuration.toFixed(1) + 's';
  };

  let playing = true;
  let captureMode = false;
  let startWall = performance.now();
  let pausedAt = 0;

  window.__enterCaptureMode = function() {
    captureMode = true;
    playing = false;
    document.documentElement.dataset.capture = '1';
    window.__setTime(0);
    return true;
  };

  function tick(now) {
    if (captureMode) return;
    if (playing) {
      const elapsed = ((now - startWall) / 1000) % totalDuration;
      pausedAt = elapsed;
      window.__setTime(elapsed);
    }
    requestAnimationFrame(tick);
  }

  const btn = document.getElementById('play-btn');
  if (btn) {
    btn.addEventListener('click', function() {
      playing = !playing;
      btn.textContent = playing ? 'PAUSE' : 'PLAY';
      if (playing) startWall = performance.now() - pausedAt * 1000;
    });
  }

  window.__setTime(0);
  requestAnimationFrame(tick);
})();
"""


def render_document(
    spec: dict[str, Any],
    *,
    theme_id: str | None = None,
    width: int = 1600,
    height: int = 900,
) -> str:
    tid = theme_id or spec.get("theme") or DEFAULT_THEME
    css = build_reel_css(tid, width, height)
    brand = escape_html(spec.get("brand") or "SHIPYARD")
    provenance = escape_html(spec.get("provenance") or "")
    stamp = escape_html(spec.get("stamp") or brand)

    scene_doms: list[str] = []
    scene_metas: list[dict[str, Any]] = []
    total_dur = 0.0
    for idx, sc in enumerate(spec.get("scenes") or []):
        dom, meta = _render_scene_dom(sc, idx)
        scene_doms.append(dom)
        scene_metas.append(meta)
        total_dur += meta["duration"]

    timeline_json = json.dumps(
        {"totalDuration": total_dur, "scenes": scene_metas},
        ensure_ascii=False,
    ).replace("</", "<\\/")

    title = escape_html(spec.get("title") or spec.get("brand") or "Reel")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width={width}, initial-scale=1" />
  <title>{title}</title>
  <style>{css}</style>
</head>
<body>
  <div class="stage">
    <header class="top-bar">
      <span class="brand-tag"><span class="brand-dot"></span>{brand}</span>
      <span class="chapter-pill" id="chapter-pill">01 / {len(scene_metas):02d}</span>
    </header>
    <main class="scene-viewport">
      {"".join(scene_doms)}
    </main>
    <footer class="bottom-bar">
      <span>{provenance}</span>
      <span>{stamp}</span>
    </footer>
    <div class="progress-rail"><div class="progress-fill" id="progress-fill"></div></div>
  </div>
  <div class="preview-controls">
    <button id="play-btn" style="background:none;border:none;color:inherit;font:inherit;cursor:pointer;font-weight:700">PAUSE</button>
    <span id="time-readout">0.0s</span>
  </div>
  <script>const TIMELINE = {timeline_json};
{JS_ENGINE}</script>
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


def export_video_and_poster(
    html_path: Path,
    *,
    total_duration: float,
    width: int,
    height: int,
    fps: int = 30,
    scale: float = 1.0,
    mp4_path: Path | None = None,
    poster_path: Path | None = None,
    poster_time: float | None = None,
) -> list[str]:
    chrome = find_chrome_binary()
    if chrome is None:
        raise RuntimeError("Headless capture requires Chrome or Chromium, which was not found.")

    ffmpeg = shutil.which("ffmpeg")
    if mp4_path is not None and ffmpeg is None:
        raise RuntimeError("MP4 encoding requires `ffmpeg` on PATH, which was not found.")

    written: list[str] = []
    with tempfile.TemporaryDirectory() as profile_dir:
        chrome_cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--mute-audio",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-timer-throttling",
            "--disable-renderer-backgrounding",
            f"--user-data-dir={profile_dir}",
            f"--window-size={width},{height}",
            "--remote-debugging-port=0",
            html_path.resolve().as_uri(),
        ]

        chrome_proc = subprocess.Popen(
            chrome_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )

        port_box: list[int] = []
        stderr_lines: list[str] = []

        def _drain_stderr() -> None:
            assert chrome_proc.stderr is not None
            for line in chrome_proc.stderr:
                stderr_lines.append(line.rstrip())
                m = DEVTOOLS_RE.search(line)
                if m and not port_box:
                    port_box.append(int(m.group(1)))

        reader = threading.Thread(target=_drain_stderr, daemon=True)
        reader.start()

        cdp: CDPClient | None = None
        try:
            deadline = time.monotonic() + 12.0
            while not port_box and time.monotonic() < deadline:
                if chrome_proc.poll() is not None:
                    break
                time.sleep(0.05)

            if not port_box:
                tail = "\n".join(stderr_lines[-8:])
                raise RuntimeError(f"Failed to obtain Chrome DevTools port.\n{tail}")

            ws_url = wait_for_page_ws_url(port_box[0], timeout=10.0)
            cdp = CDPClient(ws_url)
            cdp.call("Page.enable")
            cdp.call("Runtime.enable")
            cdp.call(
                "Emulation.setDeviceMetricsOverride",
                {
                    "width": width,
                    "height": height,
                    "deviceScaleFactor": scale,
                    "mobile": False,
                },
            )

            # Wait until DOM & window.__enterCaptureMode are ready
            ready_deadline = time.monotonic() + 10.0
            while time.monotonic() < ready_deadline:
                ev = cdp.call(
                    "Runtime.evaluate",
                    {
                        "expression": "Boolean(document.readyState === 'complete' && window.__enterCaptureMode)",
                        "returnByValue": True,
                    },
                )
                if ev.get("result", {}).get("value") is True:
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError("Timed out waiting for reel timeline script to initialize.")

            cdp.call("Runtime.evaluate", {"expression": "window.__enterCaptureMode()"})

            if poster_path is not None:
                poster_path.parent.mkdir(parents=True, exist_ok=True)
                p_t = poster_time if poster_time is not None else min(1.6, total_duration * 0.12)
                cdp.call("Runtime.evaluate", {"expression": f"window.__setTime({p_t:.6f})"})
                shot = cdp.call("Page.captureScreenshot", {"format": "png"})
                poster_path.write_bytes(base64.b64decode(shot["data"]))
                written.append(str(poster_path))

            if mp4_path is not None:
                assert ffmpeg is not None
                mp4_path.parent.mkdir(parents=True, exist_ok=True)
                total_frames = max(1, int(math.ceil(total_duration * fps)))
                ff_cmd = [
                    ffmpeg,
                    "-y",
                    "-loglevel",
                    "error",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "mjpeg",
                    "-framerate",
                    str(fps),
                    "-i",
                    "-",
                    "-vf",
                    "pad=ceil(iw/2)*2:ceil(ih/2)*2,scale=in_range=pc:out_range=tv,format=yuv420p",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    "18",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(mp4_path.resolve()),
                ]
                ff_proc = subprocess.Popen(
                    ff_cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                assert ff_proc.stdin is not None
                try:
                    for frame_idx in range(total_frames):
                        t_sec = frame_idx / float(fps)
                        cdp.call("Runtime.evaluate", {"expression": f"window.__setTime({t_sec:.6f})"})
                        shot = cdp.call(
                            "Page.captureScreenshot",
                            {"format": "jpeg", "quality": 95, "optimizeForSpeed": True},
                        )
                        ff_proc.stdin.write(base64.b64decode(shot["data"]))
                    ff_proc.stdin.close()
                    ff_stderr = ff_proc.stderr.read().decode("utf-8", errors="replace") if ff_proc.stderr else ""
                    rc = ff_proc.wait(timeout=60)
                    if rc != 0 or not mp4_path.exists():
                        raise RuntimeError(f"ffmpeg failed (exit {rc}): {ff_stderr.strip()}")
                finally:
                    if ff_proc.poll() is None:
                        ff_proc.kill()
                written.append(str(mp4_path))
        finally:
            if cdp is not None:
                cdp.close()
            chrome_proc.terminate()
            try:
                chrome_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                chrome_proc.kill()

    return written


def starter_spec() -> dict[str, Any]:
    return {
        "theme": DEFAULT_THEME,
        "aspect": "landscape",
        "fps": 30,
        "brand": "RUNTIME v2.4 // RELEASE REEL",
        "provenance": "VERIFIED BENCHMARKS // TAG v2.4.0",
        "stamp": "SHIPPED // v2.4.0",
        "scenes": [
            {
                "type": "title_slam",
                "duration": 3.5,
                "kicker": "RELEASE 2.4",
                "headline": "Zero-Copy Streaming Landed.",
                "subhead": "Sub-millisecond dispatch with zero per-frame heap allocations.",
                "pills": [
                    {"text": "1.84M msg/s", "tone": "positive"},
                    {"text": "-42% P99 Latency", "tone": "accent"},
                    {"text": "Drop-In Upgrade", "tone": "neutral"},
                ],
            },
            {
                "type": "code_type",
                "duration": 5.5,
                "kicker": "LIVE CODE",
                "headline": "Vectored slice dispatch in 3 lines",
                "window_title": "src/transport.rs",
                "lang": "rust",
                "badge": "cargo check ✓",
                "highlight_lines": [2],
                "code": "pub fn send_frame(buf: &[u8]) -> Result<(), Error> {\n    transport::write_vectored(buf)\n}",
                "output": "$ cargo bench --bench transport  =>  1,842,100 msg/s (0 allocs)",
            },
            {
                "type": "metric_surge",
                "duration": 4.5,
                "kicker": "BENCHMARK PROOF",
                "headline": "Measured on 8-core production nodes",
                "kpis": [
                    {"target": 1.84, "decimals": 2, "suffix": "M/s", "label": "Sustained throughput", "tone": "positive"},
                    {"target": 0.61, "decimals": 2, "suffix": "ms", "label": "P99 tail latency", "tone": "accent"},
                    {"target": 0, "decimals": 0, "suffix": "", "label": "Heap allocs / frame", "tone": "positive"},
                ],
                "max_bar": 2.0,
                "bars": [
                    {"label": "v2.4 Zero-Copy (&[u8])", "value": 1.84, "display": "1.84M msg/s (+69%)", "tone": "positive"},
                    {"label": "v2.3 Owned Buffer (Vec<u8>)", "value": 1.09, "display": "1.09M msg/s", "tone": "neutral"},
                ],
            },
            {
                "type": "end_card",
                "duration": 3.5,
                "kicker": "AVAILABLE NOW",
                "headline": "Upgrade to Runtime 2.4 Today.",
                "command_label": "TERMINAL",
                "command": "cargo update -p runtime --precise 2.4.0",
                "links": ["docs.example.dev/v2.4", "github.com/org/runtime"],
            },
        ],
    }


def resolve_dimensions(spec: dict[str, Any], args: argparse.Namespace) -> tuple[int, int]:
    aspect = args.aspect or spec.get("aspect") or "landscape"
    default_w, default_h, _ = ASPECT_PRESETS.get(aspect, ASPECT_PRESETS["landscape"])
    return (args.width or default_w, args.height or default_h)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Validate and render Shipyard animated short-form technical videos (MP4 + HTML + Poster)."
    )
    p.add_argument("--input", "-i", help="Path to reel JSON storyboard (or '-' for stdin).")
    p.add_argument("--output", "-o", help="Output path for interactive HTML5 preview.")
    p.add_argument("--mp4", help="Output path for H.264 yuv420p MP4 video (requires Chrome + ffmpeg).")
    p.add_argument("--poster", help="Optional PNG poster frame output path.")
    p.add_argument("--poster-time", type=float, help="Timestamp in seconds for --poster capture.")
    p.add_argument("--theme", help=f"Theme override (default '{DEFAULT_THEME}').")
    p.add_argument("--aspect", choices=sorted(ASPECT_PRESETS), help="Aspect preset override.")
    p.add_argument("--width", type=int, help="Explicit frame width in px.")
    p.add_argument("--height", type=int, help="Explicit frame height in px.")
    p.add_argument("--fps", type=int, help="Frame rate override (default from spec or 30).")
    p.add_argument("--scale", type=float, default=1.0, help="Device scale factor (default 1.0).")
    p.add_argument("--validate-only", action="store_true", help="Validate spec JSON and exit.")
    p.add_argument("--strict", action="store_true", help="Treat warnings as errors.")
    p.add_argument("--list-themes", action="store_true", help="List registered themes and aspect presets.")
    p.add_argument("--starter-spec", action="store_true", help="Print a starter reel JSON storyboard.")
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
    fps = int(args.fps or spec.get("fps") or 30)
    total_dur = sum(float(s.get("duration", 4.5)) for s in (spec.get("scenes") or []))

    if args.validate_only:
        print(
            json.dumps(
                {
                    "valid": True,
                    "theme": theme_id,
                    "scenes": len(spec.get("scenes", [])),
                    "duration_seconds": round(total_dur, 2),
                    "fps": fps,
                    "total_frames": int(math.ceil(total_dur * fps)),
                    "width": width,
                    "height": height,
                    "warnings": warnings,
                },
                indent=2,
            )
        )
        return 0

    html_doc = render_document(spec, theme_id=theme_id, width=width, height=height)

    if not args.output and not args.mp4 and not args.poster:
        sys.stdout.write(html_doc)
        return 0

    if args.output:
        html_path = Path(args.output)
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(html_doc, encoding="utf-8")
        print(f"Wrote HTML: {html_path}")
    else:
        target = Path(args.mp4 or args.poster)
        html_path = target.with_suffix(".html")
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(html_doc, encoding="utf-8")
        print(f"Wrote HTML: {html_path}")

    if args.mp4 or args.poster:
        try:
            written = export_video_and_poster(
                html_path,
                total_duration=total_dur,
                width=width,
                height=height,
                fps=fps,
                scale=args.scale,
                mp4_path=Path(args.mp4) if args.mp4 else None,
                poster_path=Path(args.poster) if args.poster else None,
                poster_time=args.poster_time,
            )
            for out in written:
                print(f"Exported: {out}")
        except RuntimeError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 3

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
