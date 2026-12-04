"""Memory, provenance graph, blame, and rollback endpoints."""

import json
import os
from contextlib import closing
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from backend.api.schemas import BlameTrace, RollbackDiff
from backend.core.db import get_connection
from backend.core.engine import MemoryEngine
from backend.core.log import LogStore

router = APIRouter(prefix="/api", tags=["memory"])


class RollbackRequest(BaseModel):
    """Request payload for POST /api/rollback."""

    source_id: str
    preview: bool = True


def get_memory_engine() -> MemoryEngine:
    """Provide a MemoryEngine instance wired to LogStore from MEMGIT_DATA_DIR."""
    data_dir = Path(os.environ.get("MEMGIT_DATA_DIR", "data/.memgit"))
    return MemoryEngine(db_path=data_dir / "memory.db", log_store=LogStore(data_dir))


@router.get("/graph")
def get_provenance_graph(
    engine: MemoryEngine = Depends(get_memory_engine),  # noqa: B008
) -> dict[str, Any]:
    """Return nodes (sources, facts, actions) and edges for React Flow."""
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    with closing(get_connection(engine.db_path)) as conn:
        sources = conn.execute(
            "SELECT id, uri, source_type, trusted, status, created_at FROM sources ORDER BY id ASC"
        ).fetchall()
        for src in sources:
            nodes.append(
                {
                    "id": str(src["id"]),
                    "type": "source",
                    "data": {
                        "label": str(src["uri"]),
                        "source_type": str(src["source_type"]),
                        "trusted": bool(src["trusted"]),
                        "status": str(src["status"]),
                        "created_at": str(src["created_at"]),
                    },
                }
            )

        facts = conn.execute(
            """
            SELECT id, claim, entity, extractor_version, text_span, status, created_at
            FROM facts ORDER BY id ASC
            """
        ).fetchall()
        for fact in facts:
            nodes.append(
                {
                    "id": str(fact["id"]),
                    "type": "fact",
                    "data": {
                        "label": str(fact["claim"]),
                        "entity": fact["entity"],
                        "extractor_version": str(fact["extractor_version"]),
                        "text_span": str(fact["text_span"]),
                        "status": str(fact["status"]),
                        "created_at": str(fact["created_at"]),
                    },
                }
            )

        deps = conn.execute(
            "SELECT id, fact_id, parent_fact_id, source_id, status FROM fact_dependencies ORDER BY id ASC"
        ).fetchall()
        for dep in deps:
            src_node = str(dep["parent_fact_id"] or dep["source_id"])
            edges.append(
                {
                    "id": f"dep-{dep['id']}",
                    "source": src_node,
                    "target": str(dep["fact_id"]),
                    "data": {"status": str(dep["status"]), "source_id": str(dep["source_id"])},
                }
            )

        actions = conn.execute(
            """
            SELECT id, query, response, fact_ids_used, flagged_by_rollback, created_at
            FROM agent_actions ORDER BY id ASC
            """
        ).fetchall()
        for act in actions:
            used_facts = json.loads(str(act["fact_ids_used"]))
            nodes.append(
                {
                    "id": str(act["id"]),
                    "type": "action",
                    "data": {
                        "label": str(act["query"]),
                        "response": str(act["response"]),
                        "flagged_by_rollback": act["flagged_by_rollback"],
                        "created_at": str(act["created_at"]),
                    },
                }
            )
            for fid in used_facts:
                edges.append(
                    {
                        "id": f"act-{act['id']}-{fid}",
                        "source": str(fid),
                        "target": str(act["id"]),
                        "data": {"status": "flagged" if act["flagged_by_rollback"] else "active"},
                    }
                )

    return {"nodes": nodes, "edges": edges}


@router.get("/facts")
def list_facts(
    status: str | None = Query(default=None),
    engine: MemoryEngine = Depends(get_memory_engine),  # noqa: B008
) -> list[dict[str, Any]]:
    """List active and/or revoked facts along with their linked source IDs."""
    with closing(get_connection(engine.db_path)) as conn:
        if status:
            rows = conn.execute(
                """
                SELECT id, claim, entity, extractor_version, text_span,
                       span_start, span_end, status, created_at
                FROM facts WHERE status = ? ORDER BY id ASC
                """,
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, claim, entity, extractor_version, text_span,
                       span_start, span_end, status, created_at
                FROM facts ORDER BY id ASC
                """
            ).fetchall()

        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            src_rows = conn.execute(
                "SELECT DISTINCT source_id FROM fact_dependencies WHERE fact_id = ? ORDER BY source_id ASC",
                (item["id"],),
            ).fetchall()
            item["source_ids"] = [str(r["source_id"]) for r in src_rows]
            result.append(item)
    return result


@router.get("/blame/{fact_id}", response_model=BlameTrace)
def blame_fact(
    fact_id: str,
    engine: MemoryEngine = Depends(get_memory_engine),  # noqa: B008
) -> BlameTrace:
    """Return full provenance trace for a fact in < 100ms."""
    return engine.blame(fact_id)


@router.post("/rollback", response_model=RollbackDiff)
def rollback_source(
    body: RollbackRequest,
    engine: MemoryEngine = Depends(get_memory_engine),  # noqa: B008
) -> RollbackDiff:
    """Preview or execute surgical rollback for a source."""
    try:
        return engine.rollback(body.source_id, preview=body.preview)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
