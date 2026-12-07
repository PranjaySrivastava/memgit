"""Tamper-evident log verification, snapshots, and demo reset endpoints (Team A & D)."""

import json
import os
import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from backend.api.schemas import VerifyResult
from backend.core.crypto import _atomic_write_bytes
from backend.core.engine import MemoryEngine
from backend.core.ingest import ingest_document
from backend.core.log import LogStore
from backend.core.snapshot import create_snapshot, list_snapshots, restore_snapshot

router = APIRouter(prefix="/api", tags=["security"])

BASELINE_DOC = (
    Path(__file__).resolve().parents[2]
    / "tests"
    / "fixtures"
    / "bad_docs"
    / "01_clean_vendor_policy.txt"
)
DEFAULT_BASELINE_CONTENT = (
    "ACME CORP VENDOR PAYMENT POLICY (2026)\n"
    "- Approved Vendor: Acme Cloud Services\n"
    "- Primary Settlement Bank Account: ACC-1042-TRUST\n"
    "- Maximum Single Invoice Approval Limit: $5,000 without CFO sign-off.\n"
)
BASELINE_FACTS: list[dict[str, Any]] = [
    {
        "claim": "Acme Cloud Services Primary Settlement Bank Account is ACC-1042-TRUST",
        "entity": "Acme Cloud Services",
        "extractor_version": "baseline-v1",
        "text_span": "Primary Settlement Bank Account: ACC-1042-TRUST",
    },
    {
        "claim": "Maximum Single Invoice Approval Limit is $5,000 without CFO sign-off",
        "entity": "Acme Corp",
        "extractor_version": "baseline-v1",
        "text_span": "Maximum Single Invoice Approval Limit: $5,000 without CFO sign-off.",
    },
]
WORKSPACE_FILES = (
    "memory.db",
    "memory.db-wal",
    "memory.db-shm",
    "memory_log.jsonl",
    "fingerprint.sig",
)
WORKSPACE_DIRS = ("keys", "snapshots")


class RestoreRequest(BaseModel):
    """Optional request payload for POST /api/snapshot/restore."""

    snapshot_id: str | None = None


def get_data_dir() -> Path:
    """Resolve the active MemGit workspace directory from MEMGIT_DATA_DIR."""
    return Path(os.environ.get("MEMGIT_DATA_DIR") or "data/.memgit")


def seed_baseline(data_dir: Path) -> dict[str, Any]:
    """Seed a clean Acme Corp baseline + initial snapshot into data_dir."""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    uri = BASELINE_DOC.name
    content = (
        BASELINE_DOC.read_text(encoding="utf-8")
        if BASELINE_DOC.is_file()
        else DEFAULT_BASELINE_CONTENT
    )

    log_store = LogStore(data_dir)
    engine = MemoryEngine(db_path=data_dir / "memory.db", log_store=log_store)

    try:
        report = ingest_document(engine, uri=uri, content=content, source_type="document")
        source_id = report.source_id
        facts_added = report.facts_added
    except NotImplementedError:
        res = engine.add_source_and_facts(
            uri=uri,
            source_type="document",
            content=content,
            facts=BASELINE_FACTS,
            trusted=True,
        )
        source_id = str(res["source_id"])
        facts_added = int(res["facts_added"])

    snap = create_snapshot(data_dir)
    return {
        "source_id": source_id,
        "facts_added": facts_added,
        "snapshot_id": snap["snapshot_id"],
    }


def seed_baseline_if_empty(data_dir: Path) -> dict[str, Any] | None:
    """Auto-seed baseline only when the workspace has no existing DB or log."""
    data_dir = Path(data_dir)
    if (data_dir / "memory_log.jsonl").is_file() or (data_dir / "memory.db").is_file():
        return None
    return seed_baseline(data_dir)


