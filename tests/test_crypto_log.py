"""Team A tests: Ed25519 signing, key rotation, 1-char tamper detection, and snapshots.

TODO CHECKLIST (Team A):
- test_append_and_verify_pass(): Append entries and verify VerifyResult(valid=True).
- test_one_char_tamper_detected(): Flip 1 character in memory_log.jsonl and assert
  verify().valid is False with exact broken_seq.
- test_key_rotation_keeps_old_entries_valid(): Rotate keys and verify full chain.
- test_snapshot_create_and_restore(): Tamper after snapshot, restore, and re-verify.
"""
