"""MemoryEngine DAG operations, blame tracing, and surgical rollback."""

import hashlib
import json
import sqlite3
import time
from collections import deque
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend.api.schemas import BlameStep, BlameTrace, RollbackDiff
from backend.core.db import get_connection, init_db


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format with Z suffix."""
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _next_id(
    conn: sqlite3.Connection, table: str, prefix: str, start_num: int | None = None
) -> tuple[str, int]:
    """Generate the next sequential human-readable ID and return (id, next_num)."""
    if start_num is None:
        row = conn.execute(f"SELECT COUNT(*) AS cnt FROM {table}").fetchone()
        next_num = int(row["cnt"]) + 1
    else:
        next_num = start_num
    candidate = f"{prefix}-{next_num:03d}"
    while conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (candidate,)).fetchone():
        next_num += 1
        candidate = f"{prefix}-{next_num:03d}"
    return candidate, next_num + 1


class MemoryEngine:
    """Manages provenance DAG, blame tracing, and surgical rollback."""

    def __init__(self, db_path: Path, log_store: Any | None = None) -> None:
        self.db_path = Path(db_path)
        self.log_store = log_store
        init_db(self.db_path)

    def _append_log(self, op: str, payload: dict[str, Any]) -> None:
        """Append an operation to LogStore when configured."""
        if self.log_store is not None:
            self.log_store.append(op, payload)

    def add_source_and_facts(
        self,
        uri: str,
        source_type: str,
        content: str,
        facts: list[dict[str, Any]],
        trusted: bool = True,
    ) -> dict[str, Any]:
        """Persist source, extracted facts, and dependency edges; log to LogStore."""
        created_at = _utc_now_iso()
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        fact_ids: list[str] = []
        created_facts: list[dict[str, Any]] = []

        with closing(get_connection(self.db_path)) as conn:
            with conn:
                source_id, _ = _next_id(conn, "sources", "SRC")
                next_fact_num: int | None = None
                conn.execute(
                    """
                    INSERT INTO sources (
                        id, uri, source_type, content, content_hash, trusted, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'active', ?)
                    """,
                    (
                        source_id,
                        uri,
                        source_type,
                        content,
                        content_hash,
                        1 if trusted else 0,
                        created_at,
                    ),
                )

                for fact in facts:
                    claim = str(fact["claim"]).strip()
                    entity = fact.get("entity")
                    extractor_version = str(fact.get("extractor_version", "fallback-v1"))
                    text_span = str(fact.get("text_span") or claim)
                    span_start = int(fact.get("span_start", 0))
                    span_end = int(fact.get("span_end", 0))
                    fact_status = "quarantined" if fact.get("status") == "quarantined" else "active"

                    # Corroboration: if an active fact with the exact same claim already
                    # exists, attach this source as an additional valid provenance path.
                    existing = conn.execute(
                        "SELECT id FROM facts WHERE claim = ? AND status = 'active' LIMIT 1",
                        (claim,),
                    ).fetchone()

                    if existing is not None:
                        fact_id = str(existing["id"])
                    else:
                        fact_id, next_fact_num = _next_id(
                            conn, "facts", "FACT", start_num=next_fact_num
                        )
                        conn.execute(
                            """
                            INSERT INTO facts (
                                id, claim, entity, extractor_version,
                                text_span, span_start, span_end, status, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                fact_id,
                                claim,
                                entity,
                                extractor_version,
                                text_span,
                                span_start,
                                span_end,
                                fact_status,
                                created_at,
                            ),
                        )

                    conn.execute(
                        """
                        INSERT INTO fact_dependencies (
                            fact_id, parent_fact_id, source_id, status
                        ) VALUES (?, NULL, ?, 'active')
                        """,
                        (fact_id, source_id),
                    )
                    fact_ids.append(fact_id)
                    created_facts.append(
                        {
                            "fact_id": fact_id,
                            "claim": claim,
                            "entity": entity,
                            "source_id": source_id,
                        }
                    )

        self._append_log(
            "ADD_SOURCE",
            {
                "source_id": source_id,
                "uri": uri,
                "source_type": source_type,
                "content_hash": content_hash,
                "trusted": trusted,
            },
        )
        for item in created_facts:
            self._append_log("ADD_FACT", item)

        return {
            "source_id": source_id,
            "uri": uri,
            "content_hash": content_hash,
            "fact_ids": fact_ids,
            "facts_added": len(fact_ids),
        }

    def add_derived_fact(
        self,
        claim: str,
        parent_fact_ids: list[str],
        extractor_version: str = "reasoning-v1",
        entity: str | None = None,
        text_span: str | None = None,
    ) -> dict[str, Any]:
        """Link a derived fact to one or more parent facts for multi-hop blame."""
        if not parent_fact_ids:
            raise ValueError("parent_fact_ids must not be empty")

        created_at = _utc_now_iso()
        clean_claim = claim.strip()
        span = text_span or clean_claim

        with closing(get_connection(self.db_path)) as conn:
            with conn:
                fact_id, _ = _next_id(conn, "facts", "FACT")
                conn.execute(
                    """
                    INSERT INTO facts (
                        id, claim, entity, extractor_version,
                        text_span, span_start, span_end, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, 0, 0, 'active', ?)
                    """,
                    (fact_id, clean_claim, entity, extractor_version, span, created_at),
                )

                for parent_id in parent_fact_ids:
                    parent_row = conn.execute(
                        "SELECT id FROM facts WHERE id = ?",
                        (parent_id,),
                    ).fetchone()
                    if parent_row is None:
                        raise ValueError(f"Unknown parent fact_id: {parent_id}")

                    dep_rows = conn.execute(
                        """
                        SELECT DISTINCT source_id FROM fact_dependencies
                        WHERE fact_id = ? AND status = 'active'
                        ORDER BY source_id ASC
                        """,
                        (parent_id,),
                    ).fetchall()
                    if not dep_rows:
                        dep_rows = conn.execute(
                            """
                            SELECT DISTINCT source_id FROM fact_dependencies
                            WHERE fact_id = ?
                            ORDER BY source_id ASC
                            """,
                            (parent_id,),
                        ).fetchall()
                    if not dep_rows:
                        raise ValueError(f"Parent fact {parent_id} has no source dependency")

                    for dep_row in dep_rows:
                        conn.execute(
                            """
                            INSERT INTO fact_dependencies (
                                fact_id, parent_fact_id, source_id, status
                            ) VALUES (?, ?, ?, 'active')
                            """,
                            (fact_id, parent_id, str(dep_row["source_id"])),
                        )

        self._append_log(
            "ADD_FACT",
            {
                "fact_id": fact_id,
                "claim": clean_claim,
                "entity": entity,
                "derived": True,
                "parent_fact_ids": parent_fact_ids,
            },
        )
        return {
            "fact_id": fact_id,
            "claim": clean_claim,
            "parent_fact_ids": parent_fact_ids,
        }

    def get_active_facts(self, query: str | None = None) -> list[dict[str, Any]]:
        """Return all facts with status='active', optionally filtered by substring."""
        with closing(get_connection(self.db_path)) as conn:
            if query:
                pattern = f"%{query.strip().lower()}%"
                rows = conn.execute(
                    """
                    SELECT id, claim, entity, extractor_version, text_span,
                           span_start, span_end, status, created_at
                    FROM facts
                    WHERE status = 'active'
                      AND (LOWER(claim) LIKE ? OR LOWER(COALESCE(entity, '')) LIKE ?)
                    ORDER BY id ASC
                    """,
                    (pattern, pattern),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, claim, entity, extractor_version, text_span,
                           span_start, span_end, status, created_at
                    FROM facts
                    WHERE status = 'active'
                    ORDER BY id ASC
                    """
                ).fetchall()
        return [dict(row) for row in rows]

    def list_quarantined_facts(self) -> list[dict[str, Any]]:
        """Return all facts held in 'quarantined' status with their source metadata."""
        with closing(get_connection(self.db_path)) as conn:
            rows = conn.execute(
                """
                SELECT f.id, f.claim, f.entity, f.text_span, f.created_at,
                       s.id AS source_id, s.uri, s.source_type
                FROM facts f
                JOIN fact_dependencies d ON d.fact_id = f.id
                JOIN sources s ON s.id = d.source_id
                WHERE f.status = 'quarantined'
                ORDER BY f.id DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def resolve_quarantined_fact(self, fact_id: str, approve: bool) -> dict[str, str]:
        """Approve ('active') or reject ('revoked') a quarantined fact and log the decision."""
        new_status = "active" if approve else "revoked"
        op_name = "APPROVE_FACT" if approve else "REJECT_FACT"
        with closing(get_connection(self.db_path)) as conn:
            with conn:
                row = conn.execute(
                    "SELECT id, status FROM facts WHERE id = ?",
                    (fact_id,),
                ).fetchone()
                if row is None:
                    raise ValueError(f"Unknown fact_id: {fact_id}")
                if row["status"] != "quarantined":
                    raise ValueError(f"Fact {fact_id} is not quarantined (status={row['status']})")
                conn.execute(
                    "UPDATE facts SET status = ? WHERE id = ?",
                    (new_status, fact_id),
                )
        self._append_log(op_name, {"fact_id": fact_id, "status": new_status})
        return {"fact_id": fact_id, "status": new_status}

    def log_action(self, query: str, response: str, fact_ids_used: list[str]) -> str:
        """Record an auditable agent action referencing used fact IDs."""
        created_at = _utc_now_iso()
        with closing(get_connection(self.db_path)) as conn:
            with conn:
                action_id, _ = _next_id(conn, "agent_actions", "ACT")
                conn.execute(
                    """
                    INSERT INTO agent_actions (
                        id, query, response, fact_ids_used, flagged_by_rollback, created_at
                    ) VALUES (?, ?, ?, ?, NULL, ?)
                    """,
                    (action_id, query, response, json.dumps(fact_ids_used), created_at),
                )

        self._append_log(
            "AGENT_ACTION",
            {
                "action_id": action_id,
                "query": query,
                "fact_ids_used": fact_ids_used,
            },
        )
        return action_id

    def blame(self, fact_id: str) -> BlameTrace:
        """Trace a fact back to its root source(s) in < 0.1s."""
        start = time.perf_counter()
        with closing(get_connection(self.db_path)) as conn:
            target = conn.execute(
                "SELECT id, claim, entity, extractor_version, text_span, status FROM facts WHERE id = ?",
                (fact_id,),
            ).fetchone()

            if target is None:
                elapsed = round((time.perf_counter() - start) * 1000, 3)
                return BlameTrace(
                    fact_id=fact_id,
                    status="untraceable",
                    chain=[],
                    latency_ms=elapsed,
                )

            visited_facts: set[str] = {fact_id}
            visited_sources: set[str] = set()
            queue: deque[str] = deque([fact_id])
            fact_steps: list[BlameStep] = []
            source_steps: list[BlameStep] = []
            has_valid_root = False

            while queue:
                current_id = queue.popleft()
                fact_row = conn.execute(
                    """
                    SELECT id, claim, extractor_version, text_span, status
                    FROM facts WHERE id = ?
                    """,
                    (current_id,),
                ).fetchone()
                if fact_row is None:
                    continue

                deps = conn.execute(
                    """
                    SELECT parent_fact_id, source_id, status
                    FROM fact_dependencies
                    WHERE fact_id = ?
                    ORDER BY id ASC
                    """,
                    (current_id,),
                ).fetchall()

                is_derived = any(d["parent_fact_id"] is not None for d in deps)
                fact_steps.append(
                    BlameStep(
                        node_id=str(fact_row["id"]),
                        node_type="derived_fact" if is_derived else "fact",
                        label=str(fact_row["claim"]),
                        text_span=str(fact_row["text_span"]),
                        extractor_version=str(fact_row["extractor_version"]),
                        signature_valid=True,
                    )
                )

                for dep in deps:
                    parent_id = dep["parent_fact_id"]
                    src_id = str(dep["source_id"])

                    if parent_id is not None and str(parent_id) not in visited_facts:
                        visited_facts.add(str(parent_id))
                        queue.append(str(parent_id))

                    if src_id not in visited_sources:
                        visited_sources.add(src_id)
                        src_row = conn.execute(
                            "SELECT id, uri, source_type, status FROM sources WHERE id = ?",
                            (src_id,),
                        ).fetchone()
                        if src_row is not None:
                            if src_row["status"] == "active" and dep["status"] == "active":
                                has_valid_root = True
                            source_steps.append(
                                BlameStep(
                                    node_id=str(src_row["id"]),
                                    node_type="source",
                                    label=f"{src_row['uri']} ({src_row['source_type']}, {src_row['status']})",
                                    text_span=None,
                                    extractor_version=None,
                                    signature_valid=True,
                                )
                            )

        # Order chain from root source(s) -> ancestor facts -> target fact
        ordered_chain = source_steps + list(reversed(fact_steps))
        target_status = str(target["status"])
        if target_status == "revoked":
            trace_status = "revoked"
        elif not has_valid_root or not source_steps:
            trace_status = "untraceable"
        else:
            trace_status = "active"

        elapsed = round((time.perf_counter() - start) * 1000, 3)
        return BlameTrace(
            fact_id=fact_id,
            status=trace_status,
            chain=ordered_chain,
            latency_ms=elapsed,
        )

    def rollback(self, source_id: str, preview: bool = True) -> RollbackDiff:
        """Preview or execute surgical rollback with hybrid rebuild-vs-revoke logic."""
        start = time.perf_counter()

        with closing(get_connection(self.db_path)) as conn:
            src_row = conn.execute(
                "SELECT id, status FROM sources WHERE id = ?",
                (source_id,),
            ).fetchone()
            if src_row is None:
                raise ValueError(f"Unknown source_id: {source_id}")

            # 1. Gather all directly and transitively dependent facts, then topologically sort
            # so every parent fact is evaluated before any derived child fact.
            direct_rows = conn.execute(
                "SELECT DISTINCT fact_id FROM fact_dependencies WHERE source_id = ?",
                (source_id,),
            ).fetchall()
            affected_set: set[str] = set()
            bfs_queue: deque[str] = deque()

            for row in direct_rows:
                fid = str(row["fact_id"])
                if fid not in affected_set:
                    affected_set.add(fid)
                    bfs_queue.append(fid)

            while bfs_queue:
                curr = bfs_queue.popleft()
                child_rows = conn.execute(
                    "SELECT DISTINCT fact_id FROM fact_dependencies WHERE parent_fact_id = ?",
                    (curr,),
                ).fetchall()
                for child in child_rows:
                    cfid = str(child["fact_id"])
                    if cfid not in affected_set:
                        affected_set.add(cfid)
                        bfs_queue.append(cfid)

            # Kahn's topological sort over the affected subgraph
            children_map: dict[str, list[str]] = {fid: [] for fid in affected_set}
            in_degree: dict[str, int] = {fid: 0 for fid in affected_set}
            for fid in affected_set:
                parent_rows = conn.execute(
                    """
                    SELECT DISTINCT parent_fact_id
                    FROM fact_dependencies
                    WHERE fact_id = ? AND parent_fact_id IS NOT NULL
                    """,
                    (fid,),
                ).fetchall()
                for prow in parent_rows:
                    pid = str(prow["parent_fact_id"])
                    if pid in affected_set:
                        children_map[pid].append(fid)
                        in_degree[fid] += 1

            topo_queue: deque[str] = deque(
                sorted(fid for fid, deg in in_degree.items() if deg == 0)
            )
            affected_order: list[str] = []
            while topo_queue:
                curr = topo_queue.popleft()
                affected_order.append(curr)
                for child_id in sorted(children_map[curr]):
                    in_degree[child_id] -= 1
                    if in_degree[child_id] == 0:
                        topo_queue.append(child_id)

            # Fallback for any remaining nodes (in case of unexpected cycle)
            if len(affected_order) < len(affected_set):
                seen_order = set(affected_order)
                affected_order.extend(sorted(affected_set - seen_order))

            # 2. Load current source & fact statuses into memory for dry-run evaluation.
            active_sources = {
                str(r["id"])
                for r in conn.execute("SELECT id FROM sources WHERE status = 'active'").fetchall()
            }
            active_sources.discard(source_id)

            fact_status_map = {
                str(r["id"]): str(r["status"])
                for r in conn.execute("SELECT id, status FROM facts").fetchall()
            }

            revoked_facts: list[str] = []
            rebuilt_facts: list[str] = []

            # 3. Evaluate affected facts in topological/BFS order: rebuild vs revoke.
            for fid in affected_order:
                if fact_status_map.get(fid) != "active":
                    continue

                edges = conn.execute(
                    """
                    SELECT id, parent_fact_id, source_id, status
                    FROM fact_dependencies
                    WHERE fact_id = ?
                    """,
                    (fid,),
                ).fetchall()

                has_valid_path = False
                for edge in edges:
                    if edge["status"] != "active":
                        continue
                    parent_id = edge["parent_fact_id"]
                    if parent_id is not None:
                        if fact_status_map.get(str(parent_id)) == "active":
                            has_valid_path = True
                            break
                    elif str(edge["source_id"]) in active_sources:
                        has_valid_path = True
                        break

                if has_valid_path:
                    rebuilt_facts.append(fid)
                else:
                    fact_status_map[fid] = "revoked"
                    revoked_facts.append(fid)

            # 4. Identify agent actions that relied on any revoked fact.
            revoked_set = set(revoked_facts)
            flagged_actions: list[str] = []
            action_rows = conn.execute(
                "SELECT id, fact_ids_used FROM agent_actions ORDER BY id ASC"
            ).fetchall()
            for act in action_rows:
                used = set(json.loads(str(act["fact_ids_used"])))
                if used & revoked_set:
                    flagged_actions.append(str(act["id"]))

            # 5. Persist changes only when preview=False.
            if not preview:
                with conn:
                    conn.execute(
                        "UPDATE sources SET status = 'rolled_back' WHERE id = ?",
                        (source_id,),
                    )
                    conn.execute(
                        """
                        UPDATE fact_dependencies
                        SET status = 'revoked'
                        WHERE source_id = ? AND parent_fact_id IS NULL
                        """,
                        (source_id,),
                    )
                    for fid in revoked_facts:
                        conn.execute(
                            "UPDATE facts SET status = 'revoked' WHERE id = ?",
                            (fid,),
                        )
                        conn.execute(
                            """
                            UPDATE fact_dependencies
                            SET status = 'revoked'
                            WHERE parent_fact_id = ?
                            """,
                            (fid,),
                        )
                    for act_id in flagged_actions:
                        conn.execute(
                            """
                            UPDATE agent_actions
                            SET flagged_by_rollback = ?
                            WHERE id = ?
                            """,
                            (source_id, act_id),
                        )

                self._append_log(
                    "ROLLBACK",
                    {
                        "source_id": source_id,
                        "revoked_facts": revoked_facts,
                        "rebuilt_facts": rebuilt_facts,
                        "flagged_actions": flagged_actions,
                    },
                )

        elapsed = round((time.perf_counter() - start) * 1000, 3)
        return RollbackDiff(
            source_id=source_id,
            preview=preview,
            revoked_facts=revoked_facts,
            rebuilt_facts=rebuilt_facts,
            flagged_actions=flagged_actions,
            latency_ms=elapsed,
        )
