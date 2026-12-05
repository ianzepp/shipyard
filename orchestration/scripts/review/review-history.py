#!/usr/bin/env python3
"""Render earlier review rounds for run-review."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import gh_tokens


def items(path, repo):
    result = subprocess.run(
        [gh_tokens.shipyard_cli(), "api", "--paginate", f"repos/{repo}/{path}", "-q", ".[]"],
        capture_output=True,
        text=True,
    )
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def is_review(body):
    lines = (body or "").splitlines()
    if (body or "").startswith(("**PR review", "**Claude review")):
        return True
    return bool(lines and lines[0].startswith("_Reviewer:") and any(
        line.startswith("**PR review") for line in lines[1:4]
    ))


def render_history(reviews, comments):
    reviews = [review for review in reviews if is_review(review.get("body"))]
    by_review = {}
    for comment in comments:
        by_review.setdefault(comment.get("pull_request_review_id"), []).append(comment)
    lines = []
    for number, review in enumerate(reviews, 1):
        body = review.get("body") or ""
        body_lines = body.splitlines()
        title = next((line for line in body_lines
                      if line.startswith(("**PR review", "**Claude review"))),
                     body_lines[0] if body_lines else "")
        lines.append(
            f"## Round {number}, on commit {(review.get('commit_id') or '')[:10]}: {title}"
        )
        for comment in by_review.get(review["id"], []):
            comment_body = comment.get("body") or ""
            head, _, rest = comment_body.partition("\n")
            location = comment.get("original_line") or comment.get("line") or "?"
            lines.append(
                f"- {comment.get('path')}:{location} {head} {' '.join(rest.split())[:700]}"
            )
        for line in body_lines:
            if line.startswith(("- **Blocking**", "- Non-blocking", "- [blocking]", "- [non-blocking]")):
                lines.append(line[:900])
    return "\n".join(lines)[:24000]


def main():
    pr, repo = sys.argv[1:3]
    reviews = items(f"pulls/{pr}/reviews", repo)
    comments = items(f"pulls/{pr}/comments", repo)
    print(render_history(reviews, comments))


if __name__ == "__main__":
    main()
