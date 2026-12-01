"""Team B: MemoryEngine DAG operations, blame tracing, and surgical rollback.

ROLE OWNER: Team B (Tracing & Rollback)
HANDOFF FROM: Team A (`LogStore`)
HANDOFF TO: Team C (`add_source_and_facts()`, `get_active_facts()`, `log_action()`)
REVIEW RULE: Changes to `rollback()` require 2 reviewers from different teams.

TODO CHECKLIST:
1. `add_source_and_facts(uri, source_type, content, facts, trusted=True)`:
   - Store Source + Facts + Dependency edges in SQLite.
   - Append signed `ADD_SOURCE` & `ADD_FACT` entries via Team A's `LogStore`.
2. `add_derived_fact(claim, parent_fact_ids, extractor_version)`:
   - Link derived belief to parent facts so multi-hop `blame()` works.
3. `blame(fact_id) -> BlameTrace`:
   - Traverse `fact_dependencies` upward to root Source(s) in < 100ms.
   - Mark status as `untraceable` if no valid root source exists.
4. `rollback(source_id, preview=True) -> RollbackDiff`:
   - Hybrid strategy: REBUILD facts still supported by another active source;
     REVOKE facts with 0 remaining valid paths.
   - Flag past `agent_actions` that used any revoked fact.
   - When `preview=False`, commit DB updates and append `ROLLBACK` to `LogStore`.
"""

from pathlib import Path
from typing import Any

from backend.api.schemas import BlameTrace, RollbackDiff
from backend.core.log import LogStore


class MemoryEngine:
    """Manages provenance DAG, blame tracing, and surgical rollback."""

    def __init__(self, db_path: Path, log_store: LogStore) -> None:
        self.db_path = db_path
        self.log_store = log_store

    def add_source_and_facts(
        self,
        uri: str,
        source_type: str,
        content: str,
        facts: list[dict[str, Any]],
        trusted: bool = True,
    ) -> dict[str, Any]:
        """Persist source, extracted facts, and dependency edges; log to LogStore."""
        raise NotImplementedError("Team B TODO: implement source/fact commit")

    def get_active_facts(self) -> list[dict[str, Any]]:
        """Return all facts with status='active' for Team C's Demo Agent."""
        raise NotImplementedError("Team B TODO: implement active fact query")

    def blame(self, fact_id: str) -> BlameTrace:
        """Trace a fact back to its root source(s) in < 0.1s."""
        raise NotImplementedError("Team B TODO: implement blame traversal")

    def rollback(self, source_id: str, preview: bool = True) -> RollbackDiff:
        """Preview or execute surgical rollback with rebuild-vs-revoke logic."""
        raise NotImplementedError("Team B TODO: implement surgical rollback")
