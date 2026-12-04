"""Team A tests: Ed25519 signing, key rotation, fingerprint verification, and log tampering."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from backend.core.crypto import (
    KeyManager,
    sha256_canonical,
    verify_fingerprint,
    write_fingerprint,
)


def test_sha256_canonical_deterministic_and_sensitive() -> None:
    """Canonical SHA-256 ignores dict key order and detects 1-character changes."""
    a = {"fact": "ACC-1042-TRUST", "seq": 1, "meta": {"b": 2, "a": 1}}
    b = {"meta": {"a": 1, "b": 2}, "seq": 1, "fact": "ACC-1042-TRUST"}
    c = {"fact": "ACC-1042-TRUSU", "seq": 1, "meta": {"b": 2, "a": 1}}

    assert sha256_canonical(a) == sha256_canonical(b)
    assert len(sha256_canonical(a)) == 64
    assert sha256_canonical(a) != sha256_canonical(c)


def test_key_manager_sign_verify_and_reject_tampering(tmp_path: Path) -> None:
    """KeyManager generates key_v1, signs bytes, and rejects altered data or bad signatures."""
    km = KeyManager(tmp_path / "keys")
    assert km.active_key_id == "key_v1"

    payload = b"entry_hash_abc123"
    key_id, sig = km.sign(payload)

    assert key_id == "key_v1"
    assert km.verify(key_id, payload, sig) is True
    assert km.verify(key_id, b"entry_hash_abc124", sig) is False
    assert km.verify(key_id, payload, "not-valid-base64!") is False
    assert km.verify("unknown_key", payload, sig) is False


def test_key_rotation_keeps_old_entries_valid(tmp_path: Path) -> None:
    """Rotating to key_v2 keeps signatures created under key_v1 verifiable."""
    keys_dir = tmp_path / "keys"
    km = KeyManager(keys_dir)

    old_msg = b"genesis-entry"
    old_key_id, old_sig = km.sign(old_msg)
    assert old_key_id == "key_v1"

    new_key_id = km.rotate_key()
    assert new_key_id == "key_v2"
    assert km.active_key_id == "key_v2"

    new_msg = b"post-rotation-entry"
    signed_key_id, new_sig = km.sign(new_msg)
    assert signed_key_id == "key_v2"

    # Reload from disk to confirm registry.json persistence
    reloaded = KeyManager(keys_dir)
    assert reloaded.active_key_id == "key_v2"
    assert reloaded.verify(old_key_id, old_msg, old_sig) is True
    assert reloaded.verify(new_key_id, new_msg, new_sig) is True


def test_fingerprint_write_verify_and_tamper_detection(tmp_path: Path) -> None:
    """Signed fingerprint.sig passes verification and fails on 1-char alteration."""
    km = KeyManager(tmp_path / "keys")
    fp_path = tmp_path / "fingerprint.sig"

    write_fingerprint(
        fingerprint_path=fp_path,
        key_manager=km,
        seq=5,
        entry_hash="deadbeef" * 8,
        timestamp="2026-12-03T05:50:00Z",
    )

    ok, err = verify_fingerprint(fp_path, km, expected_seq=5, expected_hash="deadbeef" * 8)
    assert ok is True
    assert err is None

    ok_seq, err_seq = verify_fingerprint(fp_path, km, expected_seq=6)
    assert ok_seq is False
    assert err_seq is not None and "seq mismatch" in err_seq

    # Tamper with 1 character in the persisted entry_hash
    raw = fp_path.read_text(encoding="utf-8")
    tampered = raw.replace("deadbeef", "deadbeee", 1)
    fp_path.write_text(tampered, encoding="utf-8")

    ok_tampered, err_tampered = verify_fingerprint(fp_path, km)
    assert ok_tampered is False
    assert err_tampered is not None and "Invalid Ed25519 signature" in err_tampered


def test_private_key_permissions_and_atomic_writes(tmp_path: Path) -> None:
    """Private keys use 0600 mode on POSIX and atomic writes leave no temp files."""
    keys_dir = tmp_path / "keys"
    km = KeyManager(keys_dir)
    pem_path = keys_dir / "key_v1.pem"
    assert pem_path.is_file()

    if os.name != "nt":
        assert (pem_path.stat().st_mode & 0o777) == 0o600

    fp_path = tmp_path / "fingerprint.sig"
    write_fingerprint(fp_path, km, seq=1, entry_hash="ab" * 32, timestamp="2026-12-04T10:20:00Z")

    assert list(keys_dir.glob("*.tmp")) == []
    assert list(tmp_path.glob("*.tmp")) == []


def test_key_caching_and_concurrent_sign_rotate(tmp_path: Path) -> None:
    """In-memory key cache works and concurrent sign/rotate/fingerprint calls stay valid."""
    km = KeyManager(tmp_path / "keys")
    fp_path = tmp_path / "fingerprint.sig"

    # Prime cache, then confirm cached key signs/verifies cleanly
    k1, s1 = km.sign(b"cached-msg")
    assert km.verify(k1, b"cached-msg", s1) is True
    assert k1 in km._private_key_cache
    assert k1 in km._public_key_cache

    def worker(idx: int) -> bool:
        if idx % 5 == 0:
            km.rotate_key()
        msg = f"entry-{idx}".encode()
        kid, sig = km.sign(msg)
        write_fingerprint(
            fp_path,
            km,
            seq=idx + 1,
            entry_hash=f"{idx:064x}",
            timestamp="2026-12-04T10:20:00Z",
        )
        return km.verify(kid, msg, sig)

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(worker, range(20)))

    assert all(results)
    ok, err = verify_fingerprint(fp_path, km)
    assert ok is True
    assert err is None
