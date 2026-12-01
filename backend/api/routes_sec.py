"""Tamper-evident log verification, snapshots, and demo reset endpoints (Team A & D).

TODO CHECKLIST (Team A & D):
- GET  /api/verify           -> Return `VerifyResult` from `LogStore.verify()`.
- GET  /api/log              -> Return recent `memory_log.jsonl` entries for Tab 4 viewer.
- POST /api/snapshot         -> Create verified snapshot via `snapshot.create_snapshot()`.
- POST /api/snapshot/restore -> Restore latest/specified snapshot via `snapshot.restore_snapshot()`.
- POST /api/demo/tamper      -> Intentionally flip 1 character in `memory_log.jsonl` for demo.
- POST /api/demo/reset       -> Reset `data/.memgit/` to clean pre-seeded Acme Corp baseline.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["security"])
