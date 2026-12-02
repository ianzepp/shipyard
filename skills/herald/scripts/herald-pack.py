#!/usr/bin/env python3
"""Deterministic git/workspace release intake and multi-channel media pack builder.

Subcommands:
- `intake`: inspect one or more git repositories (tags, commit ranges, PR refs,
  conventional categories, version manifests) and emit verified JSON ground truth.
- `build`: validate and render a complete release pack directory (`broadsheet.json`,
  `carousel.json`, `reel.json`) through Shipyard's `reporting`, `carousel`, and
  `reel` renderers in one reproducible pass, emitting `manifest.json`.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILLS_ROOT = SCRIPT_DIR.parents[1]

REPORT_SCRIPT = SKILLS_ROOT / "reporting" / "scripts" / "render-report.py"
CAROUSEL_SCRIPT = SKILLS_ROOT / "carousel" / "scripts" / "render-carousel.py"
REEL_SCRIPT = SKILLS_ROOT / "reel" / "scripts" / "render-reel.py"

CONV_RE = re.compile(r"^(?P<kind>[a-zA-Z]+)(?:\((?P<scope>[^)]+)\))?(?P<breaking>!)?:\s*(?P<rest>.+)$")
PR_REF_RE = re.compile(r"\(#(\d+)\)")


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return ""
    return res.stdout.strip()


def _detect_manifest_version(repo: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    cargo = repo / "Cargo.toml"
    if cargo.is_file():
        txt = cargo.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'(?m)^version\s*=\s*"([^"]+)"', txt)
        if m:
            found["Cargo.toml"] = m.group(1)

    pkg = repo / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
            if isinstance(data.get("version"), str):
                found["package.json"] = data["version"]
        except json.JSONDecodeError:
            pass

    pyproj = repo / "pyproject.toml"
    if pyproj.is_file():
        txt = pyproj.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'(?m)^version\s*=\s*"([^"]+)"', txt)
        if m:
            found["pyproject.toml"] = m.group(1)

    return found


def inspect_repo(
    repo: Path,
    *,
    from_ref: str | None = None,
    to_ref: str = "HEAD",
    max_commits: int = 80,
) -> dict[str, Any]:
    repo = repo.resolve()
    if not (repo / ".git").exists():
        raise ValueError(f"{repo} is not a git repository (no .git found).")

    tags_raw = _git(repo, "tag", "--sort=-creatordate")
    tags = [t for t in tags_raw.splitlines() if t.strip()]

    resolved_from = from_ref
    resolved_to = to_ref
    if resolved_from is None:
        if len(tags) >= 1 and resolved_to == "HEAD":
            head_sha = _git(repo, "rev-parse", "HEAD")
            tag0_sha = _git(repo, "rev-list", "-n", "1", tags[0])
            if head_sha and head_sha != tag0_sha:
                resolved_from = tags[0]
            elif len(tags) >= 2:
                resolved_from = tags[1]
                resolved_to = tags[0]
        elif len(tags) >= 2:
            resolved_from = tags[1]

    rev_spec = f"{resolved_from}..{resolved_to}" if resolved_from else resolved_to
    log_args = ["log", f"-n{max_commits}", "--pretty=format:%h%x09%ad%x09%s", "--date=short", rev_spec]
    raw_log = _git(repo, *log_args)

    total_count_str = _git(repo, "rev-list", "--count", rev_spec) if resolved_from else ""
    total_commits = int(total_count_str) if total_count_str.isdigit() else 0

    categories: dict[str, int] = {}
    commits: list[dict[str, Any]] = []
    for line in raw_log.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        sha, date_str, subj = parts
        m = CONV_RE.match(subj)
        kind = m.group("kind").lower() if m else "other"
        scope = m.group("scope") if m and m.group("scope") else ""
        breaking = bool(m and m.group("breaking"))
        categories[kind] = categories.get(kind, 0) + 1
        prs = PR_REF_RE.findall(subj)
        commits.append(
            {
                "sha": sha,
                "date": date_str,
                "subject": subj,
                "kind": kind,
                "scope": scope,
                "breaking": breaking,
                "prs": [f"#{p}" for p in prs],
            }
        )

    if not total_commits:
        total_commits = len(commits)

    return {
        "name": repo.name,
        "path": str(repo),
        "head_sha": _git(repo, "rev-parse", "--short", resolved_to),
        "range": rev_spec,
        "from_ref": resolved_from,
        "to_ref": resolved_to,
        "recent_tags": tags[:8],
        "manifest_versions": _detect_manifest_version(repo),
        "total_commits_in_range": total_commits,
        "category_counts": categories,
        "sample_commits": commits,
    }


def run_intake(args: argparse.Namespace) -> int:
    repos = [Path(args.repo)] + [Path(p) for p in (args.extra_repo or [])]
    results: list[dict[str, Any]] = []
    for r in repos:
        try:
            results.append(
                inspect_repo(
                    r,
                    from_ref=args.from_ref,
                    to_ref=args.to_ref,
                    max_commits=args.max_commits,
                )
            )
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    payload = {
        "repositories": results,
        "total_commits": sum(r["total_commits_in_range"] for r in results),
    }
    text = json.dumps(payload, indent=2)
    if args.output:
        out_p = Path(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(text, encoding="utf-8")
        print(f"Wrote intake: {out_p}")
    else:
        print(text)
    return 0


def _locate_spec(pack_dir: Path, name: str) -> Path | None:
    for candidate in (pack_dir / "specs" / name, pack_dir / name):
        if candidate.is_file():
            return candidate
    return None


def _run_renderer(cmd: list[str], label: str) -> tuple[bool, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip()
        return False, f"{label} failed (exit {proc.returncode}): {err}"
    return True, proc.stdout.strip()


def run_build(args: argparse.Namespace) -> int:
    pack_dir = Path(args.pack).resolve()
    if not pack_dir.is_dir():
        print(f"ERROR: pack directory does not exist: {pack_dir}", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir).resolve() if args.out_dir else pack_dir / "dist"
    out_dir.mkdir(parents=True, exist_ok=True)

    broadsheet_spec = _locate_spec(pack_dir, "broadsheet.json")
    carousel_spec = _locate_spec(pack_dir, "carousel.json")
    reel_spec = _locate_spec(pack_dir, "reel.json")

    if not any((broadsheet_spec, carousel_spec, reel_spec)):
        print(
            f"ERROR: no spec files (broadsheet.json, carousel.json, reel.json) found in {pack_dir} or {pack_dir / 'specs'}.",
            file=sys.stderr,
        )
        return 2

    manifest: dict[str, Any] = {
        "pack_dir": str(pack_dir),
        "dist_dir": str(out_dir),
        "theme_override": args.theme,
        "artifacts": {},
    }

    if broadsheet_spec is not None:
        cmd = [
            sys.executable,
            str(REPORT_SCRIPT),
            "--input",
            str(broadsheet_spec),
            "--output",
            str(out_dir / "broadsheet.html"),
        ]
        if args.theme:
            cmd.extend(["--theme", args.theme])
        if args.strict:
            cmd.append("--strict")
        if not args.html_only:
            cmd.extend(
                [
                    "--png",
                    str(out_dir / "broadsheet.png"),
                    "--pdf",
                    str(out_dir / "broadsheet.pdf"),
                ]
            )
        ok, msg = _run_renderer(cmd, "reporting (broadsheet)")
        if not ok:
            print(f"ERROR: {msg}", file=sys.stderr)
            return 1
        print(msg)
        manifest["artifacts"]["broadsheet"] = {
            "spec": str(broadsheet_spec),
            "html": str(out_dir / "broadsheet.html"),
            "png": None if args.html_only else str(out_dir / "broadsheet.png"),
            "pdf": None if args.html_only else str(out_dir / "broadsheet.pdf"),
        }

    if carousel_spec is not None:
        slides_dir = out_dir / "slides"
        cmd = [
            sys.executable,
            str(CAROUSEL_SCRIPT),
            "--input",
            str(carousel_spec),
            "--output",
            str(out_dir / "linkedin-carousel.html"),
        ]
        if args.theme:
            cmd.extend(["--theme", args.theme])
        if args.strict:
            cmd.append("--strict")
        if not args.html_only:
            cmd.extend(
                [
                    "--pdf",
                    str(out_dir / "linkedin-carousel.pdf"),
                    "--png-dir",
                    str(slides_dir),
                ]
            )
        ok, msg = _run_renderer(cmd, "carousel (LinkedIn slides)")
        if not ok:
            print(f"ERROR: {msg}", file=sys.stderr)
            return 1
        print(msg)
        slide_pngs = sorted(str(p) for p in slides_dir.glob("slide-*.png")) if slides_dir.is_dir() else []
        manifest["artifacts"]["carousel"] = {
            "spec": str(carousel_spec),
            "html": str(out_dir / "linkedin-carousel.html"),
            "pdf": None if args.html_only else str(out_dir / "linkedin-carousel.pdf"),
            "slides": slide_pngs,
        }

    if reel_spec is not None:
        cmd = [
            sys.executable,
            str(REEL_SCRIPT),
            "--input",
            str(reel_spec),
            "--output",
            str(out_dir / "x-reel.html"),
        ]
        if args.theme:
            cmd.extend(["--theme", args.theme])
        if args.strict:
            cmd.append("--strict")
        if not args.html_only:
            cmd.extend(
                [
                    "--mp4",
                    str(out_dir / "x-reel.mp4"),
                    "--poster",
                    str(out_dir / "x-reel-poster.png"),
                ]
            )
        ok, msg = _run_renderer(cmd, "reel (X video)")
        if not ok:
            print(f"ERROR: {msg}", file=sys.stderr)
            return 1
        print(msg)
        manifest["artifacts"]["reel"] = {
            "spec": str(reel_spec),
            "html": str(out_dir / "x-reel.html"),
            "mp4": None if args.html_only else str(out_dir / "x-reel.mp4"),
            "poster": None if args.html_only else str(out_dir / "x-reel-poster.png"),
        }

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote manifest: {manifest_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Shipyard Herald: release intake & multi-channel launch media pack builder."
    )
    sub = p.add_subparsers(dest="subcommand", required=True)

    p_in = sub.add_parser("intake", help="Extract git tags, commit receipts, and version truth.")
    p_in.add_argument("--repo", required=True, help="Primary git repository path.")
    p_in.add_argument("--extra-repo", action="append", help="Additional companion git repo path (repeatable).")
    p_in.add_argument("--from-ref", help="Baseline git tag/ref (auto-detected from latest tags when omitted).")
    p_in.add_argument("--to-ref", default="HEAD", help="Target git tag/ref (default HEAD).")
    p_in.add_argument("--max-commits", type=int, default=80, help="Max sample commits per repo.")
    p_in.add_argument("--output", "-o", help="Optional JSON file path for intake output.")

    p_b = sub.add_parser("build", help="Validate and render broadsheet, carousel, and reel specs in one pass.")
    p_b.add_argument("--pack", required=True, help="Pack directory containing broadsheet.json, carousel.json, reel.json (or specs/).")
    p_b.add_argument("--out-dir", help="Output directory (defaults to <pack>/dist).")
    p_b.add_argument("--theme", help="Optional Shipyard theme override applied across all 3 channels.")
    p_b.add_argument("--html-only", action="store_true", help="Validate and render HTML without headless Chrome/ffmpeg exports.")
    p_b.add_argument("--strict", action="store_true", help="Enforce zero warnings across all specs.")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.subcommand == "intake":
        return run_intake(args)
    return run_build(args)


if __name__ == "__main__":
    raise SystemExit(main())
