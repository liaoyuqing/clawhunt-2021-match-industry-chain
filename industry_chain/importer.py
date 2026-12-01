"""CSV importer for chain_relation rows.

Every row is validated before anything is written:

  * upstream_node and downstream_node must exist in the S2-TAX chain catalog
  * a node may not be its own upstream or downstream (self loop)
  * the pair may not already exist for the same org and site

Errors are reported with the physical line number of the CSV file, so the
header is line 1 and the first data row is line 2. Nothing is written when a
single row fails.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from typing import Sequence

from .catalog import TaxCatalog, default_catalog

REQUIRED_COLUMNS = ("upstream_node", "downstream_node")

ERROR_UNKNOWN_CODE = "unknown_code"
ERROR_SELF_LOOP = "self_loop"
ERROR_EMPTY_FIELD = "empty_field"
ERROR_DUPLICATE = "duplicate_relation"
ERROR_BAD_HEADER = "bad_header"
ERROR_EMPTY_FILE = "empty_file"


@dataclass(frozen=True)
class ImportIssue:
    """One rejected CSV row, always carrying its physical line number."""

    line: int
    code: str
    message: str
    column: str | None = None
    value: str | None = None

    def format(self) -> str:
        parts = [f"line {self.line}: {self.message}"]
        if self.column:
            parts.append(f"[column {self.column}]")
        return " ".join(parts)

    def to_dict(self) -> dict:
        return {
            "line": self.line,
            "code": self.code,
            "column": self.column,
            "value": self.value,
            "message": self.message,
        }


class ChainImportError(ValueError):
    """Raised when the CSV contains at least one invalid row."""

    def __init__(self, issues: Sequence[ImportIssue], *, source: str = "") -> None:
        self.issues = tuple(issues)
        self.source = source
        header = f"{len(self.issues)} invalid row(s) in {source or 'csv'}"
        lines = [header] + [issue.format() for issue in self.issues]
        super().__init__("\n".join(lines))

    def lines(self) -> list[str]:
        return [issue.format() for issue in self.issues]


@dataclass(frozen=True)
class ImportReport:
    """Result of a validated import."""

    source: str
    total_rows: int
    accepted_rows: int
    inserted_rows: int
    issues: tuple[ImportIssue, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.issues

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "total_rows": self.total_rows,
            "accepted_rows": self.accepted_rows,
            "inserted_rows": self.inserted_rows,
            "issues": [issue.to_dict() for issue in self.issues],
        }


@dataclass
class ParsedRow:
    line: int
    upstream_node: str
    downstream_node: str
    note: str | None = None
    source: str = "csv_import"


def read_rows(
    text: str, *, catalog: TaxCatalog | None = None
) -> tuple[list[ParsedRow], list[ImportIssue]]:
    """Parse and validate CSV text without touching the database."""
    catalog = catalog or default_catalog()
    issues: list[ImportIssue] = []
    rows: list[ParsedRow] = []

    reader = csv.reader(io.StringIO(text))
    header: list[str] | None = None
    header_line = 0
    for raw in reader:
        line = reader.line_num
        cells = [cell.strip() for cell in raw]
        if not any(cells):
            continue
        if header is None:
            header = [cell.lstrip("\ufeff").strip().lower() for cell in cells]
            header_line = line
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                issues.append(
                    ImportIssue(
                        line=line,
                        code=ERROR_BAD_HEADER,
                        message="header is missing required column(s): " + ", ".join(missing),
                    )
                )
            continue

        record = _to_mapping(header, cells)
        upstream = record.get("upstream_node", "")
        downstream = record.get("downstream_node", "")
        note = record.get("note") or None
        row_source = record.get("source") or "csv_import"

        row_issues = _validate_row(
            line=line, upstream=upstream, downstream=downstream, catalog=catalog
        )
        if row_issues:
            issues.extend(row_issues)
            continue
        rows.append(
            ParsedRow(
                line=line,
                upstream_node=upstream,
                downstream_node=downstream,
                note=note,
                source=row_source,
            )
        )

    if header is None:
        issues.append(ImportIssue(line=0, code=ERROR_EMPTY_FILE, message="csv file has no header row"))
    elif not rows and not issues and header_line:
        issues.append(
            ImportIssue(
                line=header_line,
                code=ERROR_EMPTY_FILE,
                message="csv header is present but no data row follows",
            )
        )
    return rows, issues


def _to_mapping(header: Sequence[str], cells: Sequence[str]) -> dict[str, str]:
    record: dict[str, str] = {}
    for index, name in enumerate(header):
        record[name] = cells[index] if index < len(cells) else ""
    return record


def _validate_row(
    *, line: int, upstream: str, downstream: str, catalog: TaxCatalog
) -> list[ImportIssue]:
    issues: list[ImportIssue] = []
    if not upstream:
        issues.append(
            ImportIssue(
                line=line,
                code=ERROR_EMPTY_FIELD,
                column="upstream_node",
                message="upstream_node must not be empty",
            )
        )
    elif not catalog.has_chain_node(upstream):
        issues.append(
            ImportIssue(
                line=line,
                code=ERROR_UNKNOWN_CODE,
                column="upstream_node",
                value=upstream,
                message=f"upstream_node {upstream} is not a known S2-TAX chain node",
            )
        )
    if not downstream:
        issues.append(
            ImportIssue(
                line=line,
                code=ERROR_EMPTY_FIELD,
                column="downstream_node",
                message="downstream_node must not be empty",
            )
        )
    elif not catalog.has_chain_node(downstream):
        issues.append(
            ImportIssue(
                line=line,
                code=ERROR_UNKNOWN_CODE,
                column="downstream_node",
                value=downstream,
                message=f"downstream_node {downstream} is not a known S2-TAX chain node",
            )
        )
    if upstream and upstream == downstream:
        issues.append(
            ImportIssue(
                line=line,
                code=ERROR_SELF_LOOP,
                column="upstream_node/downstream_node",
                value=upstream,
                message=f"self loop rejected: {upstream} cannot be its own upstream or downstream",
            )
        )
    return issues


def import_rows(
    text: str,
    *,
    session,
    org_id,
    site_id,
    created_by=None,
    catalog: TaxCatalog | None = None,
    source: str = "csv_import",
) -> ImportReport:
    """Validate the whole file, then insert every row in one transaction."""
    from sqlalchemy import select

    from .models import ChainRelation

    rows, issues = read_rows(text, catalog=catalog)
    if issues:
        raise ChainImportError(issues, source=source)

    existing = {
        (str(up), str(down))
        for up, down in session.execute(
            select(ChainRelation.upstream_node, ChainRelation.downstream_node).where(
                ChainRelation.org_id == org_id,
                ChainRelation.site_id == site_id,
                ChainRelation.deleted_at.is_(None),
            )
        ).all()
    }
    seen: set[tuple[str, str]] = set()
    duplicates: list[ImportIssue] = []
    to_insert: list[ParsedRow] = []
    for row in rows:
        key = (row.upstream_node, row.downstream_node)
        if key in existing or key in seen:
            duplicates.append(
                ImportIssue(
                    line=row.line,
                    code=ERROR_DUPLICATE,
                    value=f"{row.upstream_node}->{row.downstream_node}",
                    message=f"relation {row.upstream_node}->{row.downstream_node} already exists",
                )
            )
            continue
        seen.add(key)
        to_insert.append(row)

    if duplicates:
        raise ChainImportError(duplicates, source=source)

    for row in to_insert:
        session.add(
            ChainRelation(
                org_id=org_id,
                site_id=site_id,
                created_by=created_by,
                upstream_node=row.upstream_node,
                downstream_node=row.downstream_node,
                source=row.source or source,
                note=row.note,
            )
        )
    session.commit()

    return ImportReport(
        source=source,
        total_rows=len(rows),
        accepted_rows=len(rows),
        inserted_rows=len(to_insert),
    )


def load_csv_file(path: str, *, encoding: str = "utf-8-sig") -> str:
    with open(path, "r", encoding=encoding, newline="") as handle:
        return handle.read()
