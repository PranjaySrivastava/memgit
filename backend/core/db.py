"""SQLite WAL schema and connection management for MemGit provenance storage."""

import sqlite3
from contextlib import closing
from pathlib import Path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    uri TEXT NOT NULL,
    source_type TEXT NOT NULL,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    trusted INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS facts (
    id TEXT PRIMARY KEY,
    claim TEXT NOT NULL,
    entity TEXT,
    extractor_version TEXT NOT NULL,
    text_span TEXT NOT NULL,
    span_start INTEGER DEFAULT 0,
    span_end INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_dependencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fact_id TEXT NOT NULL,
    parent_fact_id TEXT NULL,
    source_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    FOREIGN KEY (fact_id) REFERENCES facts(id),
    FOREIGN KEY (parent_fact_id) REFERENCES facts(id),
    FOREIGN KEY (source_id) REFERENCES sources(id)
);

CREATE TABLE IF NOT EXISTS agent_actions (
    id TEXT PRIMARY KEY,
    query TEXT NOT NULL,
    response TEXT NOT NULL,
    fact_ids_used TEXT NOT NULL,
    flagged_by_rollback TEXT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dep_fact ON fact_dependencies(fact_id);
CREATE INDEX IF NOT EXISTS idx_dep_source ON fact_dependencies(source_id);
CREATE INDEX IF NOT EXISTS idx_dep_parent ON fact_dependencies(parent_fact_id);
CREATE INDEX IF NOT EXISTS idx_facts_status ON facts(status);
CREATE INDEX IF NOT EXISTS idx_facts_claim_status ON facts(claim, status);
CREATE INDEX IF NOT EXISTS idx_sources_status ON sources(status);
"""


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection with WAL mode, foreign keys, and Row factory enabled."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db(db_path: Path) -> None:
    """Create all provenance tables and indexes if they do not exist."""
    with closing(get_connection(db_path)) as conn:
        with conn:
            conn.executescript(SCHEMA_SQL)
