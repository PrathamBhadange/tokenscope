"""Compare command - compare multiple sessions."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text

from tokenscope.analysis.trends.analyzer import TrendAnalyzer
from tokenscope.storage.repository import SessionRepository
from tokenscope.cli.state import get_config

app = typer.Typer(name="compare", help="Compare multiple sessions", no_args_is_help=True)
console = Console()


def _get_repo(storage: bool) -> SessionRepository:
    """Get repository with storage path if enabled."""
    if storage:
        config = get_config()
        return SessionRepository(Path(config.config.storage.path))
    return SessionRepository()


@app.command()
def compare(
    session_a: Annotated[str, typer.Argument(help="First session ID or file path")],
    session_b: Annotated[str, typer.Argument(help="Second session ID or file path")],
    metric: Annotated[
        str,
        typer.Option("--metric", "-m", help="Metric to compare: tokens, cost, duration, events"),
    ] = "tokens",
    from_storage: Annotated[
        bool,
        typer.Option("--storage", "-s", help="Load sessions from SQLite storage"),
    ] = False,
    output: Annotated[
        Optional[Path],
        typer.Option("--output", "-o", help="Output file for comparison (JSON)"),
    ] = None,
):
    """Compare two sessions side by side."""
    analyzer = TrendAnalyzer(_get_repo(from_storage))

    # Resolve session IDs
    id_a = _resolve_session_id(session_a, from_storage)
    id_b = _resolve_session_id(session_b, from_storage)

    try:
        result = analyzer.compare_sessions(id_a, id_b)
    except ValueError as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)

    _display_comparison(result, console)

    if output:
        import json
        output.write_text(json.dumps(result, indent=2, default=str))
        console.print(f"[green]Comparison saved to {output}[/green]")


@app.command()
def trends(
    since: Annotated[
        Optional[str],
        typer.Option("--since", help="Start date (ISO format, e.g., 2024-01-01)"),
    ] = None,
    until: Annotated[
        Optional[str],
        typer.Option("--until", help="End date (ISO format)"),
    ] = None,
    granularity: Annotated[
        str,
        typer.Option("--granularity", "-g", help="Time bucket: hour, day, week"),
    ] = "day",
    agent: Annotated[
        Optional[str],
        typer.Option("--agent", "-a", help="Filter by agent"),
    ] = None,
    output: Annotated[
        Optional[Path],
        typer.Option("--output", "-o", help="Output file (JSON)"),
    ] = None,
    show_chart: Annotated[
        bool,
        typer.Option("--chart", help="Show ASCII chart in terminal"),
    ] = False,
    from_storage: Annotated[
        bool,
        typer.Option("--storage", "-s", help="Load sessions from SQLite storage"),
    ] = False,
):
    """Show historical trends across sessions."""
    from datetime import datetime

    analyzer = TrendAnalyzer(_get_repo(from_storage))

    since_dt = datetime.fromisoformat(since) if since else None
    until_dt = datetime.fromisoformat(until) if until else None

    analysis = analyzer.analyze(
        since=since_dt,
        until=until_dt,
        granularity=granularity,
        agent=agent,
    )

    _display_trends(analysis, console, show_chart)

    if output:
        import json
        output.write_text(json.dumps({
            "period_start": analysis.period_start.isoformat(),
            "period_end": analysis.period_end.isoformat(),
            "granularity": analysis.granularity,
            "total_sessions": analysis.total_sessions,
            "total_tokens": analysis.total_tokens,
            "total_cost": analysis.total_cost,
            "avg_tokens_per_session": analysis.avg_tokens_per_session,
            "avg_cost_per_session": analysis.avg_cost_per_session,
            "token_growth_rate": analysis.token_growth_rate,
            "cost_growth_rate": analysis.cost_growth_rate,
            "peak_tokens": analysis.peak_tokens,
            "peak_cost": analysis.peak_cost,
            "peak_timestamp": analysis.peak_timestamp.isoformat() if analysis.peak_timestamp else None,
            "by_agent": analysis.by_agent,
            "by_model": analysis.by_model,
            "points": [
                {
                    "timestamp": p.timestamp.isoformat(),
                    "total_tokens": p.total_tokens,
                    "total_cost": p.total_cost,
                    "event_count": p.event_count,
                    "session_count": p.session_count,
                    "avg_tokens_per_session": p.avg_tokens_per_session,
                    "avg_cost_per_session": p.avg_cost_per_session,
                }
                for p in analysis.points
            ],
        }, indent=2))
        console.print(f"[green]Trends saved to {output}[/green]")


def _resolve_session_id(session_ref: str, from_storage: bool) -> str:
    """Resolve session reference to ID."""
    if from_storage:
        # Assume it's already a session ID
        return session_ref

    # If it's a file path, use the stem
    path = Path(session_ref)
    if path.exists():
        return path.stem

    # Otherwise treat as session ID
    return session_ref


def _display_comparison(result: dict, console: Console) -> None:
    """Display session comparison in terminal."""
    a = result["session_a"]
    b = result["session_b"]
    diff = result["diff"]

    # Header
    console.print(Panel.fit(
        f"[bold]Session Comparison[/bold]\n"
        f"[cyan]A:[/cyan] {a['id']} ({a['agent']})\n"
        f"[cyan]B:[/cyan] {b['id']} ({b['agent']})",
        title="Compare",
        border_style="blue",
    ))

    # Summary table
    table = Table(title="Summary", show_header=True, header_style="bold")
    table.add_column("Metric")
    table.add_column("Session A", justify="right")
    table.add_column("Session B", justify="right")
    table.add_column("Diff", justify="right")
    table.add_column("Change", justify="right")

    def fmt_num(n: int) -> str:
        return f"{n:,}"

    def fmt_cost(c: float) -> str:
        return f"${c:.4f}"

    def fmt_pct(p: Optional[float]) -> str:
        if p is None:
            return "N/A"
        color = "green" if p < 0 else "red" if p > 10 else "yellow"
        return f"[{color}]{p:+.1f}%[/{color}]"

    # Tokens
    t = diff["tokens"]
    table.add_row(
        "Total Tokens",
        fmt_num(t["a"]),
        fmt_num(t["b"]),
        fmt_num(t["diff"]),
        fmt_pct(t["pct_change"]),
    )

    # Cost
    c = diff["cost"]
    table.add_row(
        "Total Cost",
        fmt_cost(c["a"]),
        fmt_cost(c["b"]),
        fmt_cost(c["diff"]),
        fmt_pct(c["pct_change"]),
    )

    # Duration
    d = diff["duration"]
    table.add_row(
        "Duration (s)",
        f"{d['a']:.1f}",
        f"{d['b']:.1f}",
        f"{d['diff']:+.1f}",
        "",
    )

    # Events
    e = diff["events"]
    table.add_row(
        "Total Events",
        fmt_num(e["a"]),
        fmt_num(e["b"]),
        fmt_num(e["diff"]),
        "",
    )

    console.print(table)

    # Token sources breakdown
    sources_table = Table(title="Token Sources", show_header=True, header_style="bold")
    sources_table.add_column("Source")
    sources_table.add_column("Session A", justify="right")
    sources_table.add_column("Session B", justify="right")
    sources_table.add_column("Diff", justify="right")

    for source in ["actual", "estimated", "attributed"]:
        s = diff["token_sources"][source]
        sources_table.add_row(
            source.capitalize(),
            fmt_num(s["a"]),
            fmt_num(s["b"]),
            fmt_num(s["diff"]),
        )

    console.print(sources_table)

    # Event types
    events_table = Table(title="Event Types", show_header=True, header_style="bold")
    events_table.add_column("Type")
    events_table.add_column("Session A", justify="right")
    events_table.add_column("Session B", justify="right")
    events_table.add_column("Diff", justify="right")

    for etype in ["user_messages", "assistant_messages", "tool_calls", "tool_results"]:
        d = diff["event_types"][etype]
        color = "green" if d < 0 else "red" if d > 0 else ""
        events_table.add_row(
            etype.replace("_", " ").title(),
            fmt_num(a["event_types"][etype]),
            fmt_num(b["event_types"][etype]),
            f"[{color}]{d:+d}[/{color}]" if color else f"{d:+d}",
        )

    console.print(events_table)

    # Cost components
    cost_table = Table(title="Cost Components", show_header=True, header_style="bold")
    cost_table.add_column("Component")
    cost_table.add_column("Session A", justify="right")
    cost_table.add_column("Session B", justify="right")
    cost_table.add_column("Diff", justify="right")

    for comp in ["input", "output", "cache_read", "cache_write"]:
        d = diff["cost_components"][comp]
        cost_table.add_row(
            comp.replace("_", " ").title(),
            fmt_cost(a["input_cost"] if comp == "input" else
                     a["output_cost"] if comp == "output" else
                     a["cache_read_cost"] if comp == "cache_read" else
                     a["cache_write_cost"]),
            fmt_cost(b["input_cost"] if comp == "input" else
                     b["output_cost"] if comp == "output" else
                     b["cache_read_cost"] if comp == "cache_read" else
                     b["cache_write_cost"]),
            fmt_cost(d),
        )

    console.print(cost_table)


def _display_trends(analysis, console: Console, show_chart: bool) -> None:
    """Display trends analysis in terminal."""
    console.print(Panel.fit(
        f"[bold]Historical Trends[/bold]\n"
        f"Period: {analysis.period_start.date()} to {analysis.period_end.date()}\n"
        f"Granularity: {analysis.granularity}\n"
        f"Sessions: {analysis.total_sessions}\n"
        f"Total Tokens: {analysis.total_tokens:,}\n"
        f"Total Cost: ${analysis.total_cost:.4f}\n"
        f"Token Growth: {analysis.token_growth_rate:+.1f}%/period\n"
        f"Cost Growth: {analysis.cost_growth_rate:+.1f}%/period",
        title="Trends",
        border_style="green",
    ))

    # Summary table
    table = Table(title="Summary", show_header=True, header_style="bold")
    table.add_column("Metric")
    table.add_column("Value", justify="right")

    table.add_row("Avg Tokens/Session", f"{analysis.avg_tokens_per_session:,.0f}")
    table.add_row("Avg Cost/Session", f"${analysis.avg_cost_per_session:.4f}")
    table.add_row("Peak Tokens", f"{analysis.peak_tokens:,}")
    table.add_row("Peak Cost", f"${analysis.peak_cost:.4f}")
    if analysis.peak_timestamp:
        table.add_row("Peak Time", analysis.peak_timestamp.strftime("%Y-%m-%d %H:%M"))

    console.print(table)

    # By agent
    if analysis.by_agent:
        agent_table = Table(title="By Agent", show_header=True, header_style="bold")
        agent_table.add_column("Agent")
        agent_table.add_column("Sessions", justify="right")
        agent_table.add_column("Tokens", justify="right")
        agent_table.add_column("Cost", justify="right")
        agent_table.add_column("Avg Tokens", justify="right")
        agent_table.add_column("Avg Cost", justify="right")

        for agent, data in sorted(analysis.by_agent.items()):
            agent_table.add_row(
                agent,
                str(int(data["sessions"])),
                f"{int(data['tokens']):,}",
                f"${data['cost']:.4f}",
                f"{data['avg_tokens']:,.0f}",
                f"${data['avg_cost']:.4f}",
            )

        console.print(agent_table)

    # By model
    if analysis.by_model:
        model_table = Table(title="By Model", show_header=True, header_style="bold")
        model_table.add_column("Model")
        model_table.add_column("Sessions", justify="right")
        model_table.add_column("Tokens", justify="right")
        model_table.add_column("Cost", justify="right")
        model_table.add_column("Avg Tokens", justify="right")
        model_table.add_column("Avg Cost", justify="right")

        for model, data in sorted(analysis.by_model.items()):
            model_table.add_row(
                model,
                str(int(data["sessions"])),
                f"{int(data['tokens']):,}",
                f"${data['cost']:.4f}",
                f"{data['avg_tokens']:,.0f}",
                f"${data['avg_cost']:.4f}",
            )

        console.print(model_table)

    # ASCII chart
    if show_chart and analysis.points:
        console.print("\n[bold]Token Trend Chart[/bold]")
        _print_ascii_chart(analysis.points, console)


def _print_ascii_chart(points: list, console: Console) -> None:
    """Print a simple ASCII chart."""
    if not points:
        return

    max_tokens = max(p.total_tokens for p in points)
    if max_tokens == 0:
        return

    width = 60
    for p in points:
        bar_len = int((p.total_tokens / max_tokens) * width)
        bar = "█" * bar_len
        label = p.timestamp.strftime("%m-%d %H:%M")
        console.print(f"{label} │{bar} {p.total_tokens:,}")