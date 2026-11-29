#!/usr/bin/env python3
"""Audit a repository's README.md for drift, broken links, and GitHub rendering hazards.

This is a read-only routing and verification helper for the readme skill. It
inspects git history since the last README touch, detects repo manifests,
workflows, and visual assets, and scans README.md for broken relative links,
dead internal #anchors, mismatched GitHub Actions badges, GitHub HTML/dark-mode
hazards, and structural metrics.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.parse
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path


KNOWN_MANIFESTS = (
    "Cargo.toml",
    "package.json",
    "pyproject.toml",
    "setup.cfg",
    "go.mod",
    "Makefile",
    "justfile",
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    ".claude-plugin/plugin.json",
    "LICENSE",
    "LICENSE.md",
    "LICENSE-MIT",
    "LICENSE-APACHE",
)

VISUAL_ASSET_DIRS = ("assets", "docs", ".github", "images", "img", "media")
VISUAL_ASSET_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".mp4", ".webm"}

BADGE_HOST_MARKERS = (
    "shields.io",
    "badgen.net",
    "codecov.io",
    "coveralls.io",
    "/badge.svg",
)

SHELL_LANGS = {"sh", "bash", "zsh", "shell"}

FENCE_OPEN_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})[ \t]*([^\s`~]*)")
ATX_HEADING_RE = re.compile(r"^[ ]{0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+[ \t]*)?$")
HTML_HEADING_RE = re.compile(r"<h([1-6])\b([^>]*)>(.*?)</h\1>", re.IGNORECASE)
HTML_ID_OR_NAME_RE = re.compile(r"""\b(?:id|name)=["']([^"']+)["']""", re.IGNORECASE)
MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\n]+)\)")
MD_LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\n]+)\)")
REF_DEF_RE = re.compile(r"^[ ]{0,3}\[([^\]]+)\]:[ \t]*<?([^\s>]+)>?")
HTML_ATTR_URL_RE = re.compile(
    r"""<(a|img|source)\b[^>]*\b(href|src|srcset)=["']([^"']+)["']""",
    re.IGNORECASE,
)
DISALLOWED_HTML_RE = re.compile(r"<(style|script|iframe|svg)\b", re.IGNORECASE)
INLINE_STYLE_RE = re.compile(r"""<[a-zA-Z][^>]*\bstyle=["']""", re.IGNORECASE)
ALERT_START_RE = re.compile(r"^[ ]{0,3}>[ \t]*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\][ \t]*$", re.IGNORECASE)
WORKFLOW_BADGE_RE = re.compile(
    r"https?://github\.com/([^/\s]+)/([^/\s]+)/actions/workflows/([^/\s?]+)/badge\.svg",
    re.IGNORECASE,
)
GITHUB_REMOTE_RE = re.compile(
    r"(?:git@github\.com:|https?://(?:www\.)?github\.com/)([^/\s]+)/([^/\s]+?)(?:\.git)?/?$"
)
INLINE_CODE_RE = re.compile(r"(`+)([^`]*?)\1")


@dataclass(frozen=True)
class Finding:
    severity: str  # "error" | "warn" | "info"
    kind: str
    line: int | None
    message: str


@dataclass(frozen=True)
class Heading:
    level: int
    text: str
    slug: str
    line: int


def run_git(repo: Path, args: list[str]) -> str | None:
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode != 0:
        return None
    return result.stdout


def resolve_repo_root(path: Path) -> Path:
    output = run_git(path, ["rev-parse", "--show-toplevel"])
    if output and output.strip():
        return Path(output.strip())
    return path.resolve()


def parse_github_slug(remote_url: str) -> str | None:
    match = GITHUB_REMOTE_RE.search(remote_url.strip())
    if not match:
        return None
    return f"{match.group(1)}/{match.group(2)}"


def detect_github_slug(repo: Path) -> str | None:
    remote = run_git(repo, ["remote", "get-url", "origin"])
    if not remote:
        return None
    return parse_github_slug(remote)


