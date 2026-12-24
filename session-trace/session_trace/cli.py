import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from . import discovery, investigate, query, store
from .normalize import clean, label, path, utc


def date(value):
    stamp = utc(value + "T00:00:00Z" if len(value) == 10 else value)
    if not stamp:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD or timestamp with UTC offset")
    return stamp


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(clean(message))


def parser():
    cli = Parser(prog="session-trace", allow_abbrev=False)
    commands = cli.add_subparsers(dest="command", required=True)
    for name in ("sync", "rebuild", "purge", "search", "workflow", "related", "trace", "serve"):
        p = commands.add_parser(name, allow_abbrev=False)
        p.add_argument("--json", action="store_true")
        if name in ("rebuild", "purge"):
            p.add_argument("--confirm", action="store_true", required=True, help="replace all indexed sources")
        if name in ("sync", "rebuild", "serve"):
            p.add_argument("--namespace", required=name!="serve")
            for provider in store.ADAPTERS:
                p.add_argument("--" + provider, action="append", type=Path, default=[])
            if name != "serve":
                p.add_argument("--checkout", action="append", default=[], metavar="REPO=PATH")
            p.add_argument("--git-root", type=Path, action="append", default=[],
                           help="Trusted local directory containing Git checkouts")
        elif name in ("search", "workflow"):
            p.add_argument("term")
            if name == "search":
                mode = p.add_mutually_exclusive_group()
                mode.add_argument("--literal", action="store_true")
                mode.add_argument("--fts", action="store_true")
                p.add_argument("--group", choices=["session"])
            else:
                p.add_argument("--limit", type=int, default=investigate.LIMIT)
            for key in ("repo", "branch", "role", "kind", "provider"):
                p.add_argument("--" + key)
            for key in ("since", "until"):
                p.add_argument("--" + key, type=date)
        elif name == "related":
            p.add_argument("ref")
            p.add_argument("--limit", type=int, default=investigate.LIMIT)
        elif name == "trace":
            p.add_argument("ref")
            p.add_argument("--before", type=int, default=5)
            p.add_argument("--after", type=int, default=10)
    return cli


def run(args):
    target = discovery.database_path()
    command = args.command
    if not 1 <= getattr(args, "limit", 1) <= 100:
        raise ValueError("limit must be between 1 and 100")
    lineage = []
    if command in ("sync", "rebuild"):
        roots = [(p, root) for p in store.ADAPTERS for root in getattr(args, p)]
        if not roots or not label(args.namespace):
            raise ValueError("provide a namespace and at least one source root")
        mappings = {}
        for spec in args.checkout:
            repo, _, raw = spec.partition("=")
            root = path(raw)
            if not label(repo) or not root.is_absolute() or ".." in root.parts or clean(raw) != raw:
                raise ValueError("expected REPO=absolute-checkout-path")
            if root in mappings and mappings[root] != repo:
                raise ValueError("conflicting checkout mappings")
            mappings[root] = repo
        files, unsupported = discovery.inventory(roots, target)
        git_roots = [root.resolve(strict=True) for root in args.git_root]
        if any(not root.is_dir() for root in git_roots):
            raise ValueError("Git roots must be directories")
        if command == "rebuild" and not files:
            raise ValueError("refusing rebuild with no JSONL sources")
    with closing(store.connect(target, command in ("sync", "rebuild", "purge"))) as db:
        if command in ("sync", "rebuild"):
            result = store.sync(db, args.namespace, files, mappings, command == "rebuild", git_roots)
            result["unsupported_files"] = unsupported
        elif command == "purge":
            with db:
                store.purge(db)
            result = {"events": 0}
        elif command in ("search", "workflow"):
            find = query.search if command == "search" else investigate.workflow
            result = find(db, **{k: v for k, v in vars(args).items() if k not in ("command", "json")})
        elif command == "related":
            lineage, result = investigate.related(db, args.ref, args.limit)
        else:
            result = query.trace(db, args.ref, args.before, args.after)
        warnings = store.coverage(db)
        if command in ("sync", "rebuild"):
            result["partial"] = sum(w.get("state") == "partial" for w in warnings)
            result["skipped"] = sum(w.get("count", 0) for w in warnings)
        payload = dict(version=1, results=result, warnings=warnings,
                       message=None if result or lineage else query.EMPTY)
        if command == "related":
            payload["lineage"] = lineage
        return payload


def render(payload):
    rows = payload["results"]
    for edge in payload.get("lineage", []):
        print("Lineage", edge["type"], edge["basis"], (edge["peer"] or {}).get("anchor"),
              json.dumps(edge["evidence"]))
    if isinstance(rows, dict):
        print(json.dumps(rows))
    elif not rows and payload["message"]:
        print(payload["message"])
    else:
        for row in rows:
            if "score" in row:
                print("Inferred", row["score"], row["provider"], row["native"], row["ref"])
                for reason in row.get("reasons", []):
                    print(" ", reason["type"], reason["value"], reason["source_ref"], reason["target_ref"])
                for item in row.get("evidence", []):
                    print(" ", item["timestamp"], item["role"], ", ".join(item["stages"]), item["ref"])
                if row.get("gaps"):
                    print("  No matching mention", ", ".join(row["gaps"]))
                continue
            if "events" in row:
                print(row["provider"], row["native"], row["session"])
            for event in row.get("events", [row]):
                print(event["provider"], event["timestamp"] or "?", event["worktree"] or event["cwd"] or "?",
                      event["role"], event["kind"], event["ref"], event.get("snippet", event.get("text")))
                if event["call_id"]:
                    print("  call", event["call_id"], event["outcome"] or "unknown", event.get("paired_ref") or "")
    for warning in payload["warnings"]:
        print(json.dumps(warning), file=sys.stderr)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = None
    try:
        args = parser().parse_args(argv)
        if args.command == "serve":
            from .web import serve
            from .watch import SessionWatch
            target = discovery.database_path()
            roots = [(p, root) for p in store.ADAPTERS for root in getattr(args, p)]
            watch = None
            if roots or args.namespace or args.git_root:
                watch = SessionWatch(target, args.namespace, roots, args.git_root)
            serve(target, watch)
            return 0
        payload = run(args)
        if args.json:
            print(json.dumps(payload))
        else:
            render(payload)
        return 0
    except (ValueError, OSError, sqlite3.Error, OverflowError) as exc:
        invalid = isinstance(exc, (ValueError, OverflowError)) or (
            getattr(args, "fts", False) and isinstance(exc, sqlite3.OperationalError))
        message = str(exc) if isinstance(exc, ValueError) else (
            "invalid query or window" if invalid else "index or source unavailable, check paths and SQLite FTS5")
        if "--json" in argv:
            print(json.dumps(dict(version=1, error=message)))
        else:
            print(message, file=sys.stderr)
        return 2 if invalid else 1
