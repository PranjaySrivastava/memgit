"""Team C: Gemini Free API fact extraction with deterministic offline fallback."""

import json
import os
import re
import time
from typing import Any

from backend.api.schemas import IngestReport
from backend.core.engine import MemoryEngine
from backend.core.guard import check_untrusted_input

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash-lite")
GEMINI_EXTRACTOR_VERSION = f"{GEMINI_MODEL}-v1"
FALLBACK_EXTRACTOR_VERSION = "fallback-v1"


def _extract_with_gemini(content: str) -> list[dict[str, Any]] | None:
    """Call Gemini Free Tier for structured fact extraction; return None on unavailability."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or os.environ.get("MEMGIT_TEST_MODE") == "1":
        return None

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        prompt = (
            "Extract atomic factual claims from the following text.\n"
            "Return a JSON array of objects, each with keys:\n"
            '- "claim": concise factual statement\n'
            '- "quote": exact verbatim substring from the input text\n'
            '- "entity": primary entity name or null\n\n'
            f"Text:\n{content}"
        )
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.0,
            ),
        )
        raw_items = json.loads(response.text or "[]")
        if not isinstance(raw_items, list):
            return None

        extracted: list[dict[str, Any]] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            claim = str(item.get("claim", "")).strip()
            quote = str(item.get("quote", "")).strip()
            if not claim or not quote:
                continue
            span_start = content.find(quote)
            if span_start == -1:
                continue
            extracted.append(
                {
                    "claim": claim,
                    "entity": item.get("entity"),
                    "extractor_version": GEMINI_EXTRACTOR_VERSION,
                    "text_span": quote,
                    "span_start": span_start,
                    "span_end": span_start + len(quote),
                }
            )
        return extracted or None
    except Exception:
        return None


def _extract_fallback(content: str, source_type: str) -> list[dict[str, Any]]:
    """Deterministic sentence/line extractor with exact character span tracking."""
    search_offset = 0
    if source_type == "email":
        header_match = re.search(r"\r?\n\r?\n", content)
        if header_match:
            search_offset = header_match.end()

    body = content[search_offset:]
    facts: list[dict[str, Any]] = []

    for line_match in re.finditer(r"[^\r\n]+", body):
        raw_line = line_match.group(0)
        stripped = raw_line.strip()
        if not stripped:
            continue

        # Skip plain title/header/salutation lines without bullet, colon, or sentence punctuation.
        has_structure = bool(
            re.match(r"^[-*•]\s+", stripped) or ":" in stripped or re.search(r"[.!?]$", stripped)
        )
        if not has_structure:
            continue

        line_offset = search_offset + line_match.start()

        # Split line into sentences if multiple sentences exist on one line.
        segments = re.split(r"(?<=[.!?])\s+", stripped)
        for segment in segments:
            clean_quote = segment.strip()
            if not clean_quote:
                continue
            clean_claim = re.sub(r"^[-*•]\s+", "", clean_quote).strip()
            if len(clean_claim) < 4:
                continue
            pos = content.find(clean_claim, line_offset)
            if pos == -1:
                pos = content.find(clean_quote, line_offset)
                span_text = clean_quote
            else:
                span_text = clean_claim
            if pos == -1:
                continue

            facts.append(
                {
                    "claim": clean_claim,
                    "entity": None,
                    "extractor_version": FALLBACK_EXTRACTOR_VERSION,
                    "text_span": span_text,
                    "span_start": pos,
                    "span_end": pos + len(span_text),
                }
            )

    return facts


def _detect_conflicts_with_gemini(
    new_facts: list[dict[str, Any]],
    trusted_facts: list[dict[str, Any]],
) -> set[int]:
    """Use Gemini to find indices of new_facts that contradict existing trusted_facts."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if (
        not api_key
        or os.environ.get("MEMGIT_TEST_MODE") == "1"
        or not new_facts
        or not trusted_facts
    ):
        return set()

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        trusted_block = "\n".join(f"- {f['claim']}" for f in trusted_facts)
        candidate_block = "\n".join(
            f"[{idx}] {fact['claim']}" for idx, fact in enumerate(new_facts)
        )
        prompt = (
            "Compare candidate facts from an untrusted source against existing trusted facts.\n"
            "Return a JSON array of integer indices for candidate facts that contradict, override, "
            "or conflict with an existing trusted fact on the same entity or topic.\n"
            "Return [] if there are no conflicts.\n\n"
            f"Trusted Facts:\n{trusted_block}\n\n"
            f"Candidate Facts:\n{candidate_block}"
        )
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.0,
            ),
        )
        indices = json.loads(response.text or "[]")
        if not isinstance(indices, list):
            return set()
        return {int(i) for i in indices if isinstance(i, int) and 0 <= i < len(new_facts)}
    except Exception:
        return set()


def ingest_document(
    engine: MemoryEngine,
    uri: str,
    content: str,
    source_type: str = "document",
    trusted: bool | None = None,
) -> IngestReport:
    """Guard, extract facts (Gemini or fallback), commit to MemoryEngine, and report."""
    start = time.perf_counter()
    allowed, block_reason = check_untrusted_input(content)
    if not allowed:
        return IngestReport(
            source_id=None,
            uri=uri,
            status="blocked",
            facts_added=0,
            blocked_reason=block_reason,
            extractor_version="guard-v1",
            latency_ms=round((time.perf_counter() - start) * 1000, 3),
        )

    facts = _extract_with_gemini(content)
    extractor_version = GEMINI_EXTRACTOR_VERSION
    if facts is None:
        facts = _extract_fallback(content, source_type)
        extractor_version = FALLBACK_EXTRACTOR_VERSION

    if not facts:
        return IngestReport(
            source_id=None,
            uri=uri,
            status="ingested",
            facts_added=0,
            extractor_version=extractor_version,
            latency_ms=round((time.perf_counter() - start) * 1000, 3),
        )

    is_trusted = (source_type == "document") if trusted is None else trusted
    quarantined_count = 0
    if not is_trusted and facts:
        trusted_facts = engine.get_active_facts()
        conflict_indices = _detect_conflicts_with_gemini(facts, trusted_facts)
        for idx in conflict_indices:
            facts[idx]["status"] = "quarantined"
            quarantined_count += 1

    result = engine.add_source_and_facts(
        uri=uri,
        source_type=source_type,
        content=content,
        facts=facts,
        trusted=is_trusted,
    )
    return IngestReport(
        source_id=result["source_id"],
        uri=uri,
        status="ingested",
        facts_added=len(result["fact_ids"]) - quarantined_count,
        facts_quarantined=quarantined_count,
        extractor_version=extractor_version,
        latency_ms=round((time.perf_counter() - start) * 1000, 3),
    )
