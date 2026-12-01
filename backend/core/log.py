"""Team A: Append-only SHA-256 + Ed25519 hash-chained JSONL log and verification.

ROLE OWNER: Team A (Storage & Security)
HANDOFF TO: Team B (`LogStore.append()` and `LogStore.verify()`)

TODO CHECKLIST:
1. Implement `LogStore.append(op, payload)`:
   - Never modify existing lines in `data/.memgit/memory_log.jsonl`.
   - Compute `entry_hash = sha256_canonical({seq, timestamp, op, payload, prev_hash, key_id})`.
   - Sign `entry_hash` via `KeyManager.sign(...)`.
   - Write signed root hash to `data/.memgit/fingerprint.sig`.
2. Implement `LogStore.verify() -> VerifyResult`:
   - Check sequential `seq` (`1..N`), `prev_hash` links, recomputed `entry_hash`,
     Ed25519 signature, and `fingerprint.sig` match.
   - Changing even 1 character anywhere in the log MUST return `valid=False`
     with the exact `broken_seq`.
"""

from pathlib import Path
from typing import Any

from backend.api.schemas import VerifyResult


class LogStore:
    """Tamper-evident append-only JSONL log."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir

    def append(self, op: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Append a signed, hash-chained entry and return the stored entry dict."""
        raise NotImplementedError("Team A TODO: implement append-only log entry")

    def verify(self) -> VerifyResult:
        """Verify every hash link, Ed25519 signature, and fingerprint."""
        raise NotImplementedError("Team A TODO: implement 1-char tamper verification")

    def read_entries(self, limit: int = 100) -> list[dict[str, Any]]:
        """Return recent log entries for the Security Log viewer."""
        raise NotImplementedError("Team A TODO: implement log reader")
