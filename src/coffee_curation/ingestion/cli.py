import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .unspecialty import SnapshotManifest, SnapshotStatus, UnspecialtyCollectionPipeline
from .unspecialty.errors import RawDataRepositoryError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="coffee-ingestion",
        description="Prepare coffee data for the Coffee Curation System.",
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest="command")
    collect = commands.add_parser(
        "collect", help="Collect raw data.", allow_abbrev=False
    )
    sources = collect.add_subparsers(dest="source", required=True)
    unspecialty = sources.add_parser(
        "unspecialty",
        help="Collect Unspecialty product data and save a snapshot.",
        allow_abbrev=False,
    )
    unspecialty.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data/raw"),
        metavar="PATH",
        help="Directory for storing raw data (default: data/raw).",
    )
    return parser


def _print_result(manifest: SnapshotManifest) -> None:
    print(f"Source: {manifest.source}")
    print(f"Scope: {', '.join(manifest.scope)}")
    print(f"Snapshot ID: {manifest.snapshot_id}")
    print("Resources:")
    for resource in manifest.resources:
        print(f"  [{resource.status}] {resource.path}")
        if resource.error:
            print(
                f"Error [{resource.error.code}] {resource.path}: {resource.error.message}",
                file=sys.stderr,
            )
    print(f"Snapshot status: {manifest.status}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    try:
        manifest = UnspecialtyCollectionPipeline(data_dir=args.data_dir).run()
    except RawDataRepositoryError:
        print(
            "Error [storage_error]: Could not create or finalize the snapshot.",
            file=sys.stderr,
        )
        return 1
    _print_result(manifest)
    return 0 if manifest.status is SnapshotStatus.COMPLETED else 1
