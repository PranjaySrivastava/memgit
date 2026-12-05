"""Scale benchmark for the MemGit performance SLA (issue #22).

Builds a realistic synthetic memory, then times the operations the PRD promises:

- ``blame`` must trace any fact (including multi-hop derived beliefs) in < 100 ms.
- ``rollback`` of a poisoned source must complete at scale in < 5 s.

The corpus mixes many sources, claims corroborated by several sources (exercising the
rebuild path), chains of derived facts several hops deep, and agent actions that cite
poisoned facts (exercising flagging). Rollbacks run against the real Ed25519-signed log.

Usage::

    python -m backend.benchmark                      # default: ~10k facts
    python -m backend.benchmark --sources 400 --facts-per-source 50 --json bench.json
"""

import argparse
import json
import random
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

from backend.core.engine import MemoryEngine
from backend.core.log import LogStore

BLAME_SLA_MS = 100.0
ROLLBACK_SLA_MS = 5000.0


@dataclass
class BenchConfig:
    """Shape of the synthetic corpus."""

    sources: int = 200
    facts_per_source: int = 50
    corroboration_rate: float = 0.2
    derived_facts: int = 1000
    derived_depth: int = 5
    actions: int = 500
    poisoned_facts: int = 500
    blame_samples: int = 500
    seed: int = 7


@dataclass
class LatencyStats:
    """Summary of a latency distribution in milliseconds."""

    samples: int
    p50: float
    p95: float
    p99: float
    max: float

    @classmethod
    def from_samples(cls, values: list[float]) -> "LatencyStats":
        ordered = sorted(values)

        def pct(p: float) -> float:
            return ordered[min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))]

        return cls(len(ordered), pct(50), pct(95), pct(99), ordered[-1])


@dataclass
class BenchResult:
    """Everything measured in one benchmark run."""

    config: BenchConfig
    total_facts: int
    total_sources: int
    seed_seconds: float
    blame_direct: LatencyStats
    blame_derived: LatencyStats
    deepest_blame_ms: float
    deepest_chain_length: int
    rollback_preview_ms: float
    rollback_execute_ms: float
    rollback_revoked: int
    rollback_rebuilt: int
    rollback_flagged: int
    log_valid_after_rollback: bool
    violations: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.violations


