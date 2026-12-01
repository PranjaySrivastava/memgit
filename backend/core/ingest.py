"""Team C: Gemini Free API fact extraction with deterministic offline fallback.

ROLE OWNER: Team C (AI Ingestion & Agent)
HANDOFF FROM: Team B (`MemoryEngine.add_source_and_facts()`)
HANDOFF TO: Team D (`IngestReport`)

TODO CHECKLIST:
1. Run `check_untrusted_input(content)` first; if blocked, return
   `IngestReport(status="blocked", blocked_reason=...)`.
2. Extract atomic facts using Google Gemini Free Tier (`gemini-2.5-flash`)
   when `GEMINI_API_KEY` is set and `MEMGIT_TEST_MODE != "1"`.
   - Record `extractor_version` and exact `text_span` + offsets (`span_start`, `span_end`).
3. MANDATORY FALLBACK: If no API key or rate-limited (429), use deterministic
   sentence/entity extraction so tests and demos NEVER crash offline.
4. Commit extracted facts via Team B's `MemoryEngine` and return `IngestReport`.
"""

from backend.api.schemas import IngestReport
from backend.core.engine import MemoryEngine


def ingest_document(
    engine: MemoryEngine,
    uri: str,
    content: str,
    source_type: str = "document",
) -> IngestReport:
    """Guard, extract facts (Gemini or fallback), commit to MemoryEngine, and report."""
    raise NotImplementedError("Team C TODO: implement ingestion pipeline")
