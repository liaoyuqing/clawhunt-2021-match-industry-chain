"""PostgreSQL 16 checks for the chain_relation schema.

Skipped unless DATABASE_URL points at PostgreSQL, so the default offline run
stays on SQLite. Run it with the deployment URL to verify the real platform:

    DATABASE_URL=... pytest tests/test_postgres_schema.py
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from industry_chain.importer import import_rows
from industry_chain.models import Base, ChainRelation

DATABASE_URL = os.environ.get("DATABASE_URL", "")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL.startswith("postgresql"),
    reason="DATABASE_URL does not point at PostgreSQL",
)

ORG = uuid.UUID("6f3d3f4c-3a2b-4f1e-9e0a-7a5f1f1a2b3c")
SITE = uuid.UUID("0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d")


@pytest.fixture(scope="module")
def pg_engine():
    engine = create_engine(DATABASE_URL, future=True, pool_pre_ping=True)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def pg_session(pg_engine):
    factory = sessionmaker(bind=pg_engine, expire_on_commit=False, future=True)
    with factory() as session:
        session.execute(text("DELETE FROM chain_relation"))
        session.commit()
        yield session


def test_server_is_postgresql_16(pg_engine):
    with pg_engine.connect() as connection:
        version = connection.execute(text("select version()")).scalar_one()

    assert "PostgreSQL 16" in version


def test_columns_match_the_platform_conventions(pg_engine):
    inspector = inspect(pg_engine)
    columns = {c["name"]: c for c in inspector.get_columns("chain_relation")}
    primary_key = inspector.get_pk_constraint("chain_relation")["constrained_columns"]

    assert primary_key == ["id"]
    assert str(columns["id"]["type"]).upper().startswith("UUID")
    for name in ("org_id", "site_id", "created_at", "updated_at", "deleted_at", "created_by"):
        assert name in columns


def test_self_loop_check_constraint_is_enforced(pg_session):
    pg_session.add(
        ChainRelation(org_id=ORG, site_id=SITE, upstream_node="CHN-SMT", downstream_node="CHN-SMT")
    )

    with pytest.raises(IntegrityError):
        pg_session.commit()
    pg_session.rollback()


def test_partial_unique_index_ignores_soft_deleted_rows(pg_session):
    first = ChainRelation(
        org_id=ORG, site_id=SITE, upstream_node="CHN-SMT", downstream_node="CHN-ASSEMBLY"
    )
    pg_session.add(first)
    pg_session.commit()

    pg_session.add(
        ChainRelation(org_id=ORG, site_id=SITE, upstream_node="CHN-SMT", downstream_node="CHN-ASSEMBLY")
    )
    with pytest.raises(IntegrityError):
        pg_session.commit()
    pg_session.rollback()

    stored = pg_session.execute(select(ChainRelation)).scalar_one()
    stored.deleted_at = func.now()
    pg_session.commit()

    pg_session.add(
        ChainRelation(org_id=ORG, site_id=SITE, upstream_node="CHN-SMT", downstream_node="CHN-ASSEMBLY")
    )
    pg_session.commit()

    live = pg_session.execute(
        select(func.count()).select_from(ChainRelation).where(ChainRelation.deleted_at.is_(None))
    ).scalar_one()
    assert live == 1


def test_import_of_the_sample_file_persists_twenty_rows(pg_session, sample_rows, catalog):
    text = "upstream_node,downstream_node,note\n" + "".join(
        f"{row['upstream_node']},{row['downstream_node']},sample\n" for row in sample_rows
    )

    report = import_rows(
        text,
        session=pg_session,
        org_id=ORG,
        site_id=SITE,
        catalog=catalog,
        source="chain_relation_sample_20.csv",
    )

    assert report.inserted_rows == 20
    assert (
        pg_session.execute(select(func.count()).select_from(ChainRelation)).scalar_one() == 20
    )
