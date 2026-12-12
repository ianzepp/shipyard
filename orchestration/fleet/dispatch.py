"""Trusted launcher handoff. The transport receives one grant on stdin."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time
import sys
import tempfile

import models
import runner_session


def command(args):
    cmd = args[1:] if args[:1] == ["--"] else args
    if not cmd:
        raise ValueError("missing trusted launcher")
    return cmd


def write_grant(path, grant):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(grant, f)


def issue(registry, args):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+#[1-9]\d*@[1-9]\d*", args.job):
        raise ValueError("expected owner/repository#issue@run")
    runner_session.validate_url(args.gateway)
    reject = models.flow_enabled(registry.policy(), "status_reject")
    sid, token, budget = registry.allocate(args.job, args.role)
    grant = dict(expires=int(time.time()) + budget, gateway=args.gateway, job=args.job, token=token, budget_s=budget, status_reject=reject)
    if args.action == "allocate":
        try:
            write_grant(args.grant, grant)
        except BaseException:
            registry.revoke(sid)
            raise
        print(json.dumps({"session": sid, "job": args.job}))
        return 0
    try:
        # Keep provider environment on the control plane. Use a fixed, trusted
        # transport, for example SSH to a worker running shipyard receive.
        env = {k: os.environ[k] for k in ("HOME", "PATH", "SSH_AUTH_SOCK", "LANG") if k in os.environ}
        return subprocess.run(command(args.launcher), input=json.dumps(grant).encode(),
                              env=env, timeout=budget + 15).returncode
    except subprocess.TimeoutExpired:
        print("session budget exhausted", file=sys.stderr)
        return 124
    finally:
        registry.revoke(sid)


def receive(argv):
    return run_grant(json.loads(sys.stdin.buffer.read(8193)), argv)


def run_grant(grant, argv):
    with tempfile.TemporaryDirectory(prefix="shipyard-job-") as directory:
        path = Path(directory) / "grant"
        write_grant(path, grant)
        os.environ["SHIPYARD_SESSION_FILE"] = str(path)
        runner_session.read_grant()
        remaining = grant["expires"] - time.time()
        if remaining <= 0:
            return 124
        with subprocess.Popen(command(argv), stdin=subprocess.DEVNULL, start_new_session=True) as proc:
            try:
                return proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                return 124
            finally:
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
