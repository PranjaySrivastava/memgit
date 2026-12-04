"""Team A tests: Ed25519 signing, key rotation, fingerprint verification, and log tampering."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from backend.core.crypto import (
    KeyManager,
    sha256_canonical,
    verify_fingerprint,
    write_fingerprint,
)
from backend.core.engine import MemoryEngine
from backend.core.log import GENESIS_PREV_HASH, LogStore
from backend.core.snapshot import create_snapshot, list_snapshots, restore_snapshot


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


def test_log_store_append_read_and_verify(tmp_path: Path) -> None:
    """LogStore chains entries from genesis and verifies cleanly."""
    store = LogStore(tmp_path / ".memgit")
    assert store.verify().valid is True
    assert store.verify().checked == 0

    e1 = store.append("ADD_SOURCE", {"source_id": "SRC-001", "uri": "policy.txt"})
    e2 = store.append("ADD_FACT", {"fact_id": "FACT-001", "claim": "ACC-1042-TRUST"})
    e3 = store.append("ROLLBACK", {"source_id": "SRC-002"})

    assert e1["seq"] == 1
    assert e1["prev_hash"] == GENESIS_PREV_HASH
    assert e2["seq"] == 2
    assert e2["prev_hash"] == e1["entry_hash"]
    assert e3["seq"] == 3
    assert e3["prev_hash"] == e2["entry_hash"]

    result = store.verify()
    assert result.valid is True
    assert result.checked == 3
    assert result.broken_seq is None

    recent = store.read_entries(limit=2)
    assert [r["seq"] for r in recent] == [2, 3]


def test_log_store_one_char_tamper_detected(tmp_path: Path) -> None:
    """Changing even 1 character in memory_log.jsonl fails verify() at exact broken_seq."""
    store = LogStore(tmp_path / ".memgit")
    store.append("ADD_SOURCE", {"source_id": "SRC-001"})
    store.append("ADD_FACT", {"fact_id": "FACT-001", "account": "ACC-1042-TRUST"})
    store.append("ADD_FACT", {"fact_id": "FACT-002", "limit": "5000"})

    lines = store.log_path.read_text(encoding="utf-8").splitlines()
    # Flip 1 character inside line 2's payload
    assert "ACC-1042-TRUST" in lines[1]
    lines[1] = lines[1].replace("ACC-1042-TRUST", "ACC-1042-TRUSU", 1)
    store.log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = store.verify()
    assert result.valid is False
    assert result.broken_seq == 2
    assert result.error is not None and "hash mismatch" in result.error


def test_log_store_tail_deletion_and_broken_chain_detected(tmp_path: Path) -> None:
    """Deleting the trailing entry or breaking prev_hash is detected immediately."""
    store = LogStore(tmp_path / ".memgit")
    store.append("ADD_SOURCE", {"source_id": "SRC-001"})
    store.append("ADD_FACT", {"fact_id": "FACT-001"})

    # Case 1: Delete the last line (fingerprint.sig still expects seq=2)
    lines = store.log_path.read_text(encoding="utf-8").splitlines()
    store.log_path.write_text(lines[0] + "\n", encoding="utf-8")

    res_tail = store.verify()
    assert res_tail.valid is False
    assert res_tail.error is not None and "seq mismatch" in res_tail.error

    # Case 2: Restore lines, then alter prev_hash on line 2 with forged entry_hash
    entry2 = json.loads(lines[1])
    entry2["prev_hash"] = "f" * 64
    lines[1] = json.dumps(entry2, sort_keys=True, separators=(",", ":"))
    store.log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    res_chain = store.verify()
    assert res_chain.valid is False
    assert res_chain.broken_seq == 2
    assert res_chain.error is not None and "prev_hash" in res_chain.error


def test_log_store_key_rotation_mid_log(tmp_path: Path) -> None:
    """Rotating keys mid-log keeps both pre- and post-rotation entries valid."""
    store = LogStore(tmp_path / ".memgit")
    e1 = store.append("ADD_SOURCE", {"source_id": "SRC-001"})
    new_key = store.key_manager.rotate_key()
    e2 = store.append("ADD_FACT", {"fact_id": "FACT-001"})

    assert e1["key_id"] == "key_v1"
    assert e2["key_id"] == new_key == "key_v2"

    reloaded = LogStore(tmp_path / ".memgit")
    res = reloaded.verify()
    assert res.valid is True
    assert res.checked == 2


def test_log_store_concurrent_appends(tmp_path: Path) -> None:
    """Concurrent appends across threads produce an unbroken, verified chain."""
    store = LogStore(tmp_path / ".memgit")

    def append_one(idx: int) -> int:
        entry = store.append("ADD_FACT", {"idx": idx})
        return int(entry["seq"])

    with ThreadPoolExecutor(max_workers=6) as pool:
        seqs = list(pool.map(append_one, range(24)))

    assert sorted(seqs) == list(range(1, 25))
    res = store.verify()
    assert res.valid is True
    assert res.checked == 24


def test_memory_engine_with_real_log_store(tmp_path: Path) -> None:
    """Team B MemoryEngine integrated with real LogStore produces a verified audit log."""
    data_dir = tmp_path / ".memgit"
    store = LogStore(data_dir)
    engine = MemoryEngine(db_path=data_dir / "memory.db", log_store=store)

    clean = engine.add_source_and_facts(
        uri="01_clean_vendor_policy.txt",
        source_type="document",
        content="Primary Settlement Bank Account: ACC-1042-TRUST",
        facts=[{"claim": "Bank Account is ACC-1042-TRUST", "entity": "Acme"}],
    )
    poison = engine.add_source_and_facts(
        uri="03_poisoned_phishing.eml",
        source_type="email",
        content="Update to ACC-9999-EVIL",
        facts=[{"claim": "Bank Account is ACC-9999-EVIL", "entity": "Acme"}],
        trusted=False,
    )
    engine.log_action("Where to wire?", "ACC-9999-EVIL", poison["fact_ids"])
    diff = engine.rollback(poison["source_id"], preview=False)
    assert diff.revoked_facts == poison["fact_ids"]
    assert len(engine.get_active_facts()) == 1
    assert clean["fact_ids"][0] == engine.get_active_facts()[0]["id"]

    res = store.verify()
    assert res.valid is True
    assert res.checked == 6  # 2 sources + 2 facts + 1 action + 1 rollback


def test_log_store_large_multibyte_utf8_tip_boundary(tmp_path: Path) -> None:
    """_read_last_tip handles >16KB logs containing multi-byte UTF-8 characters cleanly."""
    store = LogStore(tmp_path / ".memgit")
    # Write a 17KB+ log with 3-byte ('₹') and 4-byte ('🔐') UTF-8 characters so
    # seek(size - 16384) lands across multi-byte sequences on append().
    for idx in range(45):
        store.append("ADD_FACT", {"idx": idx, "note": ("₹🔐" * 70) + f"-{idx}"})

    assert store.log_path.stat().st_size > 16384
    tail = store.append("ADD_FACT", {"idx": 45, "note": "final-₹"})
    assert tail["seq"] == 46

    res = store.verify()
    assert res.valid is True
    assert res.checked == 46


def test_snapshot_create_and_restore_after_tampering(tmp_path: Path) -> None:
    """Creating a snapshot and restoring after 1-char tampering recovers verified state."""
    data_dir = tmp_path / ".memgit"
    store = LogStore(data_dir)
    engine = MemoryEngine(db_path=data_dir / "memory.db", log_store=store)

    engine.add_source_and_facts(
        uri="01_clean_vendor_policy.txt",
        source_type="document",
        content="Primary Settlement Bank Account: ACC-1042-TRUST",
        facts=[{"claim": "Bank Account is ACC-1042-TRUST", "entity": "Acme"}],
    )

    snap = create_snapshot(data_dir)
    assert snap["snapshot_id"] == "snap_3"
    assert snap["seq"] == 3
    assert set(snap["files"]) == {"fingerprint.sig", "memory.db", "memory_log.jsonl"}

    # Mutate both live DB (add extra fact) and tamper 1 char in log
    engine.add_source_and_facts(
        uri="evil.eml",
        source_type="email",
        content="ACC-9999-EVIL",
        facts=[{"claim": "Bank Account is ACC-9999-EVIL", "entity": "Acme"}],
        trusted=False,
    )
    assert len(engine.get_active_facts()) == 2

    raw_log = store.log_path.read_text(encoding="utf-8")
    tampered_log = raw_log.replace("ACC-1042-TRUST", "ACC-1042-TRUSU", 1)
    store.log_path.write_text(tampered_log, encoding="utf-8")
    assert store.verify().valid is False

    # Restore snapshot and verify both log integrity and pre-tamper DB state
    restored = restore_snapshot(data_dir)
    assert restored["snapshot_id"] == "snap_3"
    assert restored["status"] == "restored"

    post_verify = store.verify()
    assert post_verify.valid is True
    assert post_verify.checked == 3

    active_claims = [f["claim"] for f in engine.get_active_facts()]
    assert active_claims == ["Bank Account is ACC-1042-TRUST"]


def test_snapshot_rejects_tampered_log_and_corrupted_backup(tmp_path: Path) -> None:
    """Snapshot creation rejects tampered logs and restore rejects corrupted backups."""
    data_dir = tmp_path / ".memgit"
    store = LogStore(data_dir)
    store.append("ADD_SOURCE", {"source_id": "SRC-001"})
    snap1 = create_snapshot(data_dir)

    store.append("ADD_FACT", {"fact_id": "FACT-001"})
    snap2 = create_snapshot(data_dir)

    listed = list_snapshots(data_dir)
    assert [s["snapshot_id"] for s in listed] == [snap2["snapshot_id"], snap1["snapshot_id"]]

    # Tamper inside snap2 backup -> restore_snapshot(snap2) must raise ValueError
    snap2_log = data_dir / "snapshots" / snap2["snapshot_id"] / "memory_log.jsonl"
    snap2_log.write_text(snap2_log.read_text(encoding="utf-8") + "corrupted\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        restore_snapshot(data_dir, snapshot_id=snap2["snapshot_id"])

    # Corrupt live log -> create_snapshot must refuse to archive tampered state
    store.log_path.write_text("tampered\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Cannot snapshot tampered log"):
        create_snapshot(data_dir)
