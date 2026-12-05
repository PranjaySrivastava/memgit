"""MemGit command-line interface (Team D).

Commands:
- `memgit ingest <file> --type <doc|email|web>`: ingest a file and print the ingestion report.
- `memgit ask "<question>"`: query the demo agent and print the answer with cited fact IDs.
- `memgit blame <fact_id>`: render the provenance tree and trace latency.
- `memgit rollback <source_id> [--preview]`: Git-style diff (- revoked, ~ rebuilt, ! flagged).
- `memgit verify`: validate the hash chain, Ed25519 signatures, and signed fingerprint.
- `memgit snapshot create | restore [snap_id] | list`: manage verified snapshots.
- `memgit reset`: reset the workspace to the clean Acme Corp baseline.

Run with `python -m backend.cli.main --help`.
"""

import os
import shutil
import time
from contextlib import closing
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from backend.api.schemas import BlameTrace, RollbackDiff
from backend.core import snapshot as snapshot_ops
from backend.core.agent import ask_agent
from backend.core.db import get_connection
from backend.core.engine import MemoryEngine
from backend.core.ingest import ingest_document
from backend.core.log import LogStore

DEFAULT_DATA_DIR = Path("data/.memgit")
BLAME_SLA_MS = 100.0
BASELINE_DOC = (
    Path(__file__).resolve().parents[2]
    / "tests"
    / "fixtures"
    / "bad_docs"
    / "01_clean_vendor_policy.txt"
)
# Files and folders a MemGit workspace may contain; `reset` refuses to wipe anything else.
WORKSPACE_ENTRIES = frozenset(
    {
        "memory.db",
        "memory.db-wal",
        "memory.db-shm",
        "memory_log.jsonl",
        "fingerprint.sig",
        "keys",
        "snapshots",
    }
)

app = typer.Typer(
    name="memgit",
    help="Agent Memory Version Control CLI (ingest, ask, blame, rollback, verify, snapshot).",
    no_args_is_help=True,
)
snapshot_app = typer.Typer(help="Create, restore, and list verified history snapshots.")
app.add_typer(snapshot_app, name="snapshot")

console = Console()
err_console = Console(stderr=True)


class SourceKind(StrEnum):
    """CLI-facing source types mapped to the stored `source_type` values."""

    doc = "doc"
    email = "email"
    web = "web"


SOURCE_TYPE_MAP: dict[SourceKind, str] = {
    SourceKind.doc: "document",
    SourceKind.email: "email",
    SourceKind.web: "web",
}


class _State:
    data_dir: Path = DEFAULT_DATA_DIR


state = _State()


def _fail(message: str, code: int = 1) -> typer.Exit:
    """Print an error to stderr and return an Exit exception to raise."""
    err_console.print(f"[bold red]error:[/bold red] {escape(message)}")
    return typer.Exit(code=code)


def _engine() -> MemoryEngine:
    data_dir = state.data_dir
    return MemoryEngine(db_path=data_dir / "memory.db", log_store=LogStore(data_dir))


def _require_workspace() -> None:
    """Fail instead of silently creating an empty workspace (e.g. on a mistyped --data-dir)."""
    data_dir = state.data_dir
    if not (data_dir / "memory_log.jsonl").is_file() and not (data_dir / "memory.db").is_file():
        raise _fail(
            f"No MemGit workspace at {data_dir}. Check --data-dir / MEMGIT_DATA_DIR, "
            "or run `memgit reset` to create one."
        )


def _is_workspace_entry(name: str) -> bool:
    """True for files MemGit writes, including leftover atomic-write temp files."""
    if name in WORKSPACE_ENTRIES:
        return True
    # crypto._atomic_write_bytes leaves `.<file>.<random>.tmp` behind if interrupted.
    return name.endswith(".tmp") and any(name.startswith(f".{e}.") for e in WORKSPACE_ENTRIES)


def _not_ready(feature: str) -> typer.Exit:
    return _fail(f"{feature} is not available yet (Team C pipeline not implemented).")


