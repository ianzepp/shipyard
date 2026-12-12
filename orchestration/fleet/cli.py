import argparse
import json
from pathlib import Path
import sys
from . import dispatch

from .gateway import server
from .registry import Registry


def main(argv):
    parser = argparse.ArgumentParser(prog="shipyard fleet")
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("serve").add_argument("--port", type=int, default=8118)
    commands.add_parser("status")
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
        registry = Registry(args.state, args.models)
        if args.action == "serve":
            with server(registry, args.port) as service:
                service.serve_forever()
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
