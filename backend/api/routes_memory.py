"""Memory, provenance graph, blame, and rollback endpoints (Team B)."""

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["memory"])