@app.callback()
def main(
    data_dir: Annotated[
        Path | None,
        typer.Option(
            "--data-dir",
            help="MemGit workspace directory. Defaults to $MEMGIT_DATA_DIR or data/.memgit.",
            show_default=False,
        ),
    ] = None,
) -> None:
    """Agent Memory Version Control CLI."""
    load_dotenv()
    state.data_dir = data_dir or Path(os.environ.get("MEMGIT_DATA_DIR") or DEFAULT_DATA_DIR)


@app.command()
def version() -> None:
    """Print MemGit CLI version."""
    console.print("[bold cyan]memgit[/bold cyan] v0.1.0")


@app.command()
def ingest(
    file: Annotated[
        Path,
        typer.Argument(exists=True, file_okay=True, dir_okay=False, readable=True),
    ],
    source_type: Annotated[
        SourceKind, typer.Option("--type", "-t", help="Kind of source being ingested.")
    ] = SourceKind.doc,
) -> None:
    """Ingest a file, commit extracted facts to the signed log, and print a report."""
    content = file.read_text(encoding="utf-8", errors="replace")
    try:
        report = ingest_document(
            _engine(), uri=file.name, content=content, source_type=SOURCE_TYPE_MAP[source_type]
        )
    except NotImplementedError as exc:
        raise _not_ready("Ingestion") from exc

    if report.status == "blocked":
        body = Text.assemble(
            ("Source: ", "bold"),
            (report.uri, ""),
            "\n",
            ("Reason: ", "bold"),
            (report.blocked_reason or "untrusted input", "red"),
            "\n",
            ("No facts were committed to memory.", "dim"),
        )
        console.print(Panel(body, title="BLOCKED THREAT", border_style="red", expand=False))
        return

    table = Table.grid(padding=(0, 2))
    table.add_row("[bold]Source[/bold]", escape(report.uri))
    table.add_row("[bold]Source ID[/bold]", f"[cyan]{report.source_id or '-'}[/cyan]")
    table.add_row("[bold]Facts added[/bold]", str(report.facts_added))
    table.add_row("[bold]Extractor[/bold]", escape(report.extractor_version))
    table.add_row("[bold]Latency[/bold]", f"{report.latency_ms:.1f} ms")
    console.print(Panel(table, title="Ingestion Report", border_style="green", expand=False))


@app.command()
def ask(question: Annotated[str, typer.Argument(help="Question for the demo agent.")]) -> None:
    """Ask the demo agent a question and print the answer with cited fact IDs."""
    try:
        response = ask_agent(_engine(), question)
    except NotImplementedError as exc:
        raise _not_ready("The demo agent") from exc

    citations = ", ".join(f"[cyan]{escape(fid)}[/cyan]" for fid in response.cited_facts) or "none"
    border = "yellow" if response.flagged else "cyan"
    body = f"{escape(response.answer)}\n\n[bold]Cited facts:[/bold] {citations}"
    console.print(
        Panel(body, title=f"Agent answer ({response.action_id})", border_style=border, expand=False)
    )
    if response.flagged:
        console.print("[yellow]! This answer relied on a fact affected by a rollback.[/yellow]")


def render_blame(trace: BlameTrace) -> Tree:
    """Build a Rich tree for a blame trace: target fact, ancestor facts, root sources."""
    tags = {
        "active": "[bold green][VERIFIED][/bold green]",
        "revoked": "[bold red][REVOKED][/bold red]",
        "untraceable": "[bold yellow][UNTRACEABLE][/bold yellow]",
    }
    facts = [s for s in trace.chain if s.node_type != "source"]
    sources = [s for s in trace.chain if s.node_type == "source"]
    target = next((s for s in facts if s.node_id == trace.fact_id), None)
    label = escape(target.label) if target else ""
    tree = Tree(f"[bold cyan]{escape(trace.fact_id)}[/bold cyan] {tags[trace.status]} {label}")

    if target and target.text_span:
        tree.add(f'[dim]quote:[/dim] [italic yellow]"{escape(target.text_span)}"[/italic yellow]')
    if target and target.extractor_version:
        tree.add(f"[dim]extractor:[/dim] {escape(target.extractor_version)}")

    ancestors = [s for s in facts if s.node_id != trace.fact_id]
    if ancestors:
        branch = tree.add("[bold]derived from[/bold]")
        for step in ancestors:
            branch.add(f"[cyan]{escape(step.node_id)}[/cyan] {escape(step.label)}")

    if sources:
        branch = tree.add("[bold]root sources[/bold]")
        for step in sources:
            sig = "[green]sig ok[/green]" if step.signature_valid else "[red]sig invalid[/red]"
            branch.add(f"[magenta]{escape(step.node_id)}[/magenta] {escape(step.label)} {sig}")
    return tree


