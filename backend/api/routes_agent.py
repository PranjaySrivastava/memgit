"""Ingestion and Demo AI Agent endpoints (Team C)."""

import json
from contextlib import closing
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.api.routes_memory import get_memory_engine
from backend.api.schemas import AgentResponse, IngestReport
from backend.core.agent import ask_agent
from backend.core.db import get_connection
from backend.core.engine import MemoryEngine
from backend.core.ingest import ingest_document

router = APIRouter(prefix="/api", tags=["agent"])

_FIXTURES_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "bad_docs"


class IngestRequest(BaseModel):
    """Request payload for POST /api/ingest."""

    uri: str
    content: str
    source_type: str = "document"


class AskRequest(BaseModel):
    """Request payload for POST /api/ask."""

    question: str


@router.post("/ingest", response_model=IngestReport)
def ingest_endpoint(
    payload: IngestRequest,
    engine: MemoryEngine = Depends(get_memory_engine),  # noqa: B008
) -> IngestReport:
    """Ingest a document or email through Team C's guardrail and fact extractor."""
    return ingest_document(
        engine=engine,
        uri=payload.uri,
        content=payload.content,
        source_type=payload.source_type,
    )


@router.post("/ask", response_model=AgentResponse)
def ask_endpoint(
    payload: AskRequest,
    engine: MemoryEngine = Depends(get_memory_engine),  # noqa: B008
) -> AgentResponse:
    """Ask the grounded Demo Agent a question and log an auditable action."""
    return ask_agent(engine=engine, question=payload.question)


@router.get("/actions")
def list_actions(
    engine: MemoryEngine = Depends(get_memory_engine),  # noqa: B008
) -> list[dict[str, Any]]:
    """List logged agent actions and whether they were flagged by a rollback."""
    with closing(get_connection(engine.db_path)) as conn:
        rows = conn.execute(
            """
            SELECT id, query, response, fact_ids_used, flagged_by_rollback, created_at
            FROM agent_actions
            ORDER BY id DESC
            """
        ).fetchall()

    actions: list[dict[str, Any]] = []
    for row in rows:
        actions.append(
            {
                "action_id": row["id"],
                "query": row["query"],
                "response": row["response"],
                "fact_ids_used": json.loads(row["fact_ids_used"]),
                "flagged": row["flagged_by_rollback"] is not None,
                "flagged_by_rollback": row["flagged_by_rollback"],
                "created_at": row["created_at"],
            }
        )
    return actions


@router.get("/scenarios")
def list_scenarios() -> list[dict[str, str]]:
    """Return sample Acme Corp scenario documents for the 1-click UI."""
    if not _FIXTURES_DIR.exists():
        return []

    scenarios: list[dict[str, str]] = []
    for path in sorted(_FIXTURES_DIR.iterdir()):
        if not path.is_file():
            continue
        source_type = "email" if path.suffix == ".eml" else "document"
        scenarios.append(
            {
                "uri": path.name,
                "source_type": source_type,
                "content": path.read_text(encoding="utf-8"),
            }
        )
    return scenarios


@router.get("/quarantine")
def list_quarantined(
    engine: MemoryEngine = Depends(get_memory_engine),  # noqa: B008
) -> list[dict[str, Any]]:
    """List facts held in quarantine awaiting human approval or rejection."""
    return engine.list_quarantined_facts()


@router.post("/quarantine/{fact_id}/approve")
def approve_quarantined_fact(
    fact_id: str,
    engine: MemoryEngine = Depends(get_memory_engine),  # noqa: B008
) -> dict[str, str]:
    """Approve a quarantined fact so it becomes active for agent queries."""
    try:
        return engine.resolve_quarantined_fact(fact_id, approve=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/quarantine/{fact_id}/reject")
def reject_quarantined_fact(
    fact_id: str,
    engine: MemoryEngine = Depends(get_memory_engine),  # noqa: B008
) -> dict[str, str]:
    """Reject a quarantined fact so it is revoked and never used by the agent."""
    try:
        return engine.resolve_quarantined_fact(fact_id, approve=False)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
