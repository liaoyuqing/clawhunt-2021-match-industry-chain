"""Schema tests for the chain_relation table."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from industry_chain.models import ChainRelation


def test_table_has_the_platform_columns(engine):
    columns = {c["name"] for c in inspect(engine).get_columns("chain_relation")}

    assert {
        "id",
        "org_id",
        "site_id",
        "created_at",
        "created_by",
        "updated_at",
        "deleted_at",
        "upstream_node",
        "downstream_node",
        "source",
        "note",
    } <= columns


def test_id_defaults_to_a_uuid(session, ids):
    row = ChainRelation(
        org_id=ids["org_id"],
        site_id=ids["site_id"],
        upstream_node="CHN-IC-WAFER",
        downstream_node="CHN-IC-PACKAGE",
    )
    session.add(row)
    session.commit()

    assert isinstance(row.id, uuid.UUID)
    assert row.created_at is not None
    assert row.deleted_at is None
    assert row.source == "csv_import"


def test_self_loop_is_rejected_by_the_database(session, ids):
    session.add(
        ChainRelation(
            org_id=ids["org_id"],
            site_id=ids["site_id"],
            upstream_node="CHN-SMT",
            downstream_node="CHN-SMT",
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_blank_node_is_rejected_by_the_database(session, ids):
    session.add(
        ChainRelation(
            org_id=ids["org_id"],
            site_id=ids["site_id"],
            upstream_node="   ",
            downstream_node="CHN-SMT",
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_duplicate_edge_is_rejected_until_soft_deleted(session, ids):
    first = ChainRelation(
        org_id=ids["org_id"],
        site_id=ids["site_id"],
        upstream_node="CHN-SMT",
        downstream_node="CHN-ASSEMBLY",
    )
    session.add(first)
    session.commit()

    session.add(
        ChainRelation(
            org_id=ids["org_id"],
            site_id=ids["site_id"],
            upstream_node="CHN-SMT",
            downstream_node="CHN-ASSEMBLY",
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    stored = session.execute(select(ChainRelation)).scalar_one()
    stored.deleted_at = stored.created_at
    session.commit()

    session.add(
        ChainRelation(
            org_id=ids["org_id"],
            site_id=ids["site_id"],
            upstream_node="CHN-SMT",
            downstream_node="CHN-ASSEMBLY",
        )
    )
    session.commit()

    live = session.execute(
        select(ChainRelation).where(ChainRelation.deleted_at.is_(None))
    ).scalars().all()
    assert len(live) == 1


def test_rows_are_scoped_per_org_and_site(session, ids):
    other_site = uuid.UUID("22222222-3333-4444-8555-666666666666")
    session.add_all(
        [
            ChainRelation(
                org_id=ids["org_id"],
                site_id=ids["site_id"],
                upstream_node="CHN-BRAND",
                downstream_node="CHN-RETAIL",
            ),
            ChainRelation(
                org_id=ids["org_id"],
                site_id=other_site,
                upstream_node="CHN-BRAND",
                downstream_node="CHN-RETAIL",
            ),
        ]
    )
    session.commit()

    rows = session.execute(select(ChainRelation)).scalars().all()
    assert {row.site_id for row in rows} == {ids["site_id"], other_site}