@app.command()
def blame(fact_id: Annotated[str, typer.Argument(help="Fact ID, e.g. FACT-001.")]) -> None:
    """Trace a fact back to its root source(s)."""
    _require_workspace()
    trace = _engine().blame(fact_id)
    if trace.status == "untraceable" and not trace.chain:
        raise _fail(f"Unknown fact: {fact_id}")

    console.print(render_blame(trace))
    color = "green" if trace.latency_ms < BLAME_SLA_MS else "red"
    console.print(
        f"[dim]trace latency:[/dim] [{color}]{trace.latency_ms:.3f} ms[/{color}] "
        f"[dim](SLA < {BLAME_SLA_MS:.0f} ms)[/dim]"
    )


def render_rollback(diff: RollbackDiff) -> Panel:
    """Build a Git-style diff panel for a rollback preview or result."""
    lines = Text()
    for fid in diff.revoked_facts:
        lines.append(f"- {fid}  revoked\n", style="red")
    for fid in diff.rebuilt_facts:
        lines.append(f"~ {fid}  rebuilt (other valid source)\n", style="dark_orange")
    for aid in diff.flagged_actions:
        lines.append(f"! {aid}  agent action flagged\n", style="yellow")
    if not lines.plain:
        lines.append("No facts or actions depend on this source.\n", style="dim")
    lines.append(
        f"\n{len(diff.revoked_facts)} revoked, {len(diff.rebuilt_facts)} rebuilt, "
        f"{len(diff.flagged_actions)} flagged in {diff.latency_ms:.1f} ms",
        style="bold",
    )
    title = f"Rollback {'preview' if diff.preview else 'applied'}: {diff.source_id}"
    return Panel(lines, title=title, border_style="yellow" if diff.preview else "red", expand=False)


