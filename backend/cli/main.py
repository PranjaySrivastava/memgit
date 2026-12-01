"""MemGit command-line interface (Team D)."""

import typer
from rich.console import Console

app = typer.Typer(
    name="memgit",
    help="Agent Memory Version Control CLI (ingest, ask, blame, rollback, verify, snapshot).",
    no_args_is_help=True,
)
console = Console()


@app.callback()
def main() -> None:
    """Agent Memory Version Control CLI."""


@app.command()
def version() -> None:
    """Print MemGit CLI version."""
    console.print("[bold cyan]memgit[/bold cyan] v0.1.0")


if __name__ == "__main__":
    app()
