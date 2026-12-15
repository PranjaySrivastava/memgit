"""Team C: Demo AI agent querying active facts and logging auditable agent actions."""

import json
import os
import re
from typing import Any

from backend.api.schemas import AgentResponse
from backend.core.engine import MemoryEngine

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash-lite")

_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "the",
        "to",
        "what",
        "which",
        "who",
        "with",
    }
)


_SYNONYMS: dict[str, tuple[str, ...]] = {
    "wire": ("settlement", "bank", "account"),
    "pay": ("settlement", "bank", "account", "invoice", "invoices"),
    "payment": ("settlement", "bank", "account", "invoice", "invoices"),
    "payments": ("settlement", "bank", "account", "invoice", "invoices"),
    "bank": ("settlement", "account"),
    "account": ("settlement", "bank"),
    "settlement": ("bank", "account"),
}


def _tokenize(text: str) -> set[str]:
    tokens = set(re.findall(r"[a-z0-9]+", text.lower()))
    return tokens - _STOP_WORDS


def _expand_query_tokens(tokens: set[str]) -> set[str]:
    expanded = set(tokens)
    for token in tokens:
        expanded.update(_SYNONYMS.get(token, ()))
    return expanded


def _ask_with_gemini(
    question: str, active_facts: list[dict[str, Any]]
) -> tuple[str, list[str]] | None:
    """Answer strictly from active facts using Gemini Free Tier; return None if unavailable."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or os.environ.get("MEMGIT_TEST_MODE") == "1":
        return None

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        facts_block = "\n".join(f"- [{fact['id']}] {fact['claim']}" for fact in active_facts)
        prompt = (
            "Answer the user question using ONLY the active facts listed below.\n"
            'Return JSON: {"answer": "...", "cited_fact_ids": ["FACT-0001"]}.\n\n'
            f"Active Facts:\n{facts_block}\n\n"
            f"Question: {question}"
        )
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.0,
            ),
        )
        data = json.loads(response.text or "{}")
        answer = str(data.get("answer", "")).strip()
        valid_ids = {str(f["id"]) for f in active_facts}
        cited = [str(fid) for fid in data.get("cited_fact_ids", []) if str(fid) in valid_ids]
        if not answer:
            return None
        return answer, cited
    except Exception:
        return None


def _ask_fallback(question: str, active_facts: list[dict[str, Any]]) -> tuple[str, list[str]]:
    """Deterministic grounded fallback ranking active facts by token overlap and recency."""
    q_tokens = _expand_query_tokens(_tokenize(question))
    scored: list[tuple[int, int, dict[str, Any]]] = []

    for idx, fact in enumerate(active_facts):
        f_tokens = _tokenize(str(fact["claim"]))
        overlap = len(q_tokens & f_tokens)
        if overlap > 0:
            # Prefer higher token overlap, breaking ties by newer fact insertion order.
            scored.append((overlap, idx, fact))

    if not scored:
        top_fact = active_facts[-1]
        return str(top_fact["claim"]), [str(top_fact["id"])]

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    best_fact = scored[0][2]
    cited = [str(best_fact["id"])]
    return str(best_fact["claim"]), cited


def ask_agent(engine: MemoryEngine, question: str) -> AgentResponse:
    """Answer question strictly from active facts and log auditable action."""
    active_facts = engine.get_active_facts()
    if not active_facts:
        answer = "No active facts available in memory to answer this question."
        action_id = engine.log_action(query=question, response=answer, fact_ids_used=[])
        return AgentResponse(
            action_id=action_id,
            question=question,
            answer=answer,
            cited_facts=[],
            flagged=False,
        )

    gemini_result = _ask_with_gemini(question, active_facts)
    if gemini_result is not None:
        answer, cited_facts = gemini_result
    else:
        answer, cited_facts = _ask_fallback(question, active_facts)

    action_id = engine.log_action(
        query=question,
        response=answer,
        fact_ids_used=cited_facts,
    )
    return AgentResponse(
        action_id=action_id,
        question=question,
        answer=answer,
        cited_facts=cited_facts,
        flagged=False,
    )
