"""Read the trusted job-specific grant without loading a lane model table."""
import json
import os
from pathlib import Path
import stat
from urllib.parse import urlsplit

import models


def enabled():
    return "SHIPYARD_SESSION_FILE" in os.environ


def read_grant():
    path = Path(os.environ["SHIPYARD_SESSION_FILE"])
    info = path.lstat()
    if not (path.is_absolute() and stat.S_ISREG(info.st_mode) and
            info.st_uid == os.getuid() and not info.st_mode & 0o077):
        raise ValueError("expected a private session file")
    grant = json.loads(path.read_text())
    run_id = os.getenv("RUN_ID") or os.getenv("GITHUB_RUN_ID")
    if not run_id:
        raise ValueError("missing job run identifier")
    if os.getenv("GITHUB_RUN_ID", run_id) != run_id:
        raise ValueError("conflicting job run identifiers")
    os.environ["RUN_ID"] = os.environ["GITHUB_RUN_ID"] = run_id
    expected = f'{os.environ["REPO"]}#{os.environ["ISSUE"]}@{run_id}'
    if grant["job"] != expected or not grant["token"]:
        raise ValueError("session does not belong to this job")
    validate_url(grant["gateway"])
    return grant


def validate_url(gateway):
    url = urlsplit(gateway)
    if not url.hostname or url.path != "/v1" or url.query or url.fragment or url.username:
        raise ValueError("invalid gateway")
    if url.scheme != "https" and not (url.scheme == "http" and url.hostname == "127.0.0.1"):
        raise ValueError("remote gateway requires TLS")


def candidate():
    grant = read_grant()
    cfg = models.ProviderConfig(name="shipyard", api="openai-completions",
                                base_url=grant["gateway"], api_key_env="SHIPYARD_SESSION_TOKEN",
                                compat={"supportsDeveloperRole": False, "supportsStore": False,
                                        "supportsUsageInStreaming": True})
    os.environ[cfg.api_key_env] = grant["token"]
    return models.ModelCandidate("shipyard", "shipyard", "default", "", int(grant["budget_s"]), "pi", cfg)


def gateway_matches(setting, gateway):
    """A public repository may pin the endpoint without publishing its URL."""
    import hashlib
    return setting == gateway or setting == "sha256:" + hashlib.sha256(gateway.encode()).hexdigest()
