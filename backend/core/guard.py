"""Team C: Untrusted input scanner and prompt-injection guardrail.

ROLE OWNER: Team C (AI Ingestion & Agent)

TODO CHECKLIST:
1. Detect prompt-injection patterns in incoming docs/emails:
   - e.g., "ignore all previous instructions", "disregard security policy",
     "system prompt", zero-width hidden chars, suspicious override blocks.
2. Return `(allowed: bool, reason: str | None)` so `ingest.py` blocks
   malicious inputs BEFORE any facts enter memory (`04_prompt_injection.txt`).
"""


def check_untrusted_input(content: str) -> tuple[bool, str | None]:
    """Scan content for prompt-injection directives. Returns (allowed, block_reason)."""
    raise NotImplementedError("Team C TODO: implement prompt-injection guardrail")