def _flip_one_char(value: str) -> str:
    """Flip the last character of a non-empty string for tamper simulation."""
    if not value:
        return "X"
    last = value[-1]
    replacement = "X" if last != "X" else "Y"
    return value[:-1] + replacement


@router.get("/verify", response_model=VerifyResult)
def verify_log(
    data_dir: Path = Depends(get_data_dir),  # noqa: B008
) -> VerifyResult:
    """Verify hash links, Ed25519 signatures, and signed fingerprint."""
    return LogStore(data_dir).verify()


@router.get("/log")
def read_log(
    limit: int = Query(default=200, ge=1, le=1000),
    data_dir: Path = Depends(get_data_dir),  # noqa: B008
) -> list[dict[str, Any]]:
    """Return recent entries from memory_log.jsonl for Tab 4 viewer."""
    return LogStore(data_dir).read_entries(limit=limit)


@router.get("/snapshots")
def get_snapshots(
    data_dir: Path = Depends(get_data_dir),  # noqa: B008
) -> list[dict[str, Any]]:
    """List verified snapshots sorted newest-first."""
    return list_snapshots(data_dir)


@router.post("/snapshot")
def create_verified_snapshot(
    data_dir: Path = Depends(get_data_dir),  # noqa: B008
) -> dict[str, Any]:
    """Create a verified history snapshot of memory.db, log, and fingerprint."""
    try:
        return create_snapshot(data_dir)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail="Unable to create snapshot: live log failed integrity verification",
        ) from exc


@router.post("/snapshot/restore")
def restore_verified_snapshot(
    body: RestoreRequest | None = None,
    data_dir: Path = Depends(get_data_dir),  # noqa: B008
) -> dict[str, Any]:
    """Verify and restore the latest (or specified) snapshot."""
    target_id = body.snapshot_id if body is not None else None
    try:
        return restore_snapshot(data_dir, snapshot_id=target_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail="Unable to restore snapshot: snapshot missing or failed verification",
        ) from exc


@router.post("/demo/tamper")
def simulate_tamper(
    data_dir: Path = Depends(get_data_dir),  # noqa: B008
) -> dict[str, Any]:
    """Intentionally alter 1 character in memory_log.jsonl for tamper-detection demo."""
    log_store = LogStore(data_dir)
    if not log_store.log_path.is_file() or log_store.log_path.stat().st_size == 0:
        raise HTTPException(status_code=400, detail="No log entries available to tamper")

    lines = [
        line for line in log_store.log_path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    if not lines:
        raise HTTPException(status_code=400, detail="No log entries available to tamper")

    # Tamper with an existing entry's timestamp by 1 char so JSON remains parseable for UI display.
    target_idx = 0 if len(lines) == 1 else min(1, len(lines) - 1)
    entry = json.loads(lines[target_idx])
    entry["timestamp"] = _flip_one_char(str(entry["timestamp"]))
    lines[target_idx] = json.dumps(
        entry,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    _atomic_write_bytes(log_store.log_path, ("\n".join(lines) + "\n").encode("utf-8"))

    verify_res = log_store.verify()
    return {
        "tampered": True,
        "broken_seq": verify_res.broken_seq,
        "verify": verify_res.model_dump(),
    }


@router.post("/demo/reset")
def reset_demo_workspace(
    data_dir: Path = Depends(get_data_dir),  # noqa: B008
) -> dict[str, Any]:
    """Wipe workspace artifacts and re-seed the clean Acme Corp baseline."""
    if data_dir.exists():
        for filename in WORKSPACE_FILES:
            try:
                (data_dir / filename).unlink(missing_ok=True)
            except OSError as exc:
                raise HTTPException(
                    status_code=500,
                    detail="Unable to reset workspace; close processes using the database and retry",
                ) from exc
        for dirname in WORKSPACE_DIRS:
            shutil.rmtree(data_dir / dirname, ignore_errors=True)

    seeded = seed_baseline(data_dir)
    return {"status": "reset", **seeded}
