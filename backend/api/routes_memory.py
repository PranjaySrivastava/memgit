"""Memory, provenance graph, blame, and rollback endpoints (Team B).

TODO CHECKLIST (Team B):
- GET  /api/graph           -> Return nodes (sources, facts, actions) & edges for React Flow.
- GET  /api/facts           -> List active/revoked facts with source IDs.
- GET  /api/blame/{fact_id} -> Return `BlameTrace` from `MemoryEngine.blame()`.
- POST /api/rollback        -> Accept `{source_id, preview}` and return `RollbackDiff`.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["memory"])
