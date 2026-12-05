"""Team D (#22): blame and rollback SLA at moderate scale, with a real signed log.

Complements Team B's single-source SLA test with a mixed corpus: many sources,
corroborated claims, multi-hop derived chains, and flagged agent actions.
The full-size run is `python -m backend.benchmark` (~10k facts).
"""

from pathlib import Path

from backend.benchmark import BLAME_SLA_MS, ROLLBACK_SLA_MS, BenchConfig, run_benchmark

CI_CONFIG = BenchConfig(
    sources=40,
    facts_per_source=25,
    derived_facts=200,
    derived_depth=5,
    actions=100,
    poisoned_facts=100,
    blame_samples=100,
)


def test_blame_and_rollback_meet_sla_on_mixed_corpus(tmp_path: Path) -> None:
    result = run_benchmark(CI_CONFIG, tmp_path)

    assert result.total_facts > 1_000
    assert result.blame_direct.max < BLAME_SLA_MS
    assert result.blame_derived.max < BLAME_SLA_MS
    assert result.deepest_blame_ms < BLAME_SLA_MS
    assert result.rollback_execute_ms < ROLLBACK_SLA_MS

    # Even chains rest only on poison, so revocation must cascade through derived facts;
    # odd chains and shared claims keep a clean path, so they must be rebuilt.
    assert result.rollback_revoked > CI_CONFIG.poisoned_facts
    assert result.rollback_rebuilt > 0
    assert result.rollback_flagged > 0
    assert result.log_valid_after_rollback
    assert result.passed, result.violations


def test_benchmark_cli_reports_pass_and_writes_json(tmp_path: Path) -> None:
    from backend.benchmark import main

    out = tmp_path / "bench.json"
    code = main(
        [
            "--sources",
            "5",
            "--facts-per-source",
            "10",
            "--derived-facts",
            "10",
            "--actions",
            "5",
            "--poisoned-facts",
            "5",
            "--blame-samples",
            "5",
            "--json",
            str(out),
        ]
    )
    assert code == 0
    assert '"passed": true' in out.read_text(encoding="utf-8")
