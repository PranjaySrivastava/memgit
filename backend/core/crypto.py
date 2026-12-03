"""Team A: Ed25519 key management, rotation, canonical hashing, and signed fingerprints.

ROLE OWNER: Team A (Storage & Security)
REVIEW RULE: Any change here requires 2 reviewers from different teams.
"""

import base64
import binascii
import hashlib
import json
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

REGISTRY_FILENAME = "registry.json"


def sha256_canonical(payload: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hex digest of a JSON-serializable dict."""
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class KeyManager:
    """Manages Ed25519 signing keys, rotation, and signature verification."""

    def __init__(self, keys_dir: Path) -> None:
        self.keys_dir = Path(keys_dir)
        self.keys_dir.mkdir(parents=True, exist_ok=True)
        self._registry_path = self.keys_dir / REGISTRY_FILENAME
        self._registry = self._load_or_init_registry()

    @property
    def active_key_id(self) -> str:
        """Return the currently active signing key identifier."""
        return str(self._registry["active_key_id"])

    def _load_or_init_registry(self) -> dict[str, Any]:
        if self._registry_path.is_file():
            return json.loads(self._registry_path.read_text(encoding="utf-8"))

        registry: dict[str, Any] = {
            "active_key_id": "",
            "next_version": 1,
            "keys": {},
        }
        self._registry = registry
        self._create_and_register_key()
        return self._registry

    def _save_registry(self) -> None:
        self._registry_path.write_text(
            json.dumps(self._registry, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def _create_and_register_key(self) -> str:
        version = int(self._registry["next_version"])
        key_id = f"key_v{version}"
        private_key = Ed25519PrivateKey.generate()
        public_key = private_key.public_key()

        pem_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        (self.keys_dir / f"{key_id}.pem").write_bytes(pem_bytes)

        raw_public = public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        self._registry["keys"][key_id] = base64.b64encode(raw_public).decode("ascii")
        self._registry["active_key_id"] = key_id
        self._registry["next_version"] = version + 1
        self._save_registry()
        return key_id

    def _load_private_key(self, key_id: str) -> Ed25519PrivateKey:
        pem_path = self.keys_dir / f"{key_id}.pem"
        loaded = serialization.load_pem_private_key(pem_path.read_bytes(), password=None)
        if not isinstance(loaded, Ed25519PrivateKey):
            raise TypeError(f"Expected Ed25519 private key for {key_id}")
        return loaded

    def sign(self, data: bytes) -> tuple[str, str]:
        """Sign data with the active Ed25519 key and return (key_id, base64_signature)."""
        key_id = self.active_key_id
        private_key = self._load_private_key(key_id)
        signature = private_key.sign(data)
        return key_id, base64.b64encode(signature).decode("ascii")

    def verify(self, key_id: str, data: bytes, signature_b64: str) -> bool:
        """Verify base64_signature against data using key_id's registered public key."""
        pub_b64 = self._registry.get("keys", {}).get(key_id)
        if not pub_b64:
            return False

        try:
            raw_public = base64.b64decode(pub_b64.encode("ascii"), validate=True)
            signature = base64.b64decode(signature_b64.encode("ascii"), validate=True)
            public_key = Ed25519PublicKey.from_public_bytes(raw_public)
            public_key.verify(signature, data)
            return True
        except (binascii.Error, ValueError, InvalidSignature):
            return False

    def rotate_key(self) -> str:
        """Generate a new Ed25519 keypair, set it active, and return the new key_id."""
        return self._create_and_register_key()


def write_fingerprint(
    fingerprint_path: Path,
    key_manager: KeyManager,
    seq: int,
    entry_hash: str,
    timestamp: str,
) -> dict[str, Any]:
    """Sign and persist the latest log tip fingerprint to fingerprint.sig."""
    body: dict[str, Any] = {
        "seq": seq,
        "entry_hash": entry_hash,
        "timestamp": timestamp,
    }
    digest = sha256_canonical(body).encode("utf-8")
    key_id, signature = key_manager.sign(digest)
    record = {**body, "key_id": key_id, "signature": signature}
    fingerprint_path.parent.mkdir(parents=True, exist_ok=True)
    fingerprint_path.write_text(json.dumps(record, indent=2, sort_keys=True), encoding="utf-8")
    return record


def verify_fingerprint(
    fingerprint_path: Path,
    key_manager: KeyManager,
    expected_seq: int | None = None,
    expected_hash: str | None = None,
) -> tuple[bool, str | None]:
    """Verify fingerprint.sig integrity, signature, and optional tip sequence/hash."""
    if not fingerprint_path.is_file():
        return False, "Missing fingerprint.sig file"

    try:
        record = json.loads(fingerprint_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        return False, f"Corrupted fingerprint.sig JSON: {exc}"

    required = {"seq", "entry_hash", "timestamp", "key_id", "signature"}
    if not isinstance(record, dict) or not required.issubset(record.keys()):
        return False, "Malformed fingerprint.sig fields"

    body = {
        "seq": record["seq"],
        "entry_hash": record["entry_hash"],
        "timestamp": record["timestamp"],
    }
    digest = sha256_canonical(body).encode("utf-8")
    if not key_manager.verify(str(record["key_id"]), digest, str(record["signature"])):
        return False, "Invalid Ed25519 signature on fingerprint.sig"

    if expected_seq is not None and record["seq"] != expected_seq:
        return False, f"Fingerprint seq mismatch: {record['seq']} != {expected_seq}"

    if expected_hash is not None and record["entry_hash"] != expected_hash:
        return False, "Fingerprint entry_hash mismatch"

    return True, None
