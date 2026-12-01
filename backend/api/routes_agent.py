"""Ingestion and Demo AI Agent endpoints (Team C).

TODO CHECKLIST (Team C):
- POST /api/ingest    -> Accept `{uri, content, source_type}` and return `IngestReport`.
- POST /api/ask       -> Accept `{question}` and return `AgentResponse`.
- GET  /api/actions   -> List logged agent actions and whether they are flagged.
- GET  /api/scenarios -> Return sample Acme Corp docs (`tests/fixtures/bad_docs/`) for 1-click UI.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["agent"])
