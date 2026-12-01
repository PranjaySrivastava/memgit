"""Team C & D tests: End-to-end ingestion, injection blocking, agent Q&A, and rollback.

TODO CHECKLIST (Team C & D):
- test_prompt_injection_blocked(): Ingest 04_prompt_injection.txt -> status=='blocked'.
- test_poison_and_recover_end_to_end():
  1. Ingest 01_clean_vendor_policy.txt -> ask agent -> returns ACC-1042-TRUST.
  2. Ingest 03_poisoned_phishing.eml -> ask agent -> poisoned (ACC-9999-EVIL).
  3. Run blame() -> traces poisoned fact to 03_poisoned_phishing.eml.
  4. Run rollback(preview=False) -> re-ask agent -> returns clean ACC-1042-TRUST.
"""
