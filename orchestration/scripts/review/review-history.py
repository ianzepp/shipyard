#!/usr/bin/env python3
"""Render earlier review rounds (and latest reviewed commit SHA) for run-review."""
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import config as shipyard_config
import gh_tokens

TRUSTED_ASSOC = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
BODY_FINDING_PREFIXES = (
    "- **Blocking**",
    "- **Suggestion**",
    "- Non-blocking",
    "- [blocking]",
    "- [non-blocking]",
    "- [suggestion]",
)


def items(path, repo):
    result = subprocess.run(
        [gh_tokens.shipyard_cli(), "api", "--paginate", f"repos/{repo}/{path}", "-q", ".[]"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        err = (result.stderr or result.stdout).strip()[-300:]
        raise RuntimeError(f"failed to fetch repos/{repo}/{path}: {err}")
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def is_review(body):
    lines = (body or "").splitlines()
    if (body or "").startswith(("**PR review", "**Claude review")):
        return True
    return bool(lines and lines[0].startswith("_Reviewer:") and any(
        line.startswith("**PR review") for line in lines[1:4]
    ))


def _is_trusted_review(review, trusted_bots, perm_cache, repo):
    assoc = review.get("author_association")
    login = (review.get("user") or {}).get("login", "")
    if assoc in TRUSTED_ASSOC or (login and login in trusted_bots):
        return True
    if not login or not repo:
        return False
    if login not in perm_cache:
        encoded = quote(login, safe="")
        r = subprocess.run(
            [gh_tokens.shipyard_cli(), "api", f"repos/{repo}/collaborators/{encoded}/permission"],
            capture_output=True,
            text=True,
        )
        if r.returncode != 0:
            err = (r.stderr or r.stdout or "").strip()
            # Treat 403/404 as non-collaborator (fail closed without DoS on read-only tokens);
            # propagate transient 5xx/429/network errors so round 2+ never runs blind.
            if any(code in err for code in ("403", "404", "Not Found", "Forbidden")):
                perm_cache[login] = False
            else:
                raise RuntimeError(f"failed to verify collaborator permission for {login}: {err[-200:]}")
        else:
            try:
                perm = json.loads(r.stdout).get("permission", "")
            except ValueError as exc:
                raise RuntimeError(f"invalid collaborator permission response for {login}: {exc}") from exc
            perm_cache[login] = perm in ("admin", "maintain", "write")
    return perm_cache[login]


def filter_reviews(reviews, repo=None):
    trusted_bots = shipyard_config.trusted_bots()
    perm_cache = {}
    return [
        r for r in reviews
        if is_review(r.get("body")) and _is_trusted_review(r, trusted_bots, perm_cache, repo)
    ]


def _last_commit_filtered(matched):
    for review in reversed(matched):
        sha = (review.get("commit_id") or "").strip()
        if SHA_RE.fullmatch(sha):
            return sha
    return ""


def _render_filtered(matched, comments):
    by_review = {}
    for comment in comments:
        by_review.setdefault(comment.get("pull_request_review_id"), []).append(comment)
    lines = []
    for number, review in enumerate(matched, 1):
        body = review.get("body") or ""
        body_lines = body.splitlines()
        title = next((line for line in body_lines
                      if line.startswith(("**PR review", "**Claude review"))),
                     body_lines[0] if body_lines else "")
        lines.append(
            f"## Round {number}, on commit {(review.get('commit_id') or '')[:10]}: {title}"
        )
        listed_body = [
            line[:900] for line in body_lines
            if line.startswith(BODY_FINDING_PREFIXES)
        ]
        listed_prefixes = [line.lower() for line in listed_body]
        for line in listed_body:
            lines.append(line)
        for comment in by_review.get(review["id"], []):
            comment_body = comment.get("body") or ""
            head, _, rest = comment_body.partition("\n")
            h_norm = head.strip().lower()
            if h_norm and any(lp.startswith(f"- {h_norm}") for lp in listed_prefixes):
                continue
            location = comment.get("original_line") or comment.get("line") or "?"
            lines.append(
                f"- {comment.get('path')}:{location} {head} {' '.join(rest.split())[:700]}"
            )
    return "\n".join(lines)[:24000]


def last_review_commit(reviews, repo=None):
    return _last_commit_filtered(filter_reviews(reviews, repo=repo))


def render_history(reviews, comments, repo=None):
    return _render_filtered(filter_reviews(reviews, repo=repo), comments)


def main():
    args = sys.argv[1:]
    as_json = False
    if args and args[0] == "--json":
        as_json = True
        args = args[1:]
    if len(args) < 2:
        sys.exit("usage: review-history.py [--json] <pr> <repo>")
    pr, repo = args[0], args[1]
    try:
        reviews = items(f"pulls/{pr}/reviews", repo)
        comments = items(f"pulls/{pr}/comments", repo)
        matched = filter_reviews(reviews, repo=repo)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
    text = _render_filtered(matched, comments)
    if as_json:
        print(json.dumps({
            "history": text,
            "last_sha": _last_commit_filtered(matched),
            "rounds": len(matched),
        }))
    else:
        print(text)


if __name__ == "__main__":
    main()