def detect_manifests(repo: Path) -> list[str]:
    return [name for name in KNOWN_MANIFESTS if (repo / name).exists()]


def detect_workflows(repo: Path) -> list[str]:
    wf_dir = repo / ".github" / "workflows"
    if not wf_dir.is_dir():
        return []
    return sorted(
        p.name for p in wf_dir.iterdir() if p.is_file() and p.suffix.lower() in {".yml", ".yaml"}
    )


def detect_visual_assets(repo: Path, limit: int = 50) -> list[str]:
    found: list[str] = []
    for folder in VISUAL_ASSET_DIRS:
        base = repo / folder
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_file() and path.suffix.lower() in VISUAL_ASSET_EXTS:
                found.append(path.relative_to(repo).as_posix())
                if len(found) >= limit:
                    return found
    return found


def collect_git_drift(repo: Path, readme_rel: str, max_commits: int) -> dict[str, object]:
    in_git = run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if not in_git or in_git.strip() != "true":
        return {
            "in_git_repo": False,
            "last_readme_commit": None,
            "commits_since_readme": 0,
            "changed_areas_since_readme": {},
            "recent_commits_since_readme": [],
            "working_tree_dirty": False,
            "dirty_file_count": 0,
        }

    status_out = run_git(repo, ["status", "--porcelain"]) or ""
    dirty_lines = [line for line in status_out.splitlines() if line.strip()]

    last_out = run_git(repo, ["log", "-1", "--format=%H%x1f%aI%x1f%s", "--", readme_rel])
    last_commit: dict[str, str] | None = None
    if last_out and last_out.strip():
        parts = last_out.strip().split("\x1f", 2)
        if len(parts) == 3:
            last_commit = {"sha": parts[0][:10], "full_sha": parts[0], "date": parts[1], "subject": parts[2]}

    if last_commit is None:
        return {
            "in_git_repo": True,
            "last_readme_commit": None,
            "commits_since_readme": 0,
            "changed_areas_since_readme": {},
            "recent_commits_since_readme": [],
            "working_tree_dirty": bool(dirty_lines),
            "dirty_file_count": len(dirty_lines),
        }

    rev_range = f"{last_commit['full_sha']}..HEAD"
    count_out = run_git(repo, ["rev-list", "--count", rev_range])
    commits_since = int(count_out.strip()) if count_out and count_out.strip().isdigit() else 0

    recent: list[dict[str, str]] = []
    areas: Counter[str] = Counter()
    if commits_since > 0:
        log_out = run_git(
            repo,
            ["log", f"--max-count={max_commits}", "--format=%h%x1f%aI%x1f%s", rev_range],
        )
        for line in (log_out or "").splitlines():
            parts = line.split("\x1f", 2)
            if len(parts) == 3:
                recent.append({"sha": parts[0], "date": parts[1][:10], "subject": parts[2]})

        files_out = run_git(repo, ["diff", "--name-only", rev_range]) or ""
        for rel in files_out.splitlines():
            rel = rel.strip()
            if not rel:
                continue
            top = rel.split("/", 1)[0] if "/" in rel else "(root)"
            areas[top] += 1

    return {
        "in_git_repo": True,
        "last_readme_commit": {
            "sha": last_commit["sha"],
            "date": last_commit["date"][:10],
            "subject": last_commit["subject"],
        },
        "commits_since_readme": commits_since,
        "changed_areas_since_readme": dict(areas.most_common(12)),
        "recent_commits_since_readme": recent,
        "working_tree_dirty": bool(dirty_lines),
        "dirty_file_count": len(dirty_lines),
    }


def github_slugify(heading_text: str) -> str:
    """Approximate GitHub's github-slugger anchor algorithm."""
    text = heading_text.strip()
    # Replace markdown links/images with their visible text
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    # Strip inline HTML tags
    text = re.sub(r"<[^>]+>", "", text)
    # Strip markdown emphasis/code ticks
    text = text.replace("`", "").replace("*", "").replace("~", "")
    text = text.lower()
    out: list[str] = []
    for ch in text:
        if ch.isalnum() or ch in {"-", "_", " "}:
            out.append("-" if ch == " " else ch)
    return "".join(out)


