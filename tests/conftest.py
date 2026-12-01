"""Shared fixtures: catalog, chain graph, SQLite session, member profiles."""

from __future__ import annotations

import csv
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from industry_chain.catalog import TaxCatalog, default_catalog
from industry_chain.chain_graph import ChainGraph
from industry_chain.models import Base
from industry_chain.profiles import IndustryProfile

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_CSV = REPO_ROOT / "data" / "chain_relation_sample_20.csv"


@pytest.fixture(scope="session")
def catalog() -> TaxCatalog:
    return default_catalog()


@pytest.fixture(scope="session")
def sample_rows() -> list[dict[str, str]]:
    with SAMPLE_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture()
def graph(sample_rows) -> ChainGraph:
    return ChainGraph.from_rows(sample_rows)


@pytest.fixture()
def engine():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def session(engine) -> Session:
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    with factory() as session:
        yield session


@pytest.fixture()
def ids() -> dict[str, uuid.UUID]:
    return {
        "org_id": uuid.UUID("6f3d3f4c-3a2b-4f1e-9e0a-7a5f1f1a2b3c"),
        "site_id": uuid.UUID("0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"),
        "user_id": uuid.UUID("11111111-2222-4333-8444-555555555555"),
    }


def make_profile(member_id: str, **overrides) -> IndustryProfile:
    base = {
        "member_id": member_id,
        "tracks": (),
        "chain_node": None,
        "industry_code": None,
        "updated_at": "2026-11-20T02:10:00Z",
    }
    base.update(overrides)
    return IndustryProfile.from_mapping(base)
