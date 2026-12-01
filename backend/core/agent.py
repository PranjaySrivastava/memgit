"""Team C: Demo AI agent querying active facts and logging auditable agent actions.

ROLE OWNER: Team C (AI Ingestion & Agent)

TODO CHECKLIST:
1. Fetch active facts via `engine.get_active_facts()`.
2. Answer user questions using Gemini Free API (or deterministic grounded
   fallback when offline / in `MEMGIT_TEST_MODE=1`).
3. Cite exact `fact_id`s used in the answer (`cited_facts`).
4. Log `AGENT_ACTION` to SQLite (`agent_actions`) and Team A's `LogStore` so
   a future `rollback()` can flag affected past responses (`ACT-xxx`).
"""

from backend.api.schemas import AgentResponse
from backend.core.engine import MemoryEngine


def ask_agent(engine: MemoryEngine, question: str) -> AgentResponse:
    """Answer question strictly from active facts and log auditable action."""
    raise NotImplementedError("Team C TODO: implement grounded Demo Agent")
