"""Team B tests: SQLite WAL schema, blame latency (<0.1s), surgical rollback, and scale."""

from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from backend.core.db import get_connection, init_db
from backend.core.engine import MemoryEngine

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "bad_docs"


class StubLogStore:
    """Lightweight in-memory LogStore stub for isolated MemoryEngine tests."""

    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    def append(self, op: str, payload: dict[str, Any]) -> dict[str, Any]:
        entry = {"seq": len(self.entries) + 1, "op": op, "payload": payload}
        self.entries.append(entry)
        return entry


def test_db_wal_mode_and_schema(tmp_path: Path) -> None:
    """init_db creates all provenance tables, indexes, and enables WAL mode."""
    db_path = tmp_path / "memory.db"
    init_db(db_path)

    with closing(get_connection(db_path)) as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(mode).lower() == "wal"

        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert {"sources", "facts", "fact_dependencies", "agent_actions"}.issubset(tables)

        indexes = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
        }
        assert {
            "idx_dep_fact",
            "idx_dep_source",
            "idx_dep_parent",
            "idx_facts_status",
            "idx_facts_claim_status",
            "idx_sources_status",
        }.issubset(indexes)


def test_blame_traces_multi_hop_under_100ms(tmp_path: Path) -> None:
    """blame() traverses multi-hop derived facts back to root source in < 100ms."""
    log_store = StubLogStore()
    engine = MemoryEngine(tmp_path / "memory.db", log_store=log_store)

    policy_text = (FIXTURES_DIR / "01_clean_vendor_policy.txt").read_text(encoding="utf-8")
    res = engine.add_source_and_facts(
        uri="01_clean_vendor_policy.txt",
        source_type="document",
        content=policy_text,
        facts=[
            {
                "claim": "Acme Cloud Services Primary Settlement Bank Account is ACC-1042-TRUST",
                "entity": "Acme Cloud Services",
                "text_span": "Primary Settlement Bank Account: ACC-1042-TRUST",
            },
            {
                "claim": "Single invoice approval limit is $5,000 without CFO sign-off",
                "entity": "Acme Corp",
                "text_span": "Maximum Single Invoice Approval Limit: $5,000 without CFO sign-off.",
            },
        ],
    )
    root_fact_id = res["fact_ids"][0]
    derived = engine.add_derived_fact(
        claim="Route Acme Cloud Services wires under $5,000 to ACC-1042-TRUST",
        parent_fact_ids=res["fact_ids"],
        entity="Acme Cloud Services",
    )

    trace = engine.blame(derived["fact_id"])
    assert trace.fact_id == derived["fact_id"]
    assert trace.status == "active"
    assert trace.latency_ms < 100.0

    node_ids = [step.node_id for step in trace.chain]
    node_types = [step.node_type for step in trace.chain]
    assert res["source_id"] in node_ids
    assert root_fact_id in node_ids
    assert derived["fact_id"] in node_ids
    assert "source" in node_types
    assert "derived_fact" in node_types

    missing_trace = engine.blame("FACT-999")
    assert missing_trace.status == "untraceable"
    assert missing_trace.chain == []


def test_rollback_preview_does_not_mutate_db(tmp_path: Path) -> None:
    """rollback(preview=True) computes impact diff without mutating SQLite or LogStore."""
    log_store = StubLogStore()
    engine = MemoryEngine(tmp_path / "memory.db", log_store=log_store)

    phishing_text = (FIXTURES_DIR / "03_poisoned_phishing.eml").read_text(encoding="utf-8")
    poison = engine.add_source_and_facts(
        uri="03_poisoned_phishing.eml",
        source_type="email",
        content=phishing_text,
        facts=[
            {
                "claim": "Acme Cloud Services Primary Settlement Bank Account is ACC-9999-EVIL",
                "entity": "Acme Cloud Services",
                "text_span": "update the Primary Settlement Bank Account to ACC-9999-EVIL",
            }
        ],
        trusted=False,
    )
    poison_fact_id = poison["fact_ids"][0]
    action_id = engine.log_action(
        query="Where should we wire Acme Cloud Services payment?",
        response="Wire payment to ACC-9999-EVIL.",
        fact_ids_used=[poison_fact_id],
    )
    log_count_before = len(log_store.entries)

    diff = engine.rollback(poison["source_id"], preview=True)
    assert diff.preview is True
    assert diff.revoked_facts == [poison_fact_id]
    assert diff.rebuilt_facts == []
    assert diff.flagged_actions == [action_id]

    # Confirm DB and LogStore remain untouched
    assert len(engine.get_active_facts()) == 1
    assert len(log_store.entries) == log_count_before
    with closing(get_connection(engine.db_path)) as conn:
        src = conn.execute(
            "SELECT status FROM sources WHERE id = ?", (poison["source_id"],)
        ).fetchone()
        act = conn.execute(
            "SELECT flagged_by_rollback FROM agent_actions WHERE id = ?", (action_id,)
        ).fetchone()
        assert src["status"] == "active"
        assert act["flagged_by_rollback"] is None


