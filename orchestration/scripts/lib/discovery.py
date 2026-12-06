"""Fail-closed discovery-mode lookup through native issue ancestry."""
from __future__ import annotations

import json
import re
import sys
from urllib.parse import urlsplit

try:
    from . import gh_tokens
except ImportError:
    import gh_tokens

DISCOVERY_LABEL = "discovery"


class DiscoveryLookupError(RuntimeError):
    """Issue ancestry could not be determined safely."""


def has_discovery_label(labels) -> bool:
    """Recognize GitHub label objects or label names."""
    if not isinstance(labels, list):
        raise DiscoveryLookupError("malformed issue labels")
    names = []
    for label in labels:
        name = label.get("name") if isinstance(label, dict) else label
        if not isinstance(name, str):
            raise DiscoveryLookupError("malformed issue label")
        names.append(name)
    return DISCOVERY_LABEL in names


def _api(path):
    return json.loads(gh_tokens.run_gh(["api", path]))


def _issue(value, number=None):
    if not isinstance(value, dict):
        raise DiscoveryLookupError("malformed issue response")
    n = value.get("number")
    if type(n) is not int or n <= 0 or (number is not None and n != number):
        raise DiscoveryLookupError("malformed issue number")
    has_discovery_label(value.get("labels"))
    url = value.get("repository_url")
    if url is not None:
        if not isinstance(url, str) or not re.fullmatch(r"https?://[^/\s?#]+/repos/[^/\s?#]+/[^/\s?#]+", url, re.IGNORECASE):
            raise DiscoveryLookupError("malformed repository URL")
        try:
            parsed = urlsplit(url)
            if not parsed.hostname or parsed.username is not None or parsed.password is not None:
                raise DiscoveryLookupError("malformed repository URL")
            parsed.port  # Validate the port, if present.
        except ValueError as exc:
            raise DiscoveryLookupError("malformed repository URL") from exc
    return value


def is_discovery(repo: str, issue_number: int, api=None, *, issue: dict | None = None, max_depth: int = 10) -> bool:
    if not isinstance(repo, str) or not re.fullmatch(r"[^/\s]+/[^/\s]+", repo):
        raise DiscoveryLookupError("invalid repository")
    if type(issue_number) is not int or issue_number <= 0 or type(max_depth) is not int or max_depth < 0:
        raise DiscoveryLookupError("invalid issue number or max depth")
    api = _api if api is None else api
    try:
        if issue is not None and isinstance(issue, dict) and has_discovery_label(issue.get("labels")):
            return True
        current = _issue(issue if issue is not None else api(f"repos/{repo}/issues/{issue_number}"), issue_number)
        visited = {issue_number}
        depth = 0
        while True:
            url = current.get("repository_url")
            if url and not url.lower().endswith('/repos/' + repo.lower()):
                return False
            if has_discovery_label(current["labels"]):
                return True
            try:
                parent = api(f"repos/{repo}/issues/{current['number']}/parent")
            except Exception as exc:
                if re.search(r'\bHTTP\s+404\b', str(exc), re.IGNORECASE):
                    return False
                raise
            parent = _issue(parent)
            url = parent.get("repository_url")
            if url and not url.lower().endswith('/repos/' + repo.lower()):
                return False
            if parent['number'] in visited:
                raise DiscoveryLookupError("cycle in issue ancestry")
            if depth >= max_depth:
                raise DiscoveryLookupError("maximum issue ancestry depth exceeded")
            visited.add(parent['number'])
            current = parent
            depth += 1
    except DiscoveryLookupError:
        raise
    except Exception as exc:
        raise DiscoveryLookupError(f"issue ancestry lookup failed: {exc}") from exc


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    try:
        if len(args) != 2:
            raise DiscoveryLookupError("usage: discovery.py <repo> <issue>")
        try:
            number = int(args[1])
        except ValueError as exc:
            raise DiscoveryLookupError("invalid issue number") from exc
        return 0 if is_discovery(args[0], number) else 1
    except DiscoveryLookupError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