def strip_inline_code(line: str) -> str:
    return INLINE_CODE_RE.sub("", line)


def is_external_url(url: str) -> bool:
    lower = url.lower()
    return lower.startswith(("http://", "https://", "mailto:", "tel:", "data:", "javascript:"))


def is_badge_url(url: str) -> bool:
    lower = url.lower()
    return any(marker in lower for marker in BADGE_HOST_MARKERS)


def clean_link_target(raw_target: str) -> str:
    target = raw_target.strip()
    if target.startswith("<") and ">" in target:
        return target[1 : target.index(">")].strip()
    # Split optional Markdown link title: path "title" or path 'title'
    parts = target.split(None, 1)
    return parts[0] if parts else ""


def extract_markdown_lines(text: str) -> tuple[list[tuple[int, str]], list[tuple[int, str, list[str]]]]:
    """Split README into (non-fenced lines, fenced code blocks).

    Returns:
      - non_fenced: list of (1-based line_no, raw_line) outside fenced code blocks
      - code_blocks: list of (start_line, lang, body_lines)
    """
    non_fenced: list[tuple[int, str]] = []
    code_blocks: list[tuple[int, str, list[str]]] = []

    in_fence = False
    fence_char = ""
    fence_len = 0
    block_start = 0
    block_lang = ""
    block_lines: list[str] = []

    for idx, line in enumerate(text.splitlines(), start=1):
        if not in_fence:
            match = FENCE_OPEN_RE.match(line)
            if match:
                marker, lang = match.group(1), match.group(2)
                # Per CommonMark, info strings on backtick fences cannot contain backticks
                if marker[0] == "`" and "`" in line[match.end(1) :]:
                    non_fenced.append((idx, line))
                    continue
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                block_start = idx
                block_lang = lang.lower()
                block_lines = []
            else:
                non_fenced.append((idx, line))
        else:
            stripped = line.lstrip(" ")
            indent = len(line) - len(stripped)
            if (
                indent <= 3
                and stripped.startswith(fence_char * fence_len)
                and stripped.strip(fence_char).strip() == ""
            ):
                code_blocks.append((block_start, block_lang, block_lines))
                in_fence = False
            else:
                block_lines.append(line)

    if in_fence:
        code_blocks.append((block_start, block_lang, block_lines))

    return non_fenced, code_blocks


