"""Tests for Team A security, snapshot, tamper-demo, reset, and baseline seeding endpoints."""

from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.api.main import app
from backend.api.routes_sec import (
    RestoreRequest,
    create_verified_snapshot,
    get_snapshots,
    read_log,
    reset_demo_workspace,
    restore_verified_snapshot,
    seed_baseline_if_empty,
    simulate_tamper,
    verify_log,
)
from backend.core.engine import MemoryEngine
from backend.core.log import LogStore


def test_security_routes_registered_on_app() -> None:
    """All security, snapshot, and demo endpoints are registered on FastAPI app."""
    paths = set(app.openapi()["paths"].keys())
    expected = {
        "/api/verify",
        "/api/log",
        "/api/snapshots",
        "/api/snapshot",
        "/api/snapshot/restore",
        "/api/demo/tamper",
        "/api/demo/reset",
    }
    assert expected.issubset(paths)


def test_seed_baseline_idempotent_and_creates_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """seed_baseline_if_empty populates Acme baseline + snapshot only when empty."""
    data_dir = tmp_path / ".memgit"
    monkeypatch.setenv("MEMGIT_DATA_DIR", str(data_dir))

    seeded = seed_baseline_if_empty(data_dir)
    assert seeded is not None
    assert seeded["facts_added"] >= 1
    assert seeded["snapshot_id"].startswith("snap_")

    # Second call must be a no-op so existing state is preserved
    assert seed_baseline_if_empty(data_dir) is None

    verify_res = verify_log()
    assert verify_res.valid is True
    assert verify_res.checked >= 3

    entries = read_log(limit=20)
    assert len(entries) == verify_res.checked
    assert any(e["op"] == "SNAPSHOT" for e in entries)


def test_tamper_demo_and_snapshot_restore_cycle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/demo/tamper breaks chain at exact seq, and restore recovers valid=True."""
    data_dir = tmp_path / ".memgit"
    monkeypatch.setenv("MEMGIT_DATA_DIR", str(data_dir))

    reset_res = reset_demo_workspace()
    assert reset_res["status"] == "reset"
    assert verify_log().valid is True

    # Add extra fact + create manual snapshot
    engine = MemoryEngine(db_path=data_dir / "memory.db", log_store=LogStore(data_dir))
    engine.add_source_and_facts(
        uri="memo.txt",
        source_type="document",
        content="Extra memo fact",
        facts=[{"claim": "Extra memo confirmed", "entity": "Acme"}],
    )
    snap = create_verified_snapshot()
    snaps = get_snapshots()
    assert snaps[0]["snapshot_id"] == snap["snapshot_id"]

    # Simulate 1-char tamper -> verify() fails while read_log() stays parseable
    tamper_res = simulate_tamper()
    assert tamper_res["tampered"] is True
    assert tamper_res["verify"]["valid"] is False
    assert tamper_res["broken_seq"] is not None
    assert len(read_log(limit=50)) > 0

    # Snapshot creation must refuse tampered log
    with pytest.raises(HTTPException) as exc_info:
        create_verified_snapshot()
    assert exc_info.value.status_code == 400

    # Restore latest snapshot -> chain intact again
    restored = restore_verified_snapshot(body=RestoreRequest())
    assert restored["snapshot_id"] == snap["snapshot_id"]
    assert verify_log().valid is True


def test_restore_rejects_path_traversal_and_empty_tamper_returns_400(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Path traversal snapshot IDs and tampering an empty workspace both return HTTP 400."""
    monkeypatch.setenv("MEMGIT_DATA_DIR", str(tmp_path / "empty"))

    with pytest.raises(HTTPException) as exc_tamper:
        simulate_tamper()
    assert exc_tamper.value.status_code == 400

    with pytest.raises(HTTPException) as exc_restore:
        restore_verified_snapshot(body=RestoreRequest(snapshot_id="../../etc/passwd"))
    assert exc_restore.value.status_code == 400
