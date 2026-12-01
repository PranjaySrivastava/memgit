"""Team A: Verified history snapshot creation and restoration.

ROLE OWNER: Team A (Storage & Security)

TODO CHECKLIST:
1. `create_snapshot(data_dir)`:
   - Copy `memory.db`, `memory_log.jsonl`, and `fingerprint.sig` into
     `data/.memgit/snapshots/snap_<seq>/` with a SHA-256 manifest.
   - Log a `SNAPSHOT` entry via `LogStore.append()`.
2. `restore_snapshot(data_dir, snapshot_id=None)`:
   - Verify manifest hashes before restoring so corrupted snapshots are rejected.
   - Restore DB, log, and fingerprint atomically.
"""

from pathlib import Path


def create_snapshot(data_dir: Path) -> dict[str, str]:
    """Create a verified snapshot and return snapshot metadata."""
    raise NotImplementedError("Team A TODO: implement snapshot creation")


def restore_snapshot(data_dir: Path, snapshot_id: str | None = None) -> dict[str, str]:
    """Verify and restore the latest (or specified) snapshot."""
    raise NotImplementedError("Team A TODO: implement snapshot restore")
