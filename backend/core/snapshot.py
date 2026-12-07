"""Team A: Verified history snapshot creation and restoration.

ROLE OWNER: Team A (Storage & Security)
"""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend.core.crypto import KeyManager, _atomic_write_bytes, sha256_canonical
from backend.core.log import LogStore

SNAPSHOT_FILES = ("memory_log.jsonl", "fingerprint.sig", "memory.db")


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format with Z suffix."""
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _sha256_bytes(data: bytes) -> str:
    """Return hex SHA-256 digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def _checkpoint_sqlite_wal(db_path: Path) -> None:
    """Flush SQLite WAL frames into the main database file before snapshotting."""
    if not db_path.is_file():
        return
    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")


def _snapshot_sort_key(path: Path) -> tuple[int, str]:
    """Sort snap_<seq> directories numerically by sequence."""
    suffix = path.name.removeprefix("snap_")
    if suffix.isdigit():
        return int(suffix), path.name
    return -1, path.name


def list_snapshots(data_dir: Path) -> list[dict[str, Any]]:
    """Return verified snapshot metadata sorted newest-first."""
    snapshots_dir = Path(data_dir) / "snapshots"
    if not snapshots_dir.is_dir():
        return []

    dirs = sorted(
        (d for d in snapshots_dir.iterdir() if d.is_dir() and d.name.startswith("snap_")),
        key=_snapshot_sort_key,
        reverse=True,
    )
    items: list[dict[str, Any]] = []
    for snap_dir in dirs:
        manifest_path = snap_dir / "manifest.json"
        if not manifest_path.is_file():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        items.append(
            {
                "snapshot_id": str(manifest.get("snapshot_id", snap_dir.name)),
                "seq": int(manifest.get("seq", 0)),
                "created_at": str(manifest.get("created_at", "")),
                "files": sorted(manifest.get("files", {}).keys()),
                "manifest_hash": str(manifest.get("manifest_hash", "")),
            }
        )
    return items


def create_snapshot(data_dir: Path) -> dict[str, Any]:
    """Verify live log, log a SNAPSHOT entry, and archive files with a signed manifest."""
    data_dir = Path(data_dir)
    log_store = LogStore(data_dir)
    with log_store._lock:
        verify_res = log_store.verify()
        if not verify_res.valid:
            raise ValueError(f"Cannot snapshot tampered log: {verify_res.error}")

        _checkpoint_sqlite_wal(data_dir / "memory.db")

        # Reserve sequence ID under log_store._lock so folder and entry seq always match.
        prev_seq, _ = log_store._read_last_tip()
        target_seq = prev_seq + 1
        snapshot_id = f"snap_{target_seq}"
        entry = log_store.append("SNAPSHOT", {"snapshot_id": snapshot_id, "seq": target_seq})

        snap_dir = data_dir / "snapshots" / snapshot_id
        snap_dir.mkdir(parents=True, exist_ok=True)

        file_hashes: dict[str, str] = {}
        for filename in SNAPSHOT_FILES:
            src = data_dir / filename
            if src.is_file():
                raw = src.read_bytes()
                _atomic_write_bytes(snap_dir / filename, raw)
                file_hashes[filename] = _sha256_bytes(raw)

    created_at = _utc_now_iso()
    manifest_body: dict[str, Any] = {
        "snapshot_id": snapshot_id,
        "seq": int(entry["seq"]),
        "created_at": created_at,
        "files": file_hashes,
    }
    manifest_hash = sha256_canonical(manifest_body)
    key_id, signature = log_store.key_manager.sign(manifest_hash.encode("utf-8"))
    manifest = {
        **manifest_body,
        "manifest_hash": manifest_hash,
        "key_id": key_id,
        "signature": signature,
    }
    _atomic_write_bytes(
        snap_dir / "manifest.json",
        json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8"),
    )

    return {
        "snapshot_id": snapshot_id,
        "seq": int(entry["seq"]),
        "created_at": created_at,
        "files": sorted(file_hashes.keys()),
        "manifest_hash": manifest_hash,
    }


def _resolve_snapshot_dir(snapshots_dir: Path, snapshot_id: str | None) -> Path:
    if snapshot_id is not None:
        if not re.fullmatch(r"snap_\d+", snapshot_id):
            raise ValueError(f"Invalid snapshot ID: {snapshot_id}")
        base = snapshots_dir.resolve()
        snap_dir = (base / snapshot_id).resolve()
        if not snap_dir.is_relative_to(base) or not snap_dir.is_dir():
            raise ValueError(f"Snapshot not found: {snapshot_id}")
        return snap_dir

    if not snapshots_dir.is_dir():
        raise ValueError("No snapshots available to restore")

    candidates = sorted(
        (d for d in snapshots_dir.iterdir() if d.is_dir() and d.name.startswith("snap_")),
        key=_snapshot_sort_key,
    )
    if not candidates:
        raise ValueError("No snapshots available to restore")
    return candidates[-1]


def restore_snapshot(data_dir: Path, snapshot_id: str | None = None) -> dict[str, Any]:
    """Verify snapshot manifest & file hashes, then atomically restore live state."""
    data_dir = Path(data_dir)
    snap_dir = _resolve_snapshot_dir(data_dir / "snapshots", snapshot_id)
    manifest_path = snap_dir / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"Corrupted snapshot {snap_dir.name}: missing manifest.json")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(f"Corrupted snapshot {snap_dir.name}: {exc}") from exc

    required = {"snapshot_id", "seq", "created_at", "files", "manifest_hash", "key_id", "signature"}
    if not isinstance(manifest, dict) or not required.issubset(manifest.keys()):
        raise ValueError(f"Corrupted snapshot {snap_dir.name}: invalid manifest schema")

    manifest_body = {
        "snapshot_id": manifest["snapshot_id"],
        "seq": manifest["seq"],
        "created_at": manifest["created_at"],
        "files": manifest["files"],
    }
    expected_manifest_hash = sha256_canonical(manifest_body)
    if manifest["manifest_hash"] != expected_manifest_hash:
        raise ValueError(f"Corrupted snapshot {snap_dir.name}: manifest hash mismatch")

    key_manager = KeyManager(data_dir / "keys")
    if not key_manager.verify(
        str(manifest["key_id"]),
        expected_manifest_hash.encode("utf-8"),
        str(manifest["signature"]),
    ):
        raise ValueError(f"Corrupted snapshot {snap_dir.name}: invalid manifest signature")

    staged_files: dict[str, bytes] = {}
    files_map = manifest["files"]
    for filename, expected_hash in files_map.items():
        snap_file = snap_dir / filename
        if not snap_file.is_file():
            raise ValueError(f"Corrupted snapshot {snap_dir.name}: missing {filename}")
        raw = snap_file.read_bytes()
        if _sha256_bytes(raw) != expected_hash:
            raise ValueError(f"Corrupted snapshot {snap_dir.name}: hash mismatch on {filename}")
        staged_files[filename] = raw

    # Remove stale SQLite WAL/SHM files before restoring memory.db
    if "memory.db" in staged_files:
        for sidecar in ("memory.db-wal", "memory.db-shm"):
            (data_dir / sidecar).unlink(missing_ok=True)

    for filename, raw in staged_files.items():
        _atomic_write_bytes(data_dir / filename, raw)

    post_verify = LogStore(data_dir).verify()
    if not post_verify.valid:
        raise ValueError(f"Restored snapshot failed log verification: {post_verify.error}")

    return {
        "snapshot_id": str(manifest["snapshot_id"]),
        "seq": int(manifest["seq"]),
        "restored_files": sorted(staged_files.keys()),
        "status": "restored",
    }
