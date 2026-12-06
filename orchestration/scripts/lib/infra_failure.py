"""Best-effort deduplication of trailing stage infrastructure failure comments."""
import json
import re


def post(gh, repo, issue, trusted_bots, marker, render):
    comments_path = f"repos/{repo}/issues/{issue}/comments"
    latest = None
    try:
        raw = gh("api", "--paginate", "--slurp", f"{comments_path}?per_page=100", check=False)
        pages = json.loads(raw) if raw else []
        if isinstance(pages, list) and all(isinstance(page, list) for page in pages):
            comments = [comment for page in pages for comment in page]
            if comments and isinstance(comments[-1], dict):
                latest = comments[-1]
    except Exception:
        pass

    attempts = 1
    path = comments_path
    method = []
    if latest:
        user = latest.get("user") or {}
        body = latest.get("body") or ""
        match = re.match(r"<!-- " + re.escape(marker) + r"(?:\s[^\n]*?)? -->", body) if isinstance(body, str) else None
        comment_id = latest.get("id")
        login = user.get("login") if isinstance(user, dict) else None
        if (isinstance(login, str) and login in trusted_bots and match
                and isinstance(comment_id, int) and not isinstance(comment_id, bool) and comment_id > 0):
            count = re.search(r"(?:^|\s)attempts:([0-9]+)(?=\s|$)", match.group())
            try:
                attempts = int(count.group(1)) + 1 if count and len(count.group(1)) <= 1000 else 2
            except ValueError:
                attempts = 2
            path = f"repos/{repo}/issues/comments/{comment_id}"
            method = ["-X", "PATCH"]
    try:
        gh("api", *method, path, "-f", f"body={render(attempts)}", check=False)
    except Exception:
        pass
