"""Trusted Actions entry point. Never pass OIDC request credentials to the worker."""
import http.client
import json
import os
import ssl
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit

import runner_session
from .dispatch import run_grant


def request(url, token, method):
    target = urlsplit(url)
    if target.scheme != "https" or target.username or target.fragment or not token:
        raise ValueError("invalid exchange endpoint")
    context = ssl.create_default_context()
    ca = Path.home() / ".config/shipyard/fleet-ca.pem"
    if method == "POST" and ca.is_file():
        context.load_verify_locations(cafile=str(ca))
        os.environ["NODE_EXTRA_CA_CERTS"] = str(ca)
    conn = http.client.HTTPSConnection(target.hostname, target.port, timeout=30, context=context)
    try:
        path = target.path + ("?" + target.query if target.query else "")
        conn.request(method, path, headers={"Authorization": "Bearer " + token})
        with conn.getresponse() as res:
            if res.status != 200:
                raise ValueError("exchange failed")
            return json.loads(res.read(32768))
    finally:
        conn.close()


def run(argv):
    try:
        gateway = os.environ["SHIPYARD_FLEET_GATEWAY"]
        runner_session.validate_url(gateway)
        url = os.environ.pop("ACTIONS_ID_TOKEN_REQUEST_URL")
        secret = os.environ.pop("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
        os.environ.pop("SHIPYARD_LLM_ENV", None)
        url += ("&" if "?" in url else "?") + "audience=" + quote(gateway, safe="")
        identity = request(url, secret, "GET")["value"]
        grant = request(gateway + "/actions/claim", identity, "POST")
        if grant["gateway"] != gateway:
            raise ValueError("unexpected gateway")
        try:
            return run_grant(grant, argv)
        finally:
            request(gateway + "/actions/close", grant["token"], "POST")
    except (KeyError, OSError, TypeError, ValueError, http.client.HTTPException):
        print("Shipyard could not establish or close the assigned job session", file=sys.stderr)
        return 1