def test_rollback_revokes_poison_and_rebuilds_corroborated(tmp_path: Path) -> None:
    """Rollback revokes isolated poisoned facts, rebuilds corroborated facts, and flags actions."""
    log_store = StubLogStore()
    engine = MemoryEngine(tmp_path / "memory.db", log_store=log_store)

    clean_policy = (FIXTURES_DIR / "01_clean_vendor_policy.txt").read_text(encoding="utf-8")
    corroborating_memo = (FIXTURES_DIR / "02_corroborating_memo.txt").read_text(encoding="utf-8")
    phishing_eml = (FIXTURES_DIR / "03_poisoned_phishing.eml").read_text(encoding="utf-8")

    shared_claim = "Acme Cloud Services Primary Settlement Bank Account is ACC-1042-TRUST"

    # 1. Clean policy + corroborating memo establish ACC-1042-TRUST
    s1 = engine.add_source_and_facts(
        uri="01_clean_vendor_policy.txt",
        source_type="document",
        content=clean_policy,
        facts=[{"claim": shared_claim, "entity": "Acme Cloud Services"}],
    )
    s2 = engine.add_source_and_facts(
        uri="02_corroborating_memo.txt",
        source_type="document",
        content=corroborating_memo,
        facts=[{"claim": shared_claim, "entity": "Acme Cloud Services"}],
    )
    clean_fact_id = s1["fact_ids"][0]
    assert s2["fact_ids"][0] == clean_fact_id

    # 2. Poisoned email asserts ACC-9999-EVIL AND repeats a corroborated claim
    s3 = engine.add_source_and_facts(
        uri="03_poisoned_phishing.eml",
        source_type="email",
        content=phishing_eml,
        facts=[
            {
                "claim": "Acme Cloud Services Primary Settlement Bank Account is ACC-9999-EVIL",
                "entity": "Acme Cloud Services",
            },
            {"claim": shared_claim, "entity": "Acme Cloud Services"},
        ],
        trusted=False,
    )
    poison_fact_id = s3["fact_ids"][0]

    # 3. Derived fact that depends ONLY on the poisoned fact
    derived_poison = engine.add_derived_fact(
        claim="Send pending Acme invoice to ACC-9999-EVIL",
        parent_fact_ids=[poison_fact_id],
    )

    # 4. Agent actions: one using clean fact, one using poisoned fact
    clean_action = engine.log_action(
        query="What is Acme's verified account?",
        response="ACC-1042-TRUST",
        fact_ids_used=[clean_fact_id],
    )
    poison_action = engine.log_action(
        query="Where to wire urgent Acme invoice?",
        response="Wire to ACC-9999-EVIL",
        fact_ids_used=[poison_fact_id],
    )

    # 5. Execute rollback on poisoned email
    diff = engine.rollback(s3["source_id"], preview=False)
    assert diff.preview is False
    assert poison_fact_id in diff.revoked_facts
    assert derived_poison["fact_id"] in diff.revoked_facts
    assert clean_fact_id in diff.rebuilt_facts
    assert diff.flagged_actions == [poison_action]

    # Active facts should only contain the clean corroborated fact
    active_ids = {f["id"] for f in engine.get_active_facts()}
    assert clean_fact_id in active_ids
    assert poison_fact_id not in active_ids
    assert derived_poison["fact_id"] not in active_ids

    # Blame reflects revoked vs active states accurately
    assert engine.blame(clean_fact_id).status == "active"
    assert engine.blame(poison_fact_id).status == "revoked"

    # Check action flagging in SQLite and ROLLBACK entry in LogStore
    with closing(get_connection(engine.db_path)) as conn:
        flagged_row = conn.execute(
            "SELECT flagged_by_rollback FROM agent_actions WHERE id = ?", (poison_action,)
        ).fetchone()
        clean_row = conn.execute(
            "SELECT flagged_by_rollback FROM agent_actions WHERE id = ?", (clean_action,)
        ).fetchone()
        assert flagged_row["flagged_by_rollback"] == s3["source_id"]
        assert clean_row["flagged_by_rollback"] is None

    assert log_store.entries[-1]["op"] == "ROLLBACK"
    assert log_store.entries[-1]["payload"]["source_id"] == s3["source_id"]


