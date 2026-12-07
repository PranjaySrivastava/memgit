"""Team C: Gemini Free API fact extraction with deterministic offline fallback."""

import json
import os
import re
import time
from typing import Any

from backend.api.schemas import IngestReport
from backend.core.engine import MemoryEngine
from backend.core.guard import check_untrusted_input

GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_EXTRACTOR_VERSION = "gemini-2.5-flash-v1"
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
    cursor = 0

    for raw_line in body.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            cursor += len(raw_line) + 1
            continue

        # Split line into sentences if multiple sentences exist on one line.
        segments = re.split(r"(?<=[.!?])\s+", stripped)
        for segment in segments:
            clean_quote = segment.strip()
            if not clean_quote:
                continue
            clean_claim = re.sub(r"^[-*•]\s+", "", clean_quote).strip()
            if len(clean_claim) < 4:
                continue
            pos = content.find(clean_claim, search_offset + cursor)
            if pos == -1:
                pos = content.find(clean_quote, search_offset)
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
        cursor += len(raw_line) + 1

    return facts


def ingest_document(
    engine: MemoryEngine,
    uri: str,
    content: str,
    source_type: str = "document",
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

    result = engine.add_source_and_facts(
        uri=uri,
        source_type=source_type,
        content=content,
        facts=facts,
        trusted=True,
    )
    return IngestReport(
        source_id=result["source_id"],
        uri=uri,
        status="ingested",
        facts_added=len(result["fact_ids"]),
        extractor_version=extractor_version,
        latency_ms=round((time.perf_counter() - start) * 1000, 3),
    )
