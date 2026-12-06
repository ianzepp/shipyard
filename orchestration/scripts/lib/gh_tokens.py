"""Shared read/write GitHub token routing for org workflow runners.

Routes read-only `gh` calls (`GET` REST API, read-only GraphQL queries, and
`issue|pr|run view|list|diff|checks|status`) through `GH_READ_TOKEN` (the job's
free per-repo `github.token` bucket) so high-volume polling and context gathering
do not burn the shared GitHub App installation or PAT quota.

If a repo's caller workflow has not yet granted read scopes to `github.token`
(HTTP 403 / "Resource not accessible by integration"), automatically falls back
to `GH_TOKEN` (the App installation token) for the remainder of the process.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

SCRUB_ENV_KEYS = (
    "SHIPYARD_API_TOKEN",
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "GH_READ_TOKEN",
    "APP_TOKEN",
    "GH_ENTERPRISE_TOKEN",
    "GITHUB_ENTERPRISE_TOKEN",
    "DISPATCH_TOKEN",
)

_read_token_disabled = False


def shipyard_cli() -> str:
    """Resolve the forge client beside the installed tools, including copied runners."""
    configured = os.environ.get("SHIPYARD_CLI")
    tools = os.environ.get("ORG_TOOLS")
    path = Path(configured) if configured else (Path(tools).parent / "shipyard" if tools else Path(__file__).resolve().parents[2] / "shipyard")
    if path.is_file() and os.access(path, os.X_OK):
        return str(path.resolve())
    # Never silently send redirected requests to GitHub when the seam is missing.
    return str(path.resolve()) if os.environ.get("SHIPYARD_API_URL") else "gh"


def scrub_env(base: dict[str, str] | None = None) -> dict[str, str]:
    src = os.environ if base is None else base
    return {k: v for k, v in src.items() if k not in SCRUB_ENV_KEYS}


def _is_graphql_write_field(val: str) -> bool:
    if not val.startswith("query="):
        return False
    q = val[len("query="):].lstrip()
    return q.startswith("@") or ("mutation" in q.lower())


def is_read_gh(args: list[str] | tuple[str, ...]) -> bool:
    """Return True only when `gh <args>` is strictly a read-only call."""
    if not args:
        return False
    cmd = args[0]
    if cmd == "api":
        is_graphql = len(args) > 1 and args[1] == "graphql"
        i = 1
        while i < len(args):
            a = args[i]
            if a in ("-X", "--method"):
                method = args[i + 1].upper() if i + 1 < len(args) else ""
                if method != "GET":
                    return False
                i += 2
                continue
            if a.startswith("--method="):
                if a.split("=", 1)[1].upper() != "GET":
                    return False
                i += 1
                continue
            if a.startswith("-X") and len(a) > 2:
                if a[2:].upper() != "GET":
                    return False
                i += 1
                continue
            if a in ("-f", "-F", "--field", "--raw-field", "--input"):
                val = args[i + 1] if i + 1 < len(args) else ""
                if is_graphql and a in ("-f", "-F", "--field", "--raw-field"):
                    if _is_graphql_write_field(val):
                        return False
                    i += 2
                    continue
                return False
            if a.startswith(("--field=", "--raw-field=", "--input=")):
                if is_graphql and not a.startswith("--input="):
                    if _is_graphql_write_field(a.split("=", 1)[1]):
                        return False
                    i += 1
                    continue
                return False
            if (a.startswith("-f") or a.startswith("-F")) and len(a) > 2:
                if is_graphql:
                    if _is_graphql_write_field(a[2:]):
                        return False
                    i += 1
                    continue
                return False
            i += 1
        return True

    if cmd in ("issue", "pr", "run") and len(args) > 1:
        return args[1] in ("view", "list", "diff", "checks", "status")

    return False


def _is_forbidden_error(text: str) -> bool:
    low = (text or "").lower()
    return (
        "http 403" in low
        or "resource not accessible by integration" in low
        or "must have" in low and "permission" in low
        or "not authorized" in low
    )


def run_gh(
    args: list[str] | tuple[str, ...],
    *,
    timeout: int = 90,
    inp: str | None = None,
    check: bool = True,
    retry_not_found: bool = False,
) -> str:
    global _read_token_disabled
    read_tok = os.environ.get("GH_READ_TOKEN") or ""
    write_tok = os.environ.get("GH_TOKEN") or ""
    api_redirect = bool(args and args[0] == "api" and os.environ.get("SHIPYARD_API_URL"))
    fallback_tok = (os.environ.get("SHIPYARD_API_TOKEN") or write_tok) if api_redirect else write_tok
    use_read = (
        (not _read_token_disabled)
        and inp is None
        and bool(read_tok)
        and read_tok != fallback_tok
        and is_read_gh(args)
    )

    env = None
    if use_read:
        env = dict(os.environ)
        env["GH_TOKEN"] = read_tok
        if api_redirect:
            env.pop("SHIPYARD_API_TOKEN", None)

    command = [shipyard_cli(), *args] if args and args[0] == "api" else ["gh", *args]
    proc = subprocess.run(
        command,
        capture_output=True,
        text=True,
        input=inp,
        timeout=timeout,
        env=env,
    )
    if proc.returncode != 0 and use_read and fallback_tok and (_is_forbidden_error(proc.stderr or proc.stdout) or (retry_not_found and "http 404" in (proc.stderr or proc.stdout).lower())):
        if _is_forbidden_error(proc.stderr or proc.stdout):
            _read_token_disabled = True
        proc = subprocess.run(
            command,
            capture_output=True,
            text=True,
            input=inp,
            timeout=timeout,
        )

    if proc.returncode != 0:
        if check:
            raise RuntimeError(f"gh {' '.join(args[:4])}: {(proc.stderr or proc.stdout).strip()[:300]}")
        return ""
    return proc.stdout