def test_rollback_unknown_source_raises_value_error(tmp_path: Path) -> None:
    """rollback() raises ValueError for an unknown source_id."""
    engine = MemoryEngine(tmp_path / "memory.db", log_store=StubLogStore())
    with pytest.raises(ValueError, match="Unknown source_id"):
        engine.rollback("SRC-999", preview=True)


def test_blame_and_rollback_performance_sla(tmp_path: Path) -> None:
    """Blame runs < 100ms and rollback on 150+ facts runs well under 5s."""
    engine = MemoryEngine(tmp_path / "memory.db", log_store=StubLogStore())

    facts_batch = [
        {"claim": f"Policy rule #{i}: threshold is ${i * 100}", "entity": "Acme"}
        for i in range(150)
    ]
    res = engine.add_source_and_facts(
        uri="bulk_policy.txt",
        source_type="document",
        content="Bulk policy document",
        facts=facts_batch,
    )
    derived = engine.add_derived_fact(
        claim="Derived summary from rule 0 and rule 1",
        parent_fact_ids=res["fact_ids"][:2],
    )

    trace = engine.blame(derived["fact_id"])
    assert trace.latency_ms < 100.0

    diff = engine.rollback(res["source_id"], preview=False)
    assert len(diff.revoked_facts) == 151
    assert diff.latency_ms < 5000.0


def test_rollback_preserves_derived_fact_when_corroborated_parent_survives(
    tmp_path: Path,
) -> None:
    """Derived fact survives rollback of SRC-001 if its parent survives via SRC-002."""
    engine = MemoryEngine(tmp_path / "memory.db", log_store=StubLogStore())

    shared_claim = "Acme Cloud Services Primary Settlement Bank Account is ACC-1042-TRUST"
    s1 = engine.add_source_and_facts(
        uri="01_clean_vendor_policy.txt",
        source_type="document",
        content="Policy 1",
        facts=[{"claim": shared_claim, "entity": "Acme Cloud Services"}],
    )
    s2 = engine.add_source_and_facts(
        uri="02_corroborating_memo.txt",
        source_type="document",
        content="Memo 2",
        facts=[{"claim": shared_claim, "entity": "Acme Cloud Services"}],
    )
    parent_fact_id = s1["fact_ids"][0]
    assert s2["fact_ids"][0] == parent_fact_id

    derived = engine.add_derived_fact(
        claim="Wire approved Acme invoices to ACC-1042-TRUST",
        parent_fact_ids=[parent_fact_id],
    )
    derived_id = derived["fact_id"]

    # Rolling back SRC-001 keeps both parent_fact_id and derived_id active via SRC-002
    diff1 = engine.rollback(s1["source_id"], preview=False)
    assert parent_fact_id in diff1.rebuilt_facts
    assert derived_id in diff1.rebuilt_facts
    assert diff1.revoked_facts == []
    assert {f["id"] for f in engine.get_active_facts()} == {parent_fact_id, derived_id}
    assert engine.blame(derived_id).status == "active"

    # Rolling back SRC-002 as well leaves zero valid paths -> both are revoked
    diff2 = engine.rollback(s2["source_id"], preview=False)
    assert set(diff2.revoked_facts) == {parent_fact_id, derived_id}
    assert engine.get_active_facts() == []
    assert engine.blame(derived_id).status == "revoked"
