#!/usr/bin/env python3
"""Audit git diffs for surgical purity: flag formatter churn, whitespace-only
hunks, unexpected net line-count expansion, and collateral edits outside a
target/replacement contract.

Dependency-free Python 3 helper for the Shipyard `surgery` skill.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Hunk:
    removed: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)
    header: str = ""


@dataclass
class FileAudit:
    path: str
    added_lines: int = 0
    removed_lines: int = 0
    hunks: int = 0
    whitespace_only_hunks: int = 0
    unmatched_hunks: int = 0
    unmatched_samples: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    @property
    def net_delta(self) -> int:
        return self.added_lines - self.removed_lines


def run_git_diff(repo: Path, base: str | None, staged: bool, paths: list[str]) -> str:
    cmd = ["git", "-C", str(repo), "diff", "--unified=0", "--no-color", "--no-ext-diff"]
    if staged:
        cmd.append("--cached")
    elif base:
        cmd.append(base)
    if paths:
        cmd.append("--")
        cmd.extend(paths)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"git diff failed (exit {proc.returncode}):\n{proc.stderr.strip()}")
    return proc.stdout


def parse_diff(diff_text: str) -> dict[str, list[Hunk]]:
    files: dict[str, list[Hunk]] = {}
    current_path: str | None = None
    current_hunk: Hunk | None = None

    for raw in diff_text.splitlines():
        if raw.startswith("diff --git "):
            current_hunk = None
            current_path = None
            continue
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            if target == "/dev/null":
                current_path = None
            else:
                if target.startswith("b/"):
                    target = target[2:]
                # Strip surrounding quotes git emits for non-ASCII paths.
                if len(target) >= 2 and target[0] == '"' and target[-1] == '"':
                    target = target[1:-1]
                current_path = target
                files.setdefault(current_path, [])
            continue
        if raw.startswith("--- ") or raw.startswith("index ") or raw.startswith("Binary files "):
            continue
        if raw.startswith("@@ "):
            if current_path is not None:
                current_hunk = Hunk(header=raw)
                files[current_path].append(current_hunk)
            continue
        if current_hunk is None:
            continue
        if raw.startswith("-") and not raw.startswith("---"):
            current_hunk.removed.append(raw[1:])
        elif raw.startswith("+") and not raw.startswith("+++"):
            current_hunk.added.append(raw[1:])

    return files


def is_whitespace_only(hunk: Hunk) -> bool:
    if not hunk.removed and not hunk.added:
        return False
    rem_norm = "".join("".join(line.split()) for line in hunk.removed)
    add_norm = "".join("".join(line.split()) for line in hunk.added)
    return rem_norm == add_norm


def has_embedded_whitespace_line_churn(hunk: Hunk) -> bool:
    if len(hunk.removed) != len(hunk.added) or len(hunk.removed) <= 1:
        return False
    return any(
        r != a and "".join(r.split()) == "".join(a.split())
        for r, a in zip(hunk.removed, hunk.added)
    )


def hunk_matches_contract(
    hunk: Hunk,
    expect_removed: re.Pattern[str] | None,
    expect_added: re.Pattern[str] | None,
) -> bool:
    if expect_removed is None and expect_added is None:
        return True
    rem_hit = expect_removed is not None and any(expect_removed.search(line) for line in hunk.removed)
    add_hit = expect_added is not None and any(expect_added.search(line) for line in hunk.added)
    return rem_hit or add_hit


def matches_any_glob(path: str, globs: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, g) for g in globs)


def audit_diff(
    diff_text: str,
    *,
    expect_removed: re.Pattern[str] | None,
    expect_added: re.Pattern[str] | None,
    max_net_delta: int | None,
    exclude_globs: list[str],
) -> list[FileAudit]:
    parsed = parse_diff(diff_text)
    results: list[FileAudit] = []

    for path in sorted(parsed):
        if matches_any_glob(path, exclude_globs):
            continue
        hunks = parsed[path]
        audit = FileAudit(path=path, hunks=len(hunks))
        for hunk in hunks:
            audit.removed_lines += len(hunk.removed)
            audit.added_lines += len(hunk.added)
            if is_whitespace_only(hunk) or has_embedded_whitespace_line_churn(hunk):
                audit.whitespace_only_hunks += 1
            elif not hunk_matches_contract(hunk, expect_removed, expect_added):
                audit.unmatched_hunks += 1
                if len(audit.unmatched_samples) < 3:
                    sample = hunk.removed[0] if hunk.removed else (hunk.added[0] if hunk.added else hunk.header)
                    audit.unmatched_samples.append(f"{hunk.header} :: {sample[:100]}")

        if audit.whitespace_only_hunks > 0:
            audit.flags.append(f"whitespace_only_hunks={audit.whitespace_only_hunks}")
        if max_net_delta is not None and abs(audit.net_delta) > max_net_delta:
            audit.flags.append(f"net_delta={audit.net_delta:+d} (limit ±{max_net_delta})")
        if audit.unmatched_hunks > 0:
            audit.flags.append(f"unmatched_hunks={audit.unmatched_hunks}")
        results.append(audit)

    return results


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Audit surgical diffs for formatter churn, whitespace-only hunks, and collateral edits."
    )
    p.add_argument("--repo", default=".", help="Repository root (default: .)")
    p.add_argument("--base", default=None, help="Git ref/range to diff against (default: working tree vs HEAD/index)")
    p.add_argument("--staged", action="store_true", help="Inspect staged changes (--cached)")
    p.add_argument("--path", action="append", default=[], help="Restrict diff to path/glob (repeatable)")
    p.add_argument("--exclude", action="append", default=[], help="Exclude file path matching glob (repeatable)")
    p.add_argument("--expect-removed", default=None, help="Regex expected in removed lines of surgical hunks")
    p.add_argument("--expect-added", default=None, help="Regex expected in added lines of surgical hunks")
    p.add_argument(
        "--max-net-delta",
        type=int,
        default=None,
        help="Flag files where |added - removed| exceeds N (e.g. 0 for pure in-place token swaps)",
    )
    p.add_argument("--json", action="store_true", help="Emit JSON report")
    p.add_argument("--strict", action="store_true", help="Exit 1 if any file has purity flags")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.staged and args.base:
        raise SystemExit("--staged and --base are mutually exclusive")

    expect_removed = re.compile(args.expect_removed) if args.expect_removed else None
    expect_added = re.compile(args.expect_added) if args.expect_added else None

    diff_text = run_git_diff(Path(args.repo), args.base, args.staged, args.path)
    audits = audit_diff(
        diff_text,
        expect_removed=expect_removed,
        expect_added=expect_added,
        max_net_delta=args.max_net_delta,
        exclude_globs=args.exclude,
    )

    flagged = [a for a in audits if a.flags]
    total_added = sum(a.added_lines for a in audits)
    total_removed = sum(a.removed_lines for a in audits)
    total_ws = sum(a.whitespace_only_hunks for a in audits)
    total_unmatched = sum(a.unmatched_hunks for a in audits)

    if args.json:
        payload = {
            "files_audited": len(audits),
            "files_flagged": len(flagged),
            "added_lines": total_added,
            "removed_lines": total_removed,
            "net_delta": total_added - total_removed,
            "whitespace_only_hunks": total_ws,
            "unmatched_hunks": total_unmatched,
            "flagged": [
                {
                    "path": a.path,
                    "added_lines": a.added_lines,
                    "removed_lines": a.removed_lines,
                    "net_delta": a.net_delta,
                    "hunks": a.hunks,
                    "whitespace_only_hunks": a.whitespace_only_hunks,
                    "unmatched_hunks": a.unmatched_hunks,
                    "flags": a.flags,
                    "unmatched_samples": a.unmatched_samples,
                }
                for a in flagged
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        print(
            f"diff-purity: {len(audits)} files, +{total_added}/-{total_removed} "
            f"(net {total_added - total_removed:+d}), "
            f"whitespace-only hunks: {total_ws}, unmatched hunks: {total_unmatched}, "
            f"flagged files: {len(flagged)}"
        )
        for a in flagged:
            print(f"  FLAG {a.path}: +{a.added_lines}/-{a.removed_lines} ({', '.join(a.flags)})")
            for sample in a.unmatched_samples:
                print(f"       {sample}")

    if args.strict and flagged:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
