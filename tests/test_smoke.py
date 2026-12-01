"""Smoke tests verifying project structure, fixtures, and FastAPI health endpoint."""

from pathlib import Path

from backend.api.main import app, health_check
from backend.cli.main import app as cli_app


def test_health_endpoint() -> None:
    """FastAPI /api/health route is registered and returns status ok."""
    route_paths = {getattr(route, "path", None) for route in app.routes}
    assert "/api/health" in route_paths
    data = health_check().model_dump()
    assert data["status"] == "ok"
    assert data["service"] == "memgit"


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


def test_cli_app_registered() -> None:
    """Typer CLI app is initialized with memgit name."""
    assert cli_app.info.name == "memgit"
