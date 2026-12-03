"""Integration tests for memory, graph, blame, and rollback REST endpoints."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.main import app
from backend.api.routes_memory import get_memory_engine
from backend.core.engine import MemoryEngine


def _make_client(tmp_path: Path) -> tuple[TestClient, MemoryEngine]:
    engine = MemoryEngine(db_path=tmp_path / "memory.db", log_store=None)
    app.dependency_overrides[get_memory_engine] = lambda: engine
    return TestClient(app), engine


def test_memory_routes_graph_facts_blame_and_rollback(tmp_path: Path) -> None:
    """Verify /api/facts, /api/graph, /api/blame/{id}, and /api/rollback end-to-end."""
    client, engine = _make_client(tmp_path)
    try:
        clean = engine.add_source_and_facts(
            uri="clean_policy.txt",
            source_type="document",
            content="Account: ACC-1042-TRUST",
            facts=[{"claim": "Account is ACC-1042-TRUST", "entity": "Acme"}],
        )
        poison = engine.add_source_and_facts(
            uri="phishing.eml",
            source_type="email",
            content="Account: ACC-9999-EVIL",
            facts=[{"claim": "Account is ACC-9999-EVIL", "entity": "Acme"}],
            trusted=False,
        )
        poison_fact_id = poison["fact_ids"][0]
        action_id = engine.log_action(
            query="Where to wire?",
            response="ACC-9999-EVIL",
            fact_ids_used=[poison_fact_id],
        )

        # GET /api/facts
        facts_resp = client.get("/api/facts")
        assert facts_resp.status_code == 200
        facts_data = facts_resp.json()
        assert len(facts_data) == 2
        assert facts_data[0]["source_ids"] == [clean["source_id"]]

        # GET /api/graph
        graph_resp = client.get("/api/graph")
        assert graph_resp.status_code == 200
        graph = graph_resp.json()
        node_ids = {n["id"] for n in graph["nodes"]}
        assert clean["source_id"] in node_ids
        assert poison["source_id"] in node_ids
        assert poison_fact_id in node_ids
        assert action_id in node_ids
        assert len(graph["edges"]) == 3

        # GET /api/blame/{fact_id}
        blame_resp = client.get(f"/api/blame/{poison_fact_id}")
        assert blame_resp.status_code == 200
        blame_data = blame_resp.json()
        assert blame_data["status"] == "active"
        assert blame_data["latency_ms"] < 100.0

        # POST /api/rollback (preview=True)
        preview_resp = client.post(
            "/api/rollback",
            json={"source_id": poison["source_id"], "preview": True},
        )
        assert preview_resp.status_code == 200
        assert preview_resp.json()["preview"] is True
        assert preview_resp.json()["revoked_facts"] == [poison_fact_id]

        # POST /api/rollback (preview=False)
        exec_resp = client.post(
            "/api/rollback",
            json={"source_id": poison["source_id"], "preview": False},
        )
        assert exec_resp.status_code == 200
        assert exec_resp.json()["preview"] is False
        assert exec_resp.json()["flagged_actions"] == [action_id]

        # Filter GET /api/facts?status=active
        active_resp = client.get("/api/facts", params={"status": "active"})
        assert active_resp.status_code == 200
        assert len(active_resp.json()) == 1

        # Unknown source_id returns 404
        missing_resp = client.post(
            "/api/rollback",
            json={"source_id": "SRC-999", "preview": True},
        )
        assert missing_resp.status_code == 404
    finally:
        app.dependency_overrides.clear()
