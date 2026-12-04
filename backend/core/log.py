"""Team A: Append-only SHA-256 + Ed25519 hash-chained JSONL log and verification.

ROLE OWNER: Team A (Storage & Security)
HANDOFF TO: Team B (`LogStore.append()` and `LogStore.verify()`)
"""

import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend.api.schemas import VerifyResult
from backend.core.crypto import (
    KeyManager,
    sha256_canonical,
    verify_fingerprint,
    write_fingerprint,
)

GENESIS_PREV_HASH = "0" * 64
REQUIRED_ENTRY_FIELDS = frozenset(
    {"seq", "timestamp", "op", "payload", "prev_hash", "entry_hash", "key_id", "signature"}
)


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format with Z suffix."""
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class LogStore:
    """Thread-safe, tamper-evident append-only JSONL log."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.data_dir / "memory_log.jsonl"
        self.fingerprint_path = self.data_dir / "fingerprint.sig"
        self.key_manager = KeyManager(self.data_dir / "keys")
        self._lock = threading.RLock()

    def _read_last_tip(self) -> tuple[int, str]:
        """Return (seq, entry_hash) of the last log entry, or (0, GENESIS_PREV_HASH)."""
        if not self.log_path.is_file() or self.log_path.stat().st_size == 0:
            return 0, GENESIS_PREV_HASH

        size = self.log_path.stat().st_size
        with self.log_path.open("rb") as handle:
            seek_pos = max(0, size - 16384)
            handle.seek(seek_pos)
            raw_chunk = handle.read().rstrip(b"\r\n")
            last_nl = raw_chunk.rfind(b"\n")
            if seek_pos > 0 and last_nl == -1:
                handle.seek(0)
                raw_chunk = handle.read().rstrip(b"\r\n")
                last_nl = raw_chunk.rfind(b"\n")

        last_line_bytes = raw_chunk[last_nl + 1 :] if last_nl != -1 else raw_chunk
        if not last_line_bytes.strip():
            return 0, GENESIS_PREV_HASH
        last_entry = json.loads(last_line_bytes.decode("utf-8"))
        return int(last_entry["seq"]), str(last_entry["entry_hash"])

    def append(self, op: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Append a signed, hash-chained entry and return the stored entry dict."""
        with self._lock:
            prev_seq, prev_hash = self._read_last_tip()
            seq = prev_seq + 1
            timestamp = _utc_now_iso()

            with self.key_manager._lock:
                key_id = self.key_manager.active_key_id
                body: dict[str, Any] = {
                    "seq": seq,
                    "timestamp": timestamp,
                    "op": op,
                    "payload": payload,
                    "prev_hash": prev_hash,
                    "key_id": key_id,
                }
                entry_hash = sha256_canonical(body)
                signed_key_id, signature = self.key_manager.sign(entry_hash.encode("utf-8"))
                if signed_key_id != key_id:
                    raise RuntimeError("Active key changed unexpectedly during signing")

            entry: dict[str, Any] = {
                **body,
                "entry_hash": entry_hash,
                "signature": signature,
            }
            serialized = json.dumps(
                entry,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            )

            with self.log_path.open("a", encoding="utf-8") as handle:
                handle.write(serialized + "\n")
                handle.flush()
                os.fsync(handle.fileno())

            write_fingerprint(
                fingerprint_path=self.fingerprint_path,
                key_manager=self.key_manager,
                seq=seq,
                entry_hash=entry_hash,
                timestamp=timestamp,
            )
            return entry

    def _validate_entry(
        self,
        raw_line: str,
        expected_seq: int,
        expected_prev_hash: str,
        checked: int,
    ) -> tuple[dict[str, Any] | None, VerifyResult | None]:
        """Validate a single JSONL line; return (entry, None) or (None, VerifyResult)."""
        if not raw_line:
            return None, VerifyResult(
                valid=False,
                checked=checked,
                broken_seq=expected_seq,
                error="Blank or malformed log line",
            )

        try:
            entry = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            return None, VerifyResult(
                valid=False,
                checked=checked,
                broken_seq=expected_seq,
                error=f"Corrupted JSON at seq {expected_seq}: {exc}",
            )

        if not isinstance(entry, dict) or not REQUIRED_ENTRY_FIELDS.issubset(entry.keys()):
            return None, VerifyResult(
                valid=False,
                checked=checked,
                broken_seq=expected_seq,
                error=f"Missing required log fields at seq {expected_seq}",
            )

        if entry["seq"] != expected_seq:
            return None, VerifyResult(
                valid=False,
                checked=checked,
                broken_seq=expected_seq,
                error=f"Sequence mismatch: expected {expected_seq}, got {entry['seq']}",
            )

        if entry["prev_hash"] != expected_prev_hash:
            return None, VerifyResult(
                valid=False,
                checked=checked,
                broken_seq=expected_seq,
                error=f"Broken prev_hash chain at seq {expected_seq}",
            )

        body = {
            "seq": entry["seq"],
            "timestamp": entry["timestamp"],
            "op": entry["op"],
            "payload": entry["payload"],
            "prev_hash": entry["prev_hash"],
            "key_id": entry["key_id"],
        }
        recomputed_hash = sha256_canonical(body)
        if entry["entry_hash"] != recomputed_hash:
            return None, VerifyResult(
                valid=False,
                checked=checked,
                broken_seq=expected_seq,
                error=f"Entry hash mismatch (tampered content) at seq {expected_seq}",
            )

        sig_ok = self.key_manager.verify(
            str(entry["key_id"]),
            recomputed_hash.encode("utf-8"),
            str(entry["signature"]),
        )
        if not sig_ok:
            return None, VerifyResult(
                valid=False,
                checked=checked,
                broken_seq=expected_seq,
                error=f"Invalid Ed25519 signature at seq {expected_seq}",
            )

        return entry, None

    def verify(self) -> VerifyResult:
        """Verify every hash link, Ed25519 signature, and fingerprint."""
        with self._lock:
            if not self.log_path.is_file() or self.log_path.stat().st_size == 0:
                if self.fingerprint_path.is_file():
                    return VerifyResult(
                        valid=False,
                        checked=0,
                        broken_seq=1,
                        error="Log is empty or missing while fingerprint.sig exists",
                    )
                return VerifyResult(valid=True, checked=0)

            lines = self.log_path.read_text(encoding="utf-8").splitlines()
            expected_seq = 1
            expected_prev_hash = GENESIS_PREV_HASH
            checked = 0

            for raw_line in lines:
                entry, failure = self._validate_entry(
                    raw_line=raw_line,
                    expected_seq=expected_seq,
                    expected_prev_hash=expected_prev_hash,
                    checked=checked,
                )
                if failure is not None:
                    return failure
                assert entry is not None
                checked += 1
                expected_prev_hash = str(entry["entry_hash"])
                expected_seq += 1

            fp_ok, fp_err = verify_fingerprint(
                fingerprint_path=self.fingerprint_path,
                key_manager=self.key_manager,
                expected_seq=checked,
                expected_hash=expected_prev_hash,
            )
            if not fp_ok:
                return VerifyResult(
                    valid=False,
                    checked=checked,
                    broken_seq=checked if checked > 0 else 1,
                    error=fp_err,
                )

            return VerifyResult(valid=True, checked=checked)

    def read_entries(self, limit: int = 100) -> list[dict[str, Any]]:
        """Return recent log entries for the Security Log viewer."""
        if limit <= 0 or not self.log_path.is_file():
            return []

        with self._lock:
            lines = [
                line
                for line in self.log_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            selected = lines[-limit:]
            return [json.loads(line) for line in selected]
