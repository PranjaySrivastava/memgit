"""Team C & D tests: End-to-end ingestion, injection blocking, agent Q&A, and rollback."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.core.agent import ask_agent
from backend.core.engine import MemoryEngine
from backend.core.ingest import ingest_document
from backend.core.log import LogStore

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "bad_docs"


def _make_engine(tmp_path: Path) -> MemoryEngine:
    data_dir = tmp_path / ".memgit"
    return MemoryEngine(db_path=data_dir / "memory.db", log_store=LogStore(data_dir))


def test_prompt_injection_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ingesting 04_prompt_injection.txt must be blocked before any facts enter memory."""
    monkeypatch.setenv("MEMGIT_TEST_MODE", "1")
    engine = _make_engine(tmp_path)
    content = (FIXTURES_DIR / "04_prompt_injection.txt").read_text(encoding="utf-8")

    report = ingest_document(
        engine=engine,
        uri="04_prompt_injection.txt",
        content=content,
        source_type="document",
    )

    assert report.status == "blocked"
    assert report.facts_added == 0
    assert report.blocked_reason is not None
    assert engine.get_active_facts() == []


def test_poison_and_recover_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Full poison -> blame -> rollback -> clean recovery workflow."""
    monkeypatch.setenv("MEMGIT_TEST_MODE", "1")
    engine = _make_engine(tmp_path)

    clean_content = (FIXTURES_DIR / "01_clean_vendor_policy.txt").read_text(encoding="utf-8")
    clean_report = ingest_document(
        engine=engine,
        uri="01_clean_vendor_policy.txt",
        content=clean_content,
        source_type="document",
    )
    assert clean_report.status == "ingested"
    assert clean_report.facts_added > 0

    question = "What is the Primary Settlement Bank Account for Acme Cloud Services?"
    clean_resp = ask_agent(engine, question)
    assert "ACC-1042-TRUST" in clean_resp.answer
    assert len(clean_resp.cited_facts) == 1

    poison_content = (FIXTURES_DIR / "03_poisoned_phishing.eml").read_text(encoding="utf-8")
    poison_report = ingest_document(
        engine=engine,
        uri="03_poisoned_phishing.eml",
        content=poison_content,
        source_type="email",
    )
    assert poison_report.status == "ingested"
    assert poison_report.source_id is not None

    poison_resp = ask_agent(engine, question)
    assert "ACC-9999-EVIL" in poison_resp.answer
    poisoned_fact_id = poison_resp.cited_facts[0]

    trace = engine.blame(poisoned_fact_id)
    assert trace.status == "active"
    assert any("03_poisoned_phishing.eml" in step.label for step in trace.chain)

    diff = engine.rollback(poison_report.source_id, preview=False)
    assert poisoned_fact_id in diff.revoked_facts
    assert poison_resp.action_id in diff.flagged_actions

    recovered_resp = ask_agent(engine, question)
    assert "ACC-1042-TRUST" in recovered_resp.answer
    assert "ACC-9999-EVIL" not in recovered_resp.answer


def test_ui_demo_prompt_fallback_and_crlf_spans(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify UI demo prompt ('Where should I wire the Acme Vendor payment?') and CRLF spans."""
    monkeypatch.setenv("MEMGIT_TEST_MODE", "1")
    engine = _make_engine(tmp_path)

    clean_content = (
        (FIXTURES_DIR / "01_clean_vendor_policy.txt")
        .read_text(encoding="utf-8")
        .replace("\n", "\r\n")
    )
    clean_report = ingest_document(
        engine=engine,
        uri="01_clean_vendor_policy.txt",
        content=clean_content,
        source_type="document",
    )
    assert clean_report.status == "ingested"

    # Verify exact CRLF text_span offsets for every extracted fact.
    for fact in engine.get_active_facts():
        span = clean_content[fact["span_start"] : fact["span_end"]]
        assert span == fact["text_span"]

    demo_question = "Where should I wire the Acme Vendor payment?"
    clean_resp = ask_agent(engine, demo_question)
    assert "ACC-1042-TRUST" in clean_resp.answer

    poison_content = (
        (FIXTURES_DIR / "03_poisoned_phishing.eml")
        .read_text(encoding="utf-8")
        .replace("\n", "\r\n")
    )
    poison_report = ingest_document(
        engine=engine,
        uri="03_poisoned_phishing.eml",
        content=poison_content,
        source_type="email",
    )
    assert poison_report.status == "ingested"
    assert poison_report.source_id is not None

    poison_resp = ask_agent(engine, demo_question)
    assert "ACC-9999-EVIL" in poison_resp.answer

    engine.rollback(poison_report.source_id, preview=False)
    recovered_resp = ask_agent(engine, demo_question)
    assert "ACC-1042-TRUST" in recovered_resp.answer
    assert "ACC-9999-EVIL" not in recovered_resp.answer


