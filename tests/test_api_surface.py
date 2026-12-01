"""HTTP surface tests for the FastAPI app."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from industry_chain.api import create_app


@pytest.fixture()
def client(monkeypatch, tmp_path):
    db = tmp_path / "api_check.sqlite3"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+pysqlite:///{db}")
    return TestClient(create_app())


def test_healthz(client):
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_score_endpoint_returns_chain_evidence(client):
    payload = {
        "member_a": {"member_id": "M-UP", "tracks": ["TRK-INDUSTRIAL-SENSOR"], "chain_node": "CHN-IC-WAFER"},
        "member_b": {"member_id": "M-DOWN", "tracks": ["TRK-HOME-ENERGY"], "chain_node": "CHN-SENSOR"},
        "relations": [{"upstream_node": "CHN-IC-WAFER", "downstream_node": "CHN-SENSOR"}],
    }

    response = client.post("/internal/matching/industry-chain/score", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["score"] == 0.8
    assert body["level"] == "chain_relation"
    assert body["evidence"]["chain_path"]["upstream_member_id"] == "M-UP"


def test_score_endpoint_returns_null_reason_when_data_is_missing(client):
    payload = {"member_a": {"member_id": "M-A"}, "member_b": {"member_id": "M-B"}}

    response = client.post("/internal/matching/industry-chain/score", json=payload)

    body = response.json()
    assert body["score"] == 0.5
    assert body["reason"] is None


def test_import_endpoint_reports_line_numbers(client):
    payload = {
        "org_id": "6f3d3f4c-3a2b-4f1e-9e0a-7a5f1f1a2b3c",
        "site_id": "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
        "csv_text": "upstream_node,downstream_node\nCHN-SMT,CHN-MISSING\n",
    }

    response = client.post("/internal/matching/chain-relations/import", json=payload)

    body = response.json()
    assert body["ok"] is False
    assert body["issues"][0]["line"] == 2


def test_import_endpoint_accepts_a_valid_file(client):
    payload = {
        "org_id": "6f3d3f4c-3a2b-4f1e-9e0a-7a5f1f1a2b3c",
        "site_id": "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
        "csv_text": "upstream_node,downstream_node\nCHN-SMT,CHN-ASSEMBLY\n",
    }

    response = client.post("/internal/matching/chain-relations/import", json=payload)

    body = response.json()
    assert body["ok"] is True
    assert body["report"]["inserted_rows"] == 1


def test_catalog_endpoint_lists_chain_nodes(client):
    response = client.get("/internal/matching/chain-relations/catalog")

    body = response.json()
    assert "CHN-IC-WAFER" in body["chain_nodes"]
    assert body["version"].startswith("2026.11")
