"""Team B tests: Blame latency (<0.1s), surgical rollback, rebuild-vs-revoke, and scale.

TODO CHECKLIST (Team B):
- test_blame_traces_multi_hop_under_100ms(): Verify BlameTrace chain & latency_ms < 100.
- test_rollback_preview_does_not_mutate_db(): Verify preview=True leaves DB untouched.
- test_rollback_revokes_poison_and_rebuilds_corroborated():
  Ingest 01_clean_vendor_policy.txt + 02_corroborating_memo.txt + 03_poisoned_phishing.eml,
  rollback phishing email -> poisoned facts revoked, corroborated clean facts rebuilt,
  and affected agent_actions flagged.
"""
