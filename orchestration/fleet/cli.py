import argparse
import importlib
import json
import os
from pathlib import Path
import sys
from . import dispatch

from .gateway import server
from .registry import Registry, preflight
import tomllib


def transport(name):
    if not name:
        from .picker import github
        return github
    return importlib.import_module(name).github


def main(argv):
    parser = argparse.ArgumentParser(prog="shipyard fleet")
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--state", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--listen", default="127.0.0.1")
    serve.add_argument("--tls-cert")
    serve.add_argument("--tls-key")
    serve.add_argument("--port", type=int, default=8118)
    serve.add_argument("--installation", type=Path)
    pick = commands.add_parser("pick")
    intake = commands.add_parser("intake")
    for cmd in (pick, intake):
        cmd.add_argument("--installation", type=Path, required=True)
        cmd.add_argument("--apply", action="store_true")
    for cmd in (pick, intake, serve):
        cmd.add_argument("--transport", help="trusted installation module providing github()")
    commands.add_parser("status")
    commands.add_parser("preflight").add_argument("--role", action="append")
    commands.add_parser("revoke").add_argument("session")
    for action in ("allocate", "dispatch"):
        allocate = commands.add_parser(action)
        allocate.add_argument("--gateway", required=True)
        allocate.add_argument("--job", required=True)
        allocate.add_argument("--role", default="round:1")
        if action == "allocate":
            allocate.add_argument("--grant", type=Path, required=True)
        else:
            allocate.add_argument("launcher", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        if args.action == "preflight":
            rows = list(preflight(tomllib.loads(args.models.read_text()), args.role))
            print(json.dumps(rows))
            return int(not rows or any(r["unsupported"] for r in rows))
        if args.state is None:
            parser.error("--state is required for this command")
        registry = Registry(args.state, args.models)
        if getattr(args, "transport", None):
            registry.controls = importlib.import_module(args.transport)
        if args.action == "serve":
            broker = None
            if args.installation:
                from .actions import Broker, Identity, installation
                installation(args.installation)
                broker = Broker(registry, args.installation, transport(args.transport), Identity())
            with server(registry, args.port, broker, listen=args.listen,
                        cert=args.tls_cert, key=args.tls_key) as service:
                service.serve_forever()
        elif args.action in ("pick", "intake"):
            if args.action == "intake":
                from .intake import tick
            else:
                from .picker import tick
            if args.apply and not args.transport and not (os.getenv("GH_TOKEN") or
                                   (os.getenv("SHIPYARD_API_URL") and os.getenv("SHIPYARD_API_TOKEN"))):
                parser.error("set explicit installation authentication for --apply")
            print(json.dumps(tick(registry, args.installation, args.apply, api=transport(args.transport))))
        elif args.action in ("allocate", "dispatch"):
            return dispatch.issue(registry, args)
        elif args.action == "revoke":
            registry.revoke(args.session)
        else:
            print(json.dumps(registry.status()))
    except (ValueError, OSError, KeyError) as e:
        print(f"fleet: {e}", file=sys.stderr)
        return 1
    return 0
