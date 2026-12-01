"""Team A: Ed25519 key management, rotation, canonical hashing, and signed fingerprints.

ROLE OWNER: Team A (Storage & Security)
REVIEW RULE: Any change here requires 2 reviewers from different teams.

TODO CHECKLIST:
1. KeyManager:
   - Generate Ed25519 keypair into `data/.memgit/keys/<key_id>.pem`.
   - Maintain `registry.json` (`active_key_id` + public keys map for old entries).
   - Implement `rotate_key()` to switch to a new active key without invalidating history.
2. Canonical Hashing & Signatures:
   - `sha256_canonical(obj)` using `json.dumps(obj, sort_keys=True, separators=(",", ":"))`.
   - `sign_bytes()` and `verify_bytes()` using `cryptography` Ed25519.
3. Fingerprint Publishing:
   - `write_fingerprint()` / `verify_fingerprint()` for `data/.memgit/fingerprint.sig`.
"""

from pathlib import Path
from typing import Any


class KeyManager:
    """Manages Ed25519 signing keys, rotation, and signed log fingerprints."""

    def __init__(self, keys_dir: Path) -> None:
        self.keys_dir = keys_dir

    def sign(self, data: bytes) -> tuple[str, str]:
        """Return (key_id, base64_signature) for the given bytes."""
        raise NotImplementedError("Team A TODO: implement Ed25519 signing")

    def verify(self, key_id: str, data: bytes, signature_b64: str) -> bool:
        """Verify base64_signature against data using key_id's public key."""
        raise NotImplementedError("Team A TODO: implement Ed25519 verification")

    def rotate_key(self) -> str:
        """Generate a new Ed25519 keypair, mark it active, and return new key_id."""
        raise NotImplementedError("Team A TODO: implement key rotation")


def sha256_canonical(payload: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hex digest of a JSON-serializable dict."""
    raise NotImplementedError("Team A TODO: implement canonical SHA-256")
