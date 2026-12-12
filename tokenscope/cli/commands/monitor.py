"""Monitor command - real-time session monitoring."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.panel import Panel

from tokenscope.cli.state import get_config
from tokenscope.monitoring.watcher import SessionWatcher, create_watcher, WATCHDOG_AVAILABLE

app = typer.Typer(name="monitor", help="Real-time session monitoring", no_args_is_help=True)
console = Console()


@app.command()
def watch(
    paths: Annotated[
        list[Path],
        typer.Argument(help="Directories to watch"),
    ] = [],
    interval: Annotated[
        float,
        typer.Option("--interval", "-i", help="Polling interval (seconds)"),
    ] = 2.0,
    analyze: Annotated[
        bool,
        typer.Option("--analyze", "-a", help="Auto-analyze new sessions"),
    ] = False,
    storage: Annotated[
        Optional[Path],
        typer.Option("--storage", "-s", help="SQLite storage path for auto-analysis"),
    ] = None,
    model: Annotated[
        Optional[str],
        typer.Option("--model", "-m", help="Model for cost estimation"),
    ] = None,
    agent: Annotated[
        Optional[str],
        typer.Option("--agent", help="Agent type for recommendations"),
    ] = None,
):
    """Watch for new/modified session files and optionally analyze them."""
    if not WATCHDOG_AVAILABLE:
        console.print("[red]watchdog package not installed. Run: pip install watchdog[/red]")
        raise typer.Exit(1)

    if not paths:
        paths = [
            Path.home() / ".claude" / "sessions",
            Path.home() / ".codex" / "sessions",
            Path.home() / ".cursor" / "sessions",
            Path.cwd(),
        ]

    # Filter to existing paths
    paths = [p for p in paths if p.exists()]
    if not paths:
        console.print("[yellow]No watch paths exist[/yellow]")
        raise typer.Exit(0)

    console.print(Panel.fit(
        f"[bold]Monitoring[/bold] {len(paths)} director{'y' if len(paths) == 1 else 'ies'}\n"
        f"Interval: {interval}s\n"
        f"Auto-analyze: {'Yes' if analyze else 'No'}\n"
        f"Storage: {storage or 'Disabled'}\n"
        f"Press Ctrl+C to stop",
        title="Session Monitor",
        border_style="blue",
    ))

    # Track recent sessions
    recent_sessions: dict[str, float] = {}

    def on_change(path: Path):
        key = str(path)
        now = __import__("time").time()

        # Debounce
        if key in recent_sessions and now - recent_sessions[key] < interval:
            return
        recent_sessions[key] = now

        console.print(f"[green]Detected:[/green] {path.name}")

    watcher = create_watcher(
        paths=paths,
        callback=on_change if not analyze else None,
        storage_path=storage if analyze else None,
        model=model,
        agent=agent,
        debounce_seconds=interval,
    )

    if not watcher:
        console.print("[yellow]No valid watch paths[/yellow]")
        raise typer.Exit(0)

    watcher.start()

    try:
        # Keep alive with live display
        with Live(_create_status_table(paths, recent_sessions), refresh_per_second=1) as live:
            while True:
                time.sleep(interval)
                live.update(_create_status_table(paths, recent_sessions))
    except KeyboardInterrupt:
        console.print("\n[yellow]Stopping monitor...[/yellow]")
    finally:
        watcher.stop()


@app.command()
def tail(
    session: Annotated[Path, typer.Argument(help="Session file to tail")],
    follow: Annotated[bool, typer.Option("--follow/--no-follow", "-f", help="Follow new lines")] = True,
    lines: Annotated[int, typer.Option("--lines", "-n", help="Initial lines to show")] = 50,
):
    """Tail a session file in real-time (like tail -f)."""
    if not session.exists():
        console.print(f"[red]File not found: {session}[/red]")
        raise typer.Exit(1)

    console.print(f"[cyan]Tailing {session.name}...[/cyan] (Ctrl+C to stop)")

    try:
        with open(session) as f:
            # Read last N lines
            all_lines = f.readlines()
            for line in all_lines[-lines:]:
                console.print(line.rstrip())

            if follow:
                # Follow new lines
                while True:
                    line = f.readline()
                    if line:
                        console.print(line.rstrip())
                    else:
                        time.sleep(0.5)
    except KeyboardInterrupt:
        console.print("\n[yellow]Stopped[/yellow]")


def _create_status_table(paths: list[Path], recent: dict[str, float]) -> Table:
    """Create status table for live display."""
    table = Table(title="Monitor Status", show_header=True, header_style="bold")
    table.add_column("Path")
    table.add_column("Status")
    table.add_column("Recent Changes", justify="right")

    for path in paths:
        status = "[green]Watching[/green]" if path.exists() else "[red]Missing[/red]"
        recent_count = sum(1 for k, v in recent.items() if k.startswith(str(path)) and time.time() - v < 60)
        table.add_row(str(path), status, str(recent_count))

    return table