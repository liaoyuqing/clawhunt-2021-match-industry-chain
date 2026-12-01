"""AC3: importing a CSV with an unknown code or a self loop fails per line.

Every rejection carries the physical line number of the CSV file (header is
line 1), and a rejected file leaves the chain_relation table untouched.
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from industry_chain.importer import (
    ERROR_DUPLICATE,
    ERROR_SELF_LOOP,
    ERROR_UNKNOWN_CODE,
    ChainImportError,
    import_rows,
    read_rows,
)
from industry_chain.models import ChainRelation

HEADER = "upstream_node,downstream_node,note\n"


def _count(session) -> int:
    return session.execute(select(func.count()).select_from(ChainRelation)).scalar_one()


def test_unknown_code_reports_the_line_number(session, catalog, ids):
    """Line 3 points at a chain node that the S2-TAX catalog does not have."""
    text = (
        HEADER
        + "CHN-IC-WAFER,CHN-IC-PACKAGE,ok\n"
        + "CHN-IC-WAFER,CHN-DOES-NOT-EXIST,typo in downstream node\n"
    )

    with pytest.raises(ChainImportError) as caught:
        import_rows(
            text,
            session=session,
            org_id=ids["org_id"],
            site_id=ids["site_id"],
            created_by=ids["user_id"],
            catalog=catalog,
            source="bad_codes.csv",
        )

    issues = caught.value.issues
    assert len(issues) == 1
    assert issues[0].line == 3
    assert issues[0].code == ERROR_UNKNOWN_CODE
    assert issues[0].column == "downstream_node"
    assert "line 3" in issues[0].format()
    assert "CHN-DOES-NOT-EXIST" in issues[0].message
    assert "bad_codes.csv" in str(caught.value)


def test_self_loop_reports_the_line_number(session, catalog, ids):
    """Line 2 is a row where a node is its own upstream and downstream."""
    text = HEADER + "CHN-SMT,CHN-SMT,self reference\n" + "CHN-SMT,CHN-ASSEMBLY,fine\n"

    with pytest.raises(ChainImportError) as caught:
        import_rows(
            text,
            session=session,
            org_id=ids["org_id"],
            site_id=ids["site_id"],
            catalog=catalog,
            source="self_loop.csv",
        )

    issues = caught.value.issues
    assert len(issues) == 1
    assert issues[0].line == 2
    assert issues[0].code == ERROR_SELF_LOOP
    assert "line 2" in issues[0].format()
    assert "self loop" in issues[0].message


def test_rejected_file_writes_nothing(session, catalog, ids):
    """A single bad row must not leave the valid rows behind."""
    text = HEADER + "CHN-SMT,CHN-ASSEMBLY,valid row\n" + "CHN-SMT,CHN-NOPE,unknown\n"

    with pytest.raises(ChainImportError):
        import_rows(
            text,
            session=session,
            org_id=ids["org_id"],
            site_id=ids["site_id"],
            catalog=catalog,
            source="mixed.csv",
        )

    assert _count(session) == 0


def test_duplicate_pair_reports_the_second_line(session, catalog, ids):
    """The same pair twice in one file is rejected on its second occurrence."""
    text = HEADER + "CHN-SMT,CHN-ASSEMBLY,first\n" + "CHN-SMT,CHN-ASSEMBLY,again\n"

    with pytest.raises(ChainImportError) as caught:
        import_rows(
            text,
            session=session,
            org_id=ids["org_id"],
            site_id=ids["site_id"],
            catalog=catalog,
            source="dup.csv",
        )

    issues = caught.value.issues
    assert issues[0].code == ERROR_DUPLICATE
    assert issues[0].line == 3


def test_valid_file_imports_every_row(session, catalog, ids, sample_rows):
    """The bundled 20 row sample imports cleanly in one transaction."""
    text = HEADER + "".join(
        f"{row['upstream_node']},{row['downstream_node']},sample\n" for row in sample_rows
    )

    report = import_rows(
        text,
        session=session,
        org_id=ids["org_id"],
        site_id=ids["site_id"],
        created_by=ids["user_id"],
        catalog=catalog,
        source="chain_relation_sample_20.csv",
    )

    assert report.inserted_rows == 20
    assert report.total_rows == 20
    assert _count(session) == 20


def test_blank_node_reports_the_line_number(session, catalog, ids):
    """An empty cell is reported as empty_field on its own line."""
    text = HEADER + "CHN-SMT,,\n"

    with pytest.raises(ChainImportError) as caught:
        import_rows(
            text,
            session=session,
            org_id=ids["org_id"],
            site_id=ids["site_id"],
            catalog=catalog,
            source="blank.csv",
        )

    issues = caught.value.issues
    assert issues[0].line == 2
    assert issues[0].code == "empty_field"


def test_read_rows_uses_physical_line_numbers(catalog):
    """Header is line 1, so the two data rows are lines 2 and 3."""
    text = HEADER + "CHN-RAW-MATERIAL,CHN-IC-WAFER,x\n" + "CHN-IC-WAFER,CHN-IC-PACKAGE,y\n"

    rows, issues = read_rows(text, catalog=catalog)

    assert [row.line for row in rows] == [2, 3]
    assert issues == []
