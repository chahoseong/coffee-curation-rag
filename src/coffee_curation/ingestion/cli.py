import argparse
import json
import sys
from collections.abc import Sequence
from uuid import UUID

import httpx2

from .pipeline import Request, run
from .registry import SOURCES
from .repository import NoUsableSnapshot, Repository


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="coffee-ingestion",
        description="Prepare coffee data for the Coffee Curation System.",
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest="command")
    commands.add_parser(
        "sources", allow_abbrev=False, help="Show sources and supported features"
    )
    collect = commands.add_parser(
        "collect", allow_abbrev=False, help="Acquire source snapshots"
    )
    collect.add_argument("--source", action="append", required=True, choices=SOURCES)
    collect.add_argument("--limit", type=int, help="Sample N web products")
    collect.add_argument(
        "--with",
        dest="features",
        action="append",
        default=[],
        choices=sorted({f for s in SOURCES.values() for f in s.features}),
    )
    collect.add_argument(
        "--probe",
        action="store_true",
        help="Read-only live check in memory (web default 1, max 3)",
    )
    snapshots = commands.add_parser(
        "snapshots", allow_abbrev=False, help="List committed snapshots"
    )
    snapshots.add_argument("--source", choices=SOURCES)
    select = commands.add_parser(
        "select",
        allow_abbrev=False,
        help="Select a verified snapshot for processing offline",
    )
    select.add_argument("--source", required=True, choices=SOURCES)
    select.add_argument(
        "--snapshot", type=UUID, help="Require this exact snapshot, without fallback"
    )
    verify = commands.add_parser(
        "verify", allow_abbrev=False, help="Verify one local snapshot offline"
    )
    verify.add_argument("--snapshot", required=True, type=UUID)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    try:
        repo = Repository()
        if args.command == "select":
            try:
                selection = repo.select(args.source, args.snapshot)
            except NoUsableSnapshot as exc:
                print(
                    json.dumps(
                        {
                            "source": args.source,
                            "error": "no-usable-snapshot",
                            "skipped": exc.skipped,
                        }
                    )
                )
                return 1
            m = selection.snapshot.manifest
            print(
                json.dumps(
                    {
                        "source": m.source,
                        "snapshot_id": str(m.snapshot_id),
                        "finished_at": m.finished_at.isoformat(),
                        "collector_version": m.collector_version,
                        "skipped": selection.skipped,
                    }
                )
            )
        elif args.command == "verify":
            snapshot = repo.verify(args.snapshot)
            print(
                json.dumps(
                    {
                        "snapshot_id": str(args.snapshot),
                        "status": snapshot.manifest.status,
                        "verified": True,
                    }
                )
            )
        elif args.command == "snapshots":
            for m in repo.list(args.source):
                print(
                    m.model_dump_json(
                        include={
                            "source",
                            "snapshot_id",
                            "scope",
                            "status",
                            "started_at",
                            "counts",
                            "retain_until",
                        }
                    )
                )
        elif args.command == "sources":
            for name, spec in SOURCES.items():
                print(
                    json.dumps(
                        {
                            "source": name,
                            "range": spec.extent,
                            "sampleable": spec.sampleable,
                            "feature": spec.features[0]
                            if len(spec.features) == 1
                            else None,
                            "features": spec.features,
                            "version": spec.version,
                        }
                    )
                )
        else:
            request = Request(args.source, args.limit, tuple(args.features), args.probe)
            try:
                request.validate()
            except ValueError as e:
                parser.error(str(e))
            with httpx2.Client(
                timeout=httpx2.Timeout(30, connect=5),
                headers={"User-Agent": "CoffeeCurationResearch/0.1"},
            ) as client:
                result = run(request, repo, client)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            status = result["exit_code"]
            assert isinstance(status, int)
            return status
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(
            f"Cannot complete {args.command} ({type(e).__name__}). Check the storage path and snapshot integrity.",
            file=sys.stderr,
        )
        return 1
    return 0