def _seed(engine: MemoryEngine, cfg: BenchConfig, rng: random.Random) -> dict[str, Any]:
    """Populate the engine and return IDs needed for the timed operations."""
    shared_claims = [f"Shared vendor rule #{i}" for i in range(max(1, cfg.facts_per_source))]
    direct_ids: list[str] = []

    for s in range(cfg.sources):
        facts: list[dict[str, Any]] = []
        for f in range(cfg.facts_per_source):
            if rng.random() < cfg.corroboration_rate:
                claim = rng.choice(shared_claims)  # corroborated across sources
            else:
                claim = f"Source {s} fact {f}: limit is ${rng.randint(1, 10_000)}"
            facts.append({"claim": claim, "entity": f"Vendor-{s % 25}", "text_span": claim})
        res = engine.add_source_and_facts(
            uri=f"doc_{s:04d}.txt", source_type="document", content=f"doc {s}", facts=facts
        )
        direct_ids.extend(res["fact_ids"])

    # The poisoned source: unique claims (revoked on rollback) plus some shared claims
    # that other sources also support (rebuilt on rollback).
    poison_facts = [
        {"claim": f"Wire vendor {i} invoices to ACC-9999-EVIL", "entity": "Acme"}
        for i in range(cfg.poisoned_facts)
    ]
    poison_facts += [{"claim": c, "entity": "Acme"} for c in shared_claims[:20]]
    poison = engine.add_source_and_facts(
        uri="03_poisoned_phishing.eml",
        source_type="email",
        content="poisoned",
        facts=poison_facts,
        trusted=False,
    )
    poison_ids = poison["fact_ids"][: cfg.poisoned_facts]

    # Derived chains: each level builds on the previous one, rooted in poisoned and
    # clean facts, so blame has to walk several hops and rollback must cascade.
    derived_ids: list[str] = []
    deepest_id, deepest_len = "", 0
    chains = max(1, cfg.derived_facts // max(1, cfg.derived_depth))
    for c in range(chains):
        # Even chains rest only on poison (whole chain revoked on rollback); odd chains
        # also have a clean parent (whole chain rebuilt).
        parents = [rng.choice(poison_ids)]
        if c % 2:
            parents.append(rng.choice(direct_ids))
        for depth in range(1, cfg.derived_depth + 1):
            res = engine.add_derived_fact(
                claim=f"Chain {c} conclusion level {depth}", parent_fact_ids=parents
            )
            derived_ids.append(res["fact_id"])
            parents = [res["fact_id"]]
            if depth > deepest_len:
                deepest_id, deepest_len = res["fact_id"], depth

    for a in range(cfg.actions):
        cited = [rng.choice(poison_ids + derived_ids), rng.choice(direct_ids)]
        engine.log_action(f"Question {a}", f"Answer {a}", cited)

    return {
        "direct_ids": direct_ids,
        "derived_ids": derived_ids,
        "poison_source": poison["source_id"],
        "deepest_id": deepest_id,
    }


def run_benchmark(cfg: BenchConfig, data_dir: Path) -> BenchResult:
    """Seed a corpus in ``data_dir`` and time blame and rollback against the SLA."""
    rng = random.Random(cfg.seed)
    db_path = data_dir / "memory.db"

    # Seed without per-entry signing to keep setup fast; the timed operations below
    # use the real signed LogStore.
    start = time.perf_counter()
    ids = _seed(MemoryEngine(db_path, log_store=None), cfg, rng)
    seed_seconds = time.perf_counter() - start

    engine = MemoryEngine(db_path, log_store=LogStore(data_dir))
    total_facts = len(engine.get_active_facts())

    direct = rng.sample(ids["direct_ids"], min(cfg.blame_samples, len(ids["direct_ids"])))
    derived = rng.sample(ids["derived_ids"], min(cfg.blame_samples, len(ids["derived_ids"])))
    blame_direct = [engine.blame(fid).latency_ms for fid in direct]
    blame_derived = [engine.blame(fid).latency_ms for fid in derived] or [0.0]
    deepest = engine.blame(ids["deepest_id"]) if ids["deepest_id"] else None

    preview = engine.rollback(ids["poison_source"], preview=True)
    executed = engine.rollback(ids["poison_source"], preview=False)
    log_ok = LogStore(data_dir).verify().valid

    result = BenchResult(
        config=cfg,
        total_facts=total_facts,
        total_sources=cfg.sources + 1,
        seed_seconds=round(seed_seconds, 2),
        blame_direct=LatencyStats.from_samples(blame_direct),
        blame_derived=LatencyStats.from_samples(blame_derived),
        deepest_blame_ms=deepest.latency_ms if deepest else 0.0,
        deepest_chain_length=len(deepest.chain) if deepest else 0,
        rollback_preview_ms=preview.latency_ms,
        rollback_execute_ms=executed.latency_ms,
        rollback_revoked=len(executed.revoked_facts),
        rollback_rebuilt=len(executed.rebuilt_facts),
        rollback_flagged=len(executed.flagged_actions),
        log_valid_after_rollback=log_ok,
    )

    worst_blame = max(result.blame_direct.max, result.blame_derived.max, result.deepest_blame_ms)
    if worst_blame >= BLAME_SLA_MS:
        result.violations.append(f"blame max {worst_blame:.1f} ms >= {BLAME_SLA_MS:.0f} ms")
    if result.rollback_execute_ms >= ROLLBACK_SLA_MS:
        result.violations.append(
            f"rollback {result.rollback_execute_ms:.1f} ms >= {ROLLBACK_SLA_MS:.0f} ms"
        )
    if not log_ok:
        result.violations.append("signed log failed verification after rollback")
    return result


def render(result: BenchResult, console: Console) -> None:
    """Print a Rich summary table of a benchmark run."""

    def ok(value: float, limit: float) -> str:
        color = "green" if value < limit else "red"
        return f"[{color}]{value:.2f} ms[/{color}]"

    console.print(
        f"[bold]MemGit SLA benchmark[/bold]: {result.total_facts:,} active facts across "
        f"{result.total_sources:,} sources, {result.config.actions:,} agent actions "
        f"[dim](seeded in {result.seed_seconds:.1f}s)[/dim]"
    )
    table = Table("Operation", "Samples", "p50", "p95", "p99", "max", "SLA")
    for name, stats in (
        ("blame (direct fact)", result.blame_direct),
        ("blame (derived fact)", result.blame_derived),
    ):
        table.add_row(
            name,
            str(stats.samples),
            f"{stats.p50:.2f} ms",
            f"{stats.p95:.2f} ms",
            f"{stats.p99:.2f} ms",
            ok(stats.max, BLAME_SLA_MS),
            "< 100 ms",
        )
    table.add_row(
        f"blame (deepest, {result.deepest_chain_length}-step chain)",
        "1",
        "",
        "",
        "",
        ok(result.deepest_blame_ms, BLAME_SLA_MS),
        "< 100 ms",
    )
    table.add_row(
        "rollback preview", "1", "", "", "", ok(result.rollback_preview_ms, ROLLBACK_SLA_MS), "–"
    )
    table.add_row(
        "rollback execute (signed)",
        "1",
        "",
        "",
        "",
        ok(result.rollback_execute_ms, ROLLBACK_SLA_MS),
        "< 5 s",
    )
    console.print(table)
    console.print(
        f"rollback impact: [red]{result.rollback_revoked:,} revoked[/red], "
        f"[dark_orange]{result.rollback_rebuilt:,} rebuilt[/dark_orange], "
        f"[yellow]{result.rollback_flagged:,} actions flagged[/yellow]; signed log "
        + ("[green]verified[/green]" if result.log_valid_after_rollback else "[red]BROKEN[/red]")
    )
    if result.passed:
        console.print("[bold green]PASS[/bold green]: all SLA targets met")
    else:
        for v in result.violations:
            console.print(f"[bold red]FAIL[/bold red]: {v}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    defaults = BenchConfig()
    for name, value in asdict(defaults).items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=type(value), default=value)
    parser.add_argument("--json", type=Path, help="Also write results as JSON to this path.")
    args = parser.parse_args(argv)
    cfg = BenchConfig(**{k: getattr(args, k) for k in asdict(defaults)})

    with tempfile.TemporaryDirectory(prefix="memgit-bench-") as tmp:
        result = run_benchmark(cfg, Path(tmp))

    render(result, Console())
    if args.json:
        payload = {**asdict(result), "passed": result.passed}
        args.json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return 0 if result.passed else 1


if __name__ == "__main__":
    sys.exit(main())