@app.command()
def rollback(
    source_id: Annotated[str, typer.Argument(help="Source ID to roll back, e.g. SRC-002.")],
    preview: Annotated[
        bool, typer.Option("--preview", help="Show the impact diff without changing anything.")
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip the confirmation prompt.")] = False,
) -> None:
    """Preview or execute a surgical rollback of a source."""
    _require_workspace()
    engine = _engine()
    with closing(get_connection(engine.db_path)) as conn:
        row = conn.execute("SELECT status FROM sources WHERE id = ?", (source_id,)).fetchone()
    if row is None:
        raise _fail(f"Unknown source_id: {source_id}")
    if row["status"] != "active":
        raise _fail(
            f"{source_id} is already {row['status']}; only active sources can be rolled back."
        )

    diff = engine.rollback(source_id, preview=True)

    console.print(render_rollback(diff))
    if preview:
        return
    if not yes and not typer.confirm(f"Apply rollback of {source_id}?", default=False):
        console.print("[dim]Rollback cancelled.[/dim]")
        raise typer.Exit(code=1)

    console.print(render_rollback(engine.rollback(source_id, preview=False)))


@app.command()
def verify() -> None:
    """Validate every hash link, Ed25519 signature, and the signed fingerprint."""
    _require_workspace()
    result = LogStore(state.data_dir).verify()
    if result.valid:
        console.print(
            Panel(
                f"[bold green]Chain intact[/bold green]: {result.checked} entries verified",
                border_style="green",
                expand=False,
            )
        )
        return

    console.print(
        Panel(
            f"[bold red]TAMPER DETECTED[/bold red] at seq {result.broken_seq} "
            f"({result.checked} entries verified before the break)\n"
            f"{escape(result.error or '')}",
            border_style="red",
            expand=False,
        )
    )
    raise typer.Exit(code=1)


@snapshot_app.command("create")
def snapshot_create() -> None:
    """Verify the log and archive a signed snapshot of the workspace."""
    _require_workspace()
    try:
        info = snapshot_ops.create_snapshot(state.data_dir)
    except ValueError as exc:
        raise _fail(str(exc)) from exc
    console.print(
        f"[green]Created[/green] [bold]{info['snapshot_id']}[/bold] at seq {info['seq']} "
        f"[dim](manifest {info['manifest_hash'][:12]})[/dim]"
    )


@snapshot_app.command("restore")
def snapshot_restore(
    snapshot_id: Annotated[
        str | None, typer.Argument(help="Snapshot ID; defaults to the latest.")
    ] = None,
) -> None:
    """Verify a snapshot's signed manifest and restore it."""
    if not (state.data_dir / "snapshots").is_dir():
        raise _fail(f"No snapshots available to restore in {state.data_dir}")
    try:
        info = snapshot_ops.restore_snapshot(state.data_dir, snapshot_id)
    except ValueError as exc:
        raise _fail(str(exc)) from exc
    console.print(
        f"[green]Restored[/green] [bold]{info['snapshot_id']}[/bold] "
        f"({', '.join(info['restored_files'])})"
    )


@snapshot_app.command("list")
def snapshot_list() -> None:
    """List verified snapshots, newest first."""
    items = snapshot_ops.list_snapshots(state.data_dir)
    if not items:
        console.print("[dim]No snapshots yet.[/dim]")
        return
    table = Table("Snapshot", "Seq", "Created", "Manifest")
    for item in items:
        table.add_row(
            item["snapshot_id"], str(item["seq"]), item["created_at"], item["manifest_hash"][:12]
        )
    console.print(table)


@app.command()
def reset(
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip the confirmation prompt.")] = False,
) -> None:
    """Replace the workspace with a freshly seeded Acme Corp baseline.

    The reset is all-or-nothing: the old workspace is moved aside with a single atomic
    rename, the baseline is seeded into a new one, and the old workspace is put back if
    seeding fails for any reason.
    """
    data_dir = state.data_dir
    if not BASELINE_DOC.is_file():
        raise _fail(f"Baseline document not found: {BASELINE_DOC}")

    backup: Path | None = None
    if data_dir.exists():
        unexpected = sorted(p.name for p in data_dir.iterdir() if not _is_workspace_entry(p.name))
        if unexpected:
            raise _fail(
                f"Refusing to reset {data_dir}: it contains non-MemGit files ({', '.join(unexpected)})."
            )
        if not yes and not typer.confirm(
            f"Delete all memory, keys, and snapshots in {data_dir}?", default=False
        ):
            console.print("[dim]Reset cancelled.[/dim]")
            raise typer.Exit(code=1)
        backup = data_dir.with_name(f"{data_dir.name}.reset-backup-{time.time_ns()}")
        try:
            data_dir.rename(backup)
        except OSError as exc:
            raise _fail(
                f"Cannot reset {data_dir}: {exc.strerror or exc}. "
                "Stop the MemGit API server (it holds the database open) and retry."
            ) from exc

    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        report = ingest_document(
            _engine(),
            uri=BASELINE_DOC.name,
            content=BASELINE_DOC.read_text(encoding="utf-8"),
            source_type="document",
        )
    except BaseException as exc:
        shutil.rmtree(data_dir, ignore_errors=True)
        if backup is not None:
            backup.rename(data_dir)
        if isinstance(exc, NotImplementedError):
            raise _fail(
                "Baseline seeding is not available yet (Team C ingestion not implemented). "
                "Workspace left unchanged."
            ) from exc
        raise

    if backup is not None:
        shutil.rmtree(backup, ignore_errors=True)
    console.print(
        f"[green]Workspace reset:[/green] {data_dir}\n"
        f"[green]Seeded baseline[/green] {report.uri} -> {report.source_id} "
        f"({report.facts_added} facts)"
    )


if __name__ == "__main__":
    app()
