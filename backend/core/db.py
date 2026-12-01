"""Team B: SQLite WAL schema and connection management for sources, facts, and dependencies.

ROLE OWNER: Team B (Tracing & Rollback)

TODO CHECKLIST:
1. Enable SQLite WAL mode (`PRAGMA journal_mode=WAL;`) in `get_connection(db_path)`.
2. Create tables defined in `docs/TRD.md` Section 3.2:
   - `sources(id, uri, source_type, content, content_hash, trusted, status, created_at)`
   - `facts(id, claim, entity, extractor_version, text_span, span_start, span_end, status, created_at)`
   - `fact_dependencies(id, fact_id, parent_fact_id, source_id, status)`
   - `agent_actions(id, query, response, fact_ids_used, flagged_by_rollback, created_at)`
3. Add indexes on `fact_dependencies(fact_id)`, `(source_id)`, and `(parent_fact_id)` for <100ms blame.
"""

import sqlite3
from pathlib import Path


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection with WAL mode and Row factory enabled."""
    raise NotImplementedError("Team B TODO: implement SQLite WAL connection")


def init_db(db_path: Path) -> None:
    """Create all tables and indexes if they do not exist."""
    raise NotImplementedError("Team B TODO: implement schema creation")
