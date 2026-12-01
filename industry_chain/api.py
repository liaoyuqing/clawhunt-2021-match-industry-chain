"""FastAPI surface for the industry chain factor.

The matching service calls POST /internal/matching/industry-chain/score with
two member payloads; the factor scores the pair. POST
/internal/matching/chain-relations/import accepts CSV text and returns per-line
errors without writing a partial file.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from .catalog import default_catalog
from .chain_graph import ChainGraph
from .db import make_engine, make_session_factory
from .factor import score_industry_chain
from .importer import ChainImportError, import_rows
from .models import Base
from .profiles import IndustryProfile


class ScoreRequest(BaseModel):
    member_a: dict[str, Any] = Field(..., description="S2-CRM member payload for side A")
    member_b: dict[str, Any] = Field(..., description="S2-CRM member payload for side B")
    relations: list[dict[str, Any]] = Field(
        default_factory=list,
        description="chain_relation rows; the service usually loads them from the database",
    )


class ScoreResponse(BaseModel):
    score: float
    level: str
    reason: str | None
    evidence: dict[str, Any]


class ImportRequest(BaseModel):
    org_id: str
    site_id: str
    csv_text: str


def create_app() -> FastAPI:
    app = FastAPI(title="industry chain factor", version="1.0.0")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/internal/matching/industry-chain/score", response_model=ScoreResponse)
    def score(request: ScoreRequest) -> ScoreResponse:
        graph = ChainGraph.from_rows(request.relations)
        result = score_industry_chain(
            IndustryProfile.from_mapping(request.member_a),
            IndustryProfile.from_mapping(request.member_b),
            graph,
        )
        return ScoreResponse(
            score=result.score,
            level=result.level,
            reason=result.reason,
            evidence=result.evidence,
        )

    @app.post("/internal/matching/chain-relations/import")
    def import_relations(request: ImportRequest) -> dict[str, Any]:
        engine = make_engine()
        Base.metadata.create_all(engine)
        factory = make_session_factory(engine)
        with factory() as session:
            try:
                report = import_rows(
                    request.csv_text,
                    session=session,
                    org_id=uuid.UUID(request.org_id),
                    site_id=uuid.UUID(request.site_id),
                    source="http_upload",
                )
            except ChainImportError as exc:
                return {"ok": False, "issues": [issue.to_dict() for issue in exc.issues]}
        return {"ok": True, "report": report.to_dict()}

    @app.get("/internal/matching/chain-relations/catalog")
    def catalog() -> dict[str, Any]:
        current = default_catalog()
        return {
            "version": current.version,
            "chain_nodes": list(current.chain_node_codes),
            "industry_codes": list(current.industry_codes),
        }

    return app


app = create_app()
