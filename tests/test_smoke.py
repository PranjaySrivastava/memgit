"""Smoke tests verifying project structure, fixtures, and FastAPI health endpoint."""

from pathlib import Path

import pytest

from backend.api.main import app, get_allowed_origins, health_check


def test_health_endpoint() -> None:
    """FastAPI /api/health route is registered and returns status ok."""
    route_paths = {getattr(route, "path", None) for route in app.routes}
    assert "/api/health" in route_paths
    data = health_check().model_dump()
    assert data["status"] == "ok"
    assert data["service"] == "memgit"


def test_cors_origins_env_and_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """CORS_ORIGINS overrides localhost defaults and normalizes whitespace/trailing slashes."""
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert get_allowed_origins() == ["http://localhost:3000", "http://127.0.0.1:3000"]

    monkeypatch.setenv("CORS_ORIGINS", "  ")
    assert get_allowed_origins() == ["http://localhost:3000", "http://127.0.0.1:3000"]

    monkeypatch.setenv("CORS_ORIGINS", "https://memgit.vercel.app/, http://localhost:3000 ")
    assert get_allowed_origins() == ["https://memgit.vercel.app", "http://localhost:3000"]


def test_bad_doc_fixtures_exist() -> None:
    """All required Team D bad-document fixtures are present."""
    fixture_dir = Path("tests/fixtures/bad_docs")
    expected = [
        "01_clean_vendor_policy.txt",
        "02_corroborating_memo.txt",
        "03_poisoned_phishing.eml",
        "04_prompt_injection.txt",
    ]
    for name in expected:
        assert (fixture_dir / name).is_file(), f"Missing fixture: {name}"
