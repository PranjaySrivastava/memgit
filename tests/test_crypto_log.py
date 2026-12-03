"""Team A tests: Ed25519 signing, key rotation, fingerprint verification, and log tampering."""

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