def audit_readme_content(
    text: str,
    readme_path: Path,
    repo_root: Path,
    github_slug: str | None,
    workflows: list[str],
) -> dict[str, object]:
    non_fenced, code_blocks = extract_markdown_lines(text)
    findings: list[Finding] = []
    headings: list[Heading] = []
    explicit_anchors: set[str] = set()
    slug_counts: Counter[str] = Counter()

    def register_slug(raw_text: str) -> str:
        base = github_slugify(raw_text)
        count = slug_counts[base]
        slug_counts[base] += 1
        return base if count == 0 else f"{base}-{count}"

    # Pass 1: collect headings, explicit HTML anchors, structure counts, and line hazards
    details_count = 0
    alert_count = 0
    table_count = 0
    in_table = False
    in_alert = False
    prev_was_alert_block = False
    in_picture = False

    # Track prose paragraph length
    prose_lines = 0
    prose_words = 0
    prose_start_line = 0
    longest_prose_lines = 0
    longest_prose_words = 0
    longest_prose_line: int | None = None

    def flush_prose() -> None:
        nonlocal prose_lines, prose_words, prose_start_line
        nonlocal longest_prose_lines, longest_prose_words, longest_prose_line
        if prose_lines > longest_prose_lines or (
            prose_lines == longest_prose_lines and prose_words > longest_prose_words
        ):
            longest_prose_lines = prose_lines
            longest_prose_words = prose_words
            longest_prose_line = prose_start_line
        if prose_words >= 110 or (prose_lines >= 8 and prose_words >= 75):
            findings.append(
                Finding(
                    severity="info",
                    kind="prose-wall",
                    line=prose_start_line,
                    message=f"Long prose paragraph ({prose_lines} lines, {prose_words} words); consider tightening or converting to bullets/table",
                )
            )
        prose_lines = 0
        prose_words = 0
        prose_start_line = 0

    raw_lines_by_no = {line_no: line for line_no, line in non_fenced}
    non_fenced_line_nos = [line_no for line_no, _ in non_fenced]

    for idx_pos, (line_no, raw_line) in enumerate(non_fenced):
        stripped = raw_line.strip()
        clean_line = strip_inline_code(raw_line)

        # Track <picture> blocks for dark-mode image awareness
        if re.search(r"<picture\b", clean_line, re.IGNORECASE):
            in_picture = True
        if re.search(r"</picture>", clean_line, re.IGNORECASE):
            in_picture = False

        # Explicit HTML id/name anchors
        for anchor_match in HTML_ID_OR_NAME_RE.finditer(clean_line):
            explicit_anchors.add(anchor_match.group(1).lower())

        # Headings (ATX)
        atx = ATX_HEADING_RE.match(raw_line)
        if atx:
            flush_prose()
            level = len(atx.group(1))
            heading_text = atx.group(2).strip()
            slug = register_slug(heading_text)
            headings.append(Heading(level=level, text=heading_text, slug=slug, line=line_no))
            in_table = False
            in_alert = False
            prev_was_alert_block = False
            continue

        # HTML headings (<h1..h6>)
        for h_match in HTML_HEADING_RE.finditer(clean_line):
            level = int(h_match.group(1))
            inner = re.sub(r"<[^>]+>", "", h_match.group(3)).strip()
            if inner:
                slug = register_slug(inner)
                headings.append(Heading(level=level, text=inner, slug=slug, line=line_no))

        # <details> count and missing blank line after </summary>
        if re.search(r"<details\b", clean_line, re.IGNORECASE):
            details_count += 1
        if re.search(r"</summary>", clean_line, re.IGNORECASE):
            # Look at the immediate next line in the file
            next_line_no = line_no + 1
            if next_line_no in raw_lines_by_no:
                next_text = raw_lines_by_no[next_line_no].strip()
                if next_text and not next_text.lower().startswith("</details>"):
                    findings.append(
                        Finding(
                            severity="warn",
                            kind="details-spacing",
                            line=line_no,
                            message="Missing blank line after </summary>; GitHub may render nested Markdown as raw text",
                        )
                    )

        # GitHub Alerts and consecutive alert stacking
        if ALERT_START_RE.match(raw_line):
            flush_prose()
            alert_count += 1
            if prev_was_alert_block:
                findings.append(
                    Finding(
                        severity="warn",
                        kind="stacked-alerts",
                        line=line_no,
                        message="Consecutive GitHub Alerts stacked back-to-back; separate or consolidate",
                    )
                )
            in_alert = True
            prev_was_alert_block = True
            continue
        if in_alert:
            if stripped.startswith(">"):
                continue
            in_alert = False
            if stripped == "":
                # Keep prev_was_alert_block true across blank lines only
                continue
            prev_was_alert_block = False
        elif stripped != "":
            prev_was_alert_block = False

        # Disallowed HTML and inline styles
        for bad_tag in DISALLOWED_HTML_RE.finditer(clean_line):
            findings.append(
                Finding(
                    severity="warn",
                    kind="stripped-html",
                    line=line_no,
                    message=f"GitHub strips <{bad_tag.group(1).lower()}> tags in rendered READMEs",
                )
            )
        if INLINE_STYLE_RE.search(clean_line):
            findings.append(
                Finding(
                    severity="warn",
                    kind="inline-style",
                    line=line_no,
                    message="GitHub strips inline style=\"...\" attributes in rendered READMEs",
                )
            )

        # Tables
        if stripped.startswith("|") and stripped.endswith("|") and "|" in stripped[1:-1]:
            flush_prose()
            if not in_table:
                table_count += 1
                in_table = True
            continue
        in_table = False

        # Prose paragraph tracking (skip structural lines)
        is_non_prose = (
            stripped == ""
            or stripped.startswith(("-", "*", "+", ">", "<", "[![", "![", "---", "***", "___"))
            or re.match(r"^\d+\.\s", stripped) is not None
            or REF_DEF_RE.match(raw_line) is not None
        )
        if is_non_prose:
            flush_prose()
        else:
            if prose_lines == 0:
                prose_start_line = line_no
            prose_lines += 1
            prose_words += len(stripped.split())

        # Reset prose if the next non-fenced line jumped over a fenced code block
        if idx_pos + 1 < len(non_fenced_line_nos) and non_fenced_line_nos[idx_pos + 1] != line_no + 1:
            flush_prose()

    flush_prose()

    # Pass 2: validate links, internal anchors, badges, and bare images
    valid_anchors = {h.slug for h in headings} | explicit_anchors
    badge_count = 0
    workflows_set = set(workflows)

    def check_target(target: str, line_no: int, is_image: bool, inside_picture: bool) -> None:
        nonlocal badge_count
        if not target:
            return
        if is_image and is_badge_url(target):
            badge_count += 1
            wf_match = WORKFLOW_BADGE_RE.search(target)
            if wf_match:
                badge_owner, badge_repo, wf_file = wf_match.groups()
                badge_slug = f"{badge_owner}/{badge_repo}"
                if github_slug and badge_slug.lower() != github_slug.lower():
                    findings.append(
                        Finding(
                            severity="error",
                            kind="badge-repo-mismatch",
                            line=line_no,
                            message=f"Workflow badge points to {badge_slug}, but origin remote is {github_slug}",
                        )
                    )
                if wf_file not in workflows_set:
                    findings.append(
                        Finding(
                            severity="error",
                            kind="missing-workflow-badge",
                            line=line_no,
                            message=f"Workflow badge references .github/workflows/{wf_file}, which does not exist",
                        )
                    )
            return

        if is_external_url(target):
            return

        # Internal anchor only
        if target.startswith("#"):
            anchor = urllib.parse.unquote(target[1:]).lower()
            if anchor and anchor not in valid_anchors:
                findings.append(
                    Finding(
                        severity="error",
                        kind="broken-anchor",
                        line=line_no,
                        message=f"Internal anchor #{anchor} does not match any heading in {readme_path.name}",
                    )
                )
            return

        # Relative path (possibly with #anchor or ?query)
        path_part, _, frag_part = target.partition("#")
        path_part = path_part.partition("?")[0]
        decoded_path = urllib.parse.unquote(path_part)
        if not decoded_path:
            return

        resolved = (readme_path.parent / decoded_path).resolve()
        if not resolved.exists():
            findings.append(
                Finding(
                    severity="error",
                    kind="broken-link",
                    line=line_no,
                    message=f"Relative target '{decoded_path}' does not exist",
                )
            )
            return

        # If link explicitly targets this README with an anchor, verify the anchor
        if frag_part and resolved == readme_path.resolve():
            anchor = urllib.parse.unquote(frag_part).lower()
            if anchor not in valid_anchors:
                findings.append(
                    Finding(
                        severity="error",
                        kind="broken-anchor",
                        line=line_no,
                        message=f"Anchor #{anchor} does not match any heading in {readme_path.name}",
                    )
                )

        # Dark-mode hint for local non-badge SVG/PNG outside <picture> without theme hash
        if is_image and not inside_picture:
            suffix = Path(decoded_path).suffix.lower()
            frag_lower = frag_part.lower()
            if suffix in {".svg", ".png"} and frag_lower not in {"gh-dark-mode-only", "gh-light-mode-only"}:
                findings.append(
                    Finding(
                        severity="info",
                        kind="dark-mode-image",
                        line=line_no,
                        message=f"Local image '{decoded_path}' is not wrapped in <picture> dark/light switching; verify contrast in both GitHub themes",
                    )
                )

    in_picture = False
    for line_no, raw_line in non_fenced:
        clean_line = strip_inline_code(raw_line)
        if re.search(r"<picture\b", clean_line, re.IGNORECASE):
            in_picture = True

        for img_match in MD_IMAGE_RE.finditer(clean_line):
            target = clean_link_target(img_match.group(2))
            check_target(target, line_no, is_image=True, inside_picture=in_picture)

        # Replace inline image syntax before scanning links so [![alt](img)](href)
        # checks both the inner badge/image and the outer link target cleanly.
        line_without_images = MD_IMAGE_RE.sub("IMG", clean_line)
        for match in MD_LINK_RE.finditer(line_without_images):
            target = clean_link_target(match.group(2))
            check_target(target, line_no, is_image=False, inside_picture=in_picture)

        ref_match = REF_DEF_RE.match(clean_line)
        if ref_match:
            check_target(ref_match.group(2), line_no, is_image=False, inside_picture=in_picture)

        for html_match in HTML_ATTR_URL_RE.finditer(clean_line):
            tag = html_match.group(1).lower()
            attr = html_match.group(2).lower()
            value = html_match.group(3).strip()
            if attr == "srcset":
                # srcset can be "path 1x, path2 2x"
                for candidate in value.split(","):
                    url = candidate.strip().split()[0] if candidate.strip() else ""
                    check_target(url, line_no, is_image=True, inside_picture=in_picture)
            else:
                check_target(value, line_no, is_image=(tag == "img"), inside_picture=in_picture)

        if re.search(r"</picture>", clean_line, re.IGNORECASE):
            in_picture = False

    # Pass 3: inspect fenced code blocks
    mermaid_blocks = 0
    prompt_shell_blocks = 0
    for start_line, lang, body_lines in code_blocks:
        if lang == "mermaid":
            mermaid_blocks += 1
        elif lang in SHELL_LANGS:
            if any(re.match(r"^\s*\$\s+\S", bl) for bl in body_lines):
                prompt_shell_blocks += 1
                findings.append(
                    Finding(
                        severity="info",
                        kind="copy-hostile-prompt",
                        line=start_line,
                        message=f"Shell block ({lang}) starts command lines with '$ '; omit prompt so GitHub's copy button works cleanly",
                    )
                )

    if badge_count > 6:
        findings.append(
            Finding(
                severity="warn",
                kind="badge-clutter",
                line=None,
                message=f"Found {badge_count} badges (recommended max: 4-6 high-signal live badges)",
            )
        )

    lines = text.splitlines()
    return {
        "metrics": {
            "lines": len(lines),
            "words": len(text.split()),
            "headings": len(headings),
            "code_blocks": len(code_blocks),
            "mermaid_diagrams": mermaid_blocks,
            "details_blocks": details_count,
            "github_alerts": alert_count,
            "tables": table_count,
            "badges": badge_count,
            "longest_prose_paragraph": {
                "lines": longest_prose_lines,
                "words": longest_prose_words,
                "line": longest_prose_line,
            },
        },
        "outline": [asdict(h) for h in headings],
        "findings": [asdict(f) for f in findings],
    }