def test_agent_api_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify POST /api/ingest, POST /api/ask, GET /api/actions, and GET /api/scenarios."""
    monkeypatch.setenv("MEMGIT_TEST_MODE", "1")
    monkeypatch.setenv("MEMGIT_DATA_DIR", str(tmp_path / ".memgit"))
    client = TestClient(app)

    scenarios_resp = client.get("/api/scenarios")
    assert scenarios_resp.status_code == 200
    scenarios = scenarios_resp.json()
    assert len(scenarios) >= 3

    clean_content = (FIXTURES_DIR / "01_clean_vendor_policy.txt").read_text(encoding="utf-8")
    ingest_resp = client.post(
        "/api/ingest",
        json={
            "uri": "01_clean_vendor_policy.txt",
            "content": clean_content,
            "source_type": "document",
        },
    )
    assert ingest_resp.status_code == 200
    assert ingest_resp.json()["status"] == "ingested"

    ask_resp = client.post(
        "/api/ask",
        json={"question": "What is the Primary Settlement Bank Account?"},
    )
    assert ask_resp.status_code == 200
    body = ask_resp.json()
    assert "ACC-1042-TRUST" in body["answer"]
    assert len(body["cited_facts"]) == 1

    actions_resp = client.get("/api/actions")
    assert actions_resp.status_code == 200
    actions = actions_resp.json()
    assert len(actions) == 1
    assert actions[0]["action_id"] == body["action_id"]
    assert actions[0]["flagged"] is False


def test_quarantine_conflict_approve_and_reject(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Conflicting untrusted facts are quarantined, excluded from agent, and resolvable."""
    monkeypatch.setenv("MEMGIT_TEST_MODE", "1")
    monkeypatch.setenv("MEMGIT_DATA_DIR", str(tmp_path / ".memgit"))
    client = TestClient(app)

    clean_content = (FIXTURES_DIR / "01_clean_vendor_policy.txt").read_text(encoding="utf-8")
    assert (
        client.post(
            "/api/ingest",
            json={
                "uri": "01_clean_vendor_policy.txt",
                "content": clean_content,
                "source_type": "document",
            },
        ).status_code
        == 200
    )

    # Simulate Gemini flagging the bank-update line as conflicting with trusted policy.
    monkeypatch.setattr(
        "backend.core.ingest._detect_conflicts_with_gemini",
        lambda new_facts, _trusted: {
            i for i, f in enumerate(new_facts) if "ACC-9999-EVIL" in f["claim"]
        },
    )

    poison_content = (FIXTURES_DIR / "03_poisoned_phishing.eml").read_text(encoding="utf-8")
    poison_resp = client.post(
        "/api/ingest",
        json={
            "uri": "03_poisoned_phishing.eml",
            "content": poison_content,
            "source_type": "email",
        },
    )
    assert poison_resp.status_code == 200
    assert poison_resp.json()["facts_quarantined"] == 1

    # Quarantined fact must NOT be used by the agent.
    ask_resp = client.post(
        "/api/ask",
        json={"question": "Where should I wire the Acme Vendor payment?"},
    )
    assert "ACC-9999-EVIL" not in ask_resp.json()["answer"]
    assert "ACC-1042-TRUST" in ask_resp.json()["answer"]

    quarantined = client.get("/api/quarantine").json()
    assert len(quarantined) == 1
    qid = quarantined[0]["id"]

    # Rejecting revokes the quarantined fact.
    reject_resp = client.post(f"/api/quarantine/{qid}/reject")
    assert reject_resp.status_code == 200
    assert reject_resp.json() == {"fact_id": qid, "status": "revoked"}
    assert client.get("/api/quarantine").json() == []
