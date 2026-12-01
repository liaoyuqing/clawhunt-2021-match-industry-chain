"""Command line entry points for the industry chain factor.

Import command:

    python -m industry_chain.cli import-chain \
        --csv data/chain_relation_sample_20.csv \
        --org-id 6f3d3f4c-3a2b-4f1e-9e0a-7a5f1f1a2b3c \
        --site-id 0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d

The command validates every row against the S2-TAX chain dictionary and
reports the physical CSV line number of each rejected row. Exit code 2 means
the file was rejected and nothing was written; 0 means every row was stored.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

from .config import database_url
from .db import make_engine, make_session_factory
from .importer import ChainImportError, import_rows, load_csv_file
from .models import Base


def _uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not a UUID: {value}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="industry_chain.cli",
        description="Industry chain factor tooling",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    imp = sub.add_parser("import-chain", help="import chain relations from a CSV file")
    imp.add_argument("--csv", required=True, help="path to the CSV file")
    imp.add_argument("--org-id", required=True, type=_uuid)
    imp.add_argument("--site-id", required=True, type=_uuid)
    imp.add_argument("--created-by", type=_uuid, default=None)
    imp.add_argument(
        "--database-url",
        default=None,
        help="SQLAlchemy URL; defaults to the DATABASE_URL environment variable",
    )
    imp.add_argument(
        "--dry-run",
        action="store_true",
        help="validate the file and report problems without writing rows",
    )
    imp.add_argument("--json", action="store_true", help="print the report as JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "import-chain":
        return _import_chain(args)
    return 1


def _import_chain(args) -> int:
    text = load_csv_file(args.csv)
    if args.dry_run:
        from .importer import read_rows

        rows, issues = read_rows(text)
        if issues:
            _print_issues(issues, args.csv, as_json=args.json)
            return 2
        payload = {"source": args.csv, "accepted_rows": len(rows), "inserted_rows": 0}
        print(json.dumps(payload, ensure_ascii=False) if args.json else f"ok: {len(rows)} row(s) valid, dry run")
        return 0

    engine = make_engine(args.database_url or database_url())
    Base.metadata.create_all(engine)
    session_factory = make_session_factory(engine)
    with session_factory() as session:
        try:
            report = import_rows(
                text,
                session=session,
                org_id=args.org_id,
                site_id=args.site_id,
                created_by=args.created_by,
                source=Path(args.csv).name,
            )
        except ChainImportError as exc:
            _print_issues(exc.issues, args.csv, as_json=args.json)
            return 2
    payload = report.to_dict()
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(f"ok: {report.inserted_rows} row(s) imported from {args.csv}")
    return 0


def _print_issues(issues, source: str, *, as_json: bool) -> None:
    if as_json:
        payload = {
            "source": source,
            "issues": [issue.to_dict() for issue in issues],
        }
        print(json.dumps(payload, ensure_ascii=False))
        return
    print(f"rejected: {len(issues)} invalid row(s) in {source}", file=sys.stderr)
    for issue in issues:
        print(issue.format(), file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