def build_report(repo_arg: Path, readme_arg: str, max_commits: int) -> dict[str, object]:
    repo = resolve_repo_root(repo_arg)
    readme_path = (repo / readme_arg).resolve()
    try:
        readme_rel = readme_path.relative_to(repo).as_posix()
    except ValueError:
        readme_rel = readme_arg

    github_slug = detect_github_slug(repo)
    manifests = detect_manifests(repo)
    workflows = detect_workflows(repo)
    visual_assets = detect_visual_assets(repo)
    drift = collect_git_drift(repo, readme_rel, max_commits=max_commits)

    report: dict[str, object] = {
        "schema_version": 1,
        "repo": str(repo),
        "readme": readme_rel,
        "readme_exists": readme_path.is_file(),
        "github_slug": github_slug,
        "manifests": manifests,
        "workflows": workflows,
        "visual_assets": visual_assets,
        "drift": drift,
    }

    if readme_path.is_file():
        text = readme_path.read_text(encoding="utf-8", errors="replace")
        report.update(
            audit_readme_content(
                text=text,
                readme_path=readme_path,
                repo_root=repo,
                github_slug=github_slug,
                workflows=workflows,
            )
        )
    else:
        report["metrics"] = None
        report["outline"] = []
        report["findings"] = [
            asdict(
                Finding(
                    severity="info",
                    kind="missing-readme",
                    line=None,
                    message=f"{readme_rel} does not exist yet (use Bootstrap mode)",
                )
            )
        ]

    return report


def print_report(report: dict[str, object]) -> None:
    print(f"Repository: {report['repo']}")
    if report["github_slug"]:
        print(f"GitHub:     {report['github_slug']}")
    print(f"README:     {report['readme']} ({'present' if report['readme_exists'] else 'missing'})")
    print(f"Manifests:  {', '.join(report['manifests']) or '(none detected)'}")
    print(f"Workflows:  {', '.join(report['workflows']) or '(none)'}")
    assets = report["visual_assets"]
    print(f"Assets:     {len(assets)} visual file(s)" + (f" ({', '.join(assets[:5])}{'...' if len(assets) > 5 else ''})" if assets else ""))

    drift = report["drift"]
    print("\n--- Git Drift ---")
    if not drift["in_git_repo"]:
        print("Not a git repository.")
    elif drift["last_readme_commit"] is None:
        print("README has no git commit history yet.")
    else:
        last = drift["last_readme_commit"]
        print(f"Last README commit: {last['sha']} ({last['date']}) {last['subject']}")
        print(f"Commits since:      {drift['commits_since_readme']}")
        if drift["changed_areas_since_readme"]:
            areas = ", ".join(f"{k} ({v})" for k, v in drift["changed_areas_since_readme"].items())
            print(f"Changed areas:      {areas}")
        if drift["recent_commits_since_readme"]:
            print("Recent commits:")
            for item in drift["recent_commits_since_readme"][:10]:
                print(f"  {item['sha']}  {item['date']}  {item['subject']}")
    if drift["working_tree_dirty"]:
        print(f"Working tree:       dirty ({drift['dirty_file_count']} path(s))")

    metrics = report.get("metrics")
    if metrics:
        print("\n--- Structure ---")
        print(
            f"Lines: {metrics['lines']} | Words: {metrics['words']} | "
            f"Headings: {metrics['headings']} | Code blocks: {metrics['code_blocks']}"
        )
        print(
            f"Mermaid: {metrics['mermaid_diagrams']} | <details>: {metrics['details_blocks']} | "
            f"Alerts: {metrics['github_alerts']} | Tables: {metrics['tables']} | Badges: {metrics['badges']}"
        )
        lp = metrics["longest_prose_paragraph"]
        if lp["lines"]:
            print(f"Longest prose block: {lp['lines']} lines ({lp['words']} words) at line {lp['line']}")

    findings = report.get("findings", [])
    print(f"\n--- Findings ({len(findings)}) ---")
    if not findings:
        print("No issues detected.")
        return
    for item in findings:
        loc = f"L{item['line']}" if item["line"] is not None else "-"
        print(f"[{item['severity'].upper():<5}] {loc:<5} ({item['kind']}) {item['message']}")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="Repository path to inspect; default: current directory")
    parser.add_argument("--readme", default="README.md", help="README path relative to repo root; default: README.md")
    parser.add_argument("--max-commits", type=int, default=20, help="Maximum commits since last README edit to list")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON instead of a text report")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any error-severity finding is present",
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    target = Path(args.repo)
    if not target.exists():
        print(f"error: repository path does not exist: {target}", file=sys.stderr)
        return 2

    report = build_report(target, args.readme, max_commits=args.max_commits)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print_report(report)

    if args.strict and any(f["severity"] == "error" for f in report.get("findings", [])):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
