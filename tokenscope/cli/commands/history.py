"""History command - manage session history."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text

from tokenscope.storage.repository import SessionRepository
from tokenscope.cli.state import get_config

app = typer.Typer(name="history", help="Manage session history", no_args_is_help=True)
console = Console()


def _get_repo() -> SessionRepository:
    """Get repository with storage path from config."""
    config = get_config()
    return SessionRepository(Path(config.config.storage.path))


@app.command()
def list(
    limit: Annotated[int, typer.Option("--limit", "-l", help="Max sessions to show")] = 20,
    offset: Annotated[int, typer.Option("--offset", help="Skip sessions")] = 0,
    agent: Annotated[Optional[str], typer.Option("--agent", "-a", help="Filter by agent")] = None,
    since: Annotated[Optional[str], typer.Option("--since", help="Start date (ISO format)")] = None,
    until: Annotated[Optional[str], typer.Option("--until", help="End date (ISO format)")] = None,
):
    """List analyzed sessions."""
    from datetime import datetime

    repo = _get_repo()

    since_dt = datetime.fromisoformat(since) if since else None
    until_dt = datetime.fromisoformat(until) if until else None

    sessions = repo.list_sessions(
        limit=limit,
        offset=offset,
        agent=agent,
        since=since_dt,
        until=until_dt,
    )

    if not sessions:
        console.print("[yellow]No sessions found[/yellow]")
        return

    table = Table(title=f"Session History ({len(sessions)} sessions)", show_header=True, header_style="bold")
    table.add_column("ID", style="cyan")
    table.add_column("Agent", style="green")
    table.add_column("Model", style="yellow")
    table.add_column("Started", style="dim")
    table.add_column("Duration", justify="right")
    table.add_column("Events", justify="right")
    table.add_column("Tokens", justify="right")
    table.add_column("Cost", justify="right")

    for s in sessions:
        duration = f"{s.duration_seconds:.0f}s" if s.duration_seconds else "N/A"
        started = s.started_at.strftime("%Y-%m-%d %H:%M") if s.started_at else "N/A"
        table.add_row(
            s.session_id[:12] + "...",
            s.agent,
            s.model or "N/A",
            started,
            duration,
            f"{s.total_events:,}",
            f"{s.total_tokens:,}",
            f"${s.total_cost:.4f}",
        )

    console.print(table)


@app.command()
def show(
    session_id: Annotated[str, typer.Argument(help="Session ID to show")],
    events: Annotated[bool, typer.Option("--events", "-e", help="Show events")] = False,
    costs: Annotated[bool, typer.Option("--costs", "-c", help="Show cost breakdowns")] = False,
    patterns: Annotated[bool, typer.Option("--patterns", "-p", help="Show patterns")] = False,
    recommendations: Annotated[bool, typer.Option("--recommendations", "-r", help="Show recommendations")] = False,
):
    """Show details for a session."""
    repo = _get_repo()
    session = repo.get_session(session_id)

    if not session:
        console.print(f"[red]Session not found: {session_id}[/red]")
        raise typer.Exit(1)

    # Main info
    console.print(Panel.fit(
        f"[bold]Session:[/bold] {session.session_id}\n"
        f"[bold]Agent:[/bold] {session.agent}\n"
        f"[bold]Model:[/bold] {session.model or 'N/A'}\n"
        f"[bold]Source:[/bold] {session.source_path}\n"
        f"[bold]Started:[/bold] {session.started_at}\n"
        f"[bold]Ended:[/bold] {session.ended_at or 'N/A'}\n"
        f"[bold]Duration:[/bold] {session.duration_seconds:.1f}s\n"
        f"[bold]Events:[/bold] {session.total_events}\n"
        f"[bold]Tokens:[/bold] {session.total_tokens:,} (actual: {session.actual_tokens:,}, "
        f"estimated: {session.estimated_tokens:,}, attributed: {session.attributed_tokens:,})\n"
        f"[bold]Cost:[/bold] ${session.total_cost:.4f} (input: ${session.input_cost:.4f}, "
        f"output: ${session.output_cost:.4f}, cache_read: ${session.cache_read_cost:.4f}, "
        f"cache_write: ${session.cache_write_cost:.4f})",
        title=f"Session: {session.session_id}",
        border_style="blue",
    ))

    # Event types
    event_table = Table(title="Event Types", show_header=True, header_style="bold")
    event_table.add_column("Type")
    event_table.add_column("Count", justify="right")
    event_table.add_row("User Messages", str(session.user_messages))
    event_table.add_row("Assistant Messages", str(session.assistant_messages))
    event_table.add_row("Tool Calls", str(session.tool_calls))
    event_table.add_row("Tool Results", str(session.tool_results))
    console.print(event_table)

    if patterns and session.patterns_detected:
        patterns_table = Table(title="Patterns Detected", show_header=True, header_style="bold")
        patterns_table.add_column("Type")
        patterns_table.add_column("Severity")
        patterns_table.add_column("Message")
        for p in session.patterns_detected:
            severity_color = {
                "critical": "red",
                "high": "red",
                "medium": "yellow",
                "low": "green",
            }.get(p.get("severity", "").lower(), "white")
            patterns_table.add_row(
                p.get("type", ""),
                f"[{severity_color}]{p.get('severity', '')}[/{severity_color}]",
                p.get("message", ""),
            )
        console.print(patterns_table)

    if recommendations and session.recommendations_generated:
        rec_table = Table(title="Recommendations", show_header=True, header_style="bold")
        rec_table.add_column("Type")
        rec_table.add_column("Priority")
        rec_table.add_column("Title")
        rec_table.add_column("Description")
        for r in session.recommendations_generated:
            priority_color = {
                "critical": "red",
                "high": "red",
                "medium": "yellow",
                "low": "green",
            }.get(r.get("priority", "").lower(), "white")
            rec_table.add_row(
                r.get("type", ""),
                f"[{priority_color}]{r.get('priority', '')}[/{priority_color}]",
                r.get("title", ""),
                r.get("description", ""),
            )
        console.print(rec_table)

    if events:
        session_events = repo.get_session_events(session_id)
        events_table = Table(title=f"Events ({len(session_events)})", show_header=True, header_style="bold")
        events_table.add_column("Time", style="dim")
        events_table.add_column("Type")
        events_table.add_column("Tokens", justify="right")
        events_table.add_column("Tool")
        events_table.add_column("Files")
        for e in session_events:
            tool = e.tool_name or ""
            files = ""
            if e.files_read:
                files = ", ".join(e.files_read[:2])
                if len(e.files_read) > 2:
                    files += f" +{len(e.files_read) - 2} more"
            events_table.add_row(
                e.timestamp.strftime("%H:%M:%S"),
                e.event_type,
                str(e.total_tokens),
                tool,
                files,
            )
        console.print(events_table)

    if costs:
        cost_breakdowns = repo.get_session_cost_breakdowns(session_id)
        if cost_breakdowns:
            # Group by dimension
            by_dimension: dict[str, list] = {}
            for cb in cost_breakdowns:
                if cb.group_by not in by_dimension:
                    by_dimension[cb.group_by] = []
                by_dimension[cb.group_by].append(cb)

            for dimension, breakdowns in by_dimension.items():
                cost_table = Table(title=f"Cost by {dimension}", show_header=True, header_style="bold")
                cost_table.add_column(dimension.title())
                cost_table.add_column("Events", justify="right")
                cost_table.add_column("Tokens", justify="right")
                cost_table.add_column("Cost", justify="right")
                for cb in breakdowns:
                    cost_table.add_row(
                        cb.group_value,
                        str(cb.event_count),
                        f"{cb.input_tokens + cb.output_tokens:,}",
                        f"${cb.total_cost:.4f}",
                    )
                console.print(cost_table)


@app.command()
def stats():
    """Show history statistics."""
    repo = _get_repo()
    stats = repo.get_stats()

    console.print(Panel.fit(
        f"[bold]Total Sessions:[/bold] {stats['total_sessions']:,}\n"
        f"[bold]Total Events:[/bold] {stats['total_events']:,}\n"
        f"[bold]Total Tokens:[/bold] {stats['total_tokens']:,}\n"
        f"[bold]Total Cost:[/bold] ${stats['total_cost']:.4f}",
        title="History Statistics",
        border_style="green",
    ))

    if stats["by_agent"]:
        agent_table = Table(title="By Agent", show_header=True, header_style="bold")
        agent_table.add_column("Agent")
        agent_table.add_column("Sessions", justify="right")
        for agent, count in sorted(stats["by_agent"].items()):
            agent_table.add_row(agent, str(count))
        console.print(agent_table)

    if stats["by_model"]:
        model_table = Table(title="By Model", show_header=True, header_style="bold")
        model_table.add_column("Model")
        model_table.add_column("Sessions", justify="right")
        for model, count in sorted(stats["by_model"].items()):
            model_table.add_row(model, str(count))
        console.print(model_table)


@app.command()
def clear(
    confirm: Annotated[bool, typer.Option("--yes", "-y", help="Confirm deletion")] = False,
    session_id: Annotated[Optional[str], typer.Option("--session", help="Delete specific session")] = None,
):
    """Clear history."""
    repo = _get_repo()

    if session_id:
        if not confirm:
            console.print("[red]Use --yes to confirm session deletion[/red]")
            raise typer.Exit(1)
        if repo.delete_session(session_id):
            console.print(f"[green]Deleted session: {session_id}[/green]")
        else:
            console.print(f"[red]Session not found: {session_id}[/red]")
    else:
        if not confirm:
            console.print("[red]Use --yes to confirm clearing all history[/red]")
            raise typer.Exit(1)
        count = repo.clear_all()
        console.print(f"[green]Cleared {count} sessions from history[/green]")


@app.command(name="export")
def export_cmd(
    session_id: Annotated[str, typer.Argument(help="Session ID to export")],
    format: Annotated[
        str,
        typer.Option("--format", "-f", help="Export format: json, csv, markdown"),
    ] = "json",
    output: Annotated[Optional[str], typer.Option("--output", "-o", help="Output file")] = None,
):
    """Export session from history."""
    import json
    from pathlib import Path

    repo = _get_repo()
    session = repo.get_session(session_id)

    if not session:
        console.print(f"[red]Session not found: {session_id}[/red]")
        raise typer.Exit(1)

    events = repo.get_session_events(session_id)
    costs = repo.get_session_cost_breakdowns(session_id)

    data = {
        "session": {
            "id": session.session_id,
            "agent": session.agent,
            "model": session.model,
            "source_path": session.source_path,
            "started_at": session.started_at.isoformat() if session.started_at else None,
            "ended_at": session.ended_at.isoformat() if session.ended_at else None,
            "duration_seconds": session.duration_seconds,
            "total_events": session.total_events,
            "total_tokens": session.total_tokens,
            "actual_tokens": session.actual_tokens,
            "estimated_tokens": session.estimated_tokens,
            "attributed_tokens": session.attributed_tokens,
            "total_cost": session.total_cost,
            "input_cost": session.input_cost,
            "output_cost": session.output_cost,
            "cache_read_cost": session.cache_read_cost,
            "cache_write_cost": session.cache_write_cost,
            "event_types": {
                "user_messages": session.user_messages,
                "assistant_messages": session.assistant_messages,
                "tool_calls": session.tool_calls,
                "tool_results": session.tool_results,
            },
            "patterns": session.patterns_detected or [],
            "recommendations": session.recommendations_generated or [],
        },
        "events": [
            {
                "event_id": e.event_id,
                "event_type": e.event_type,
                "timestamp": e.timestamp.isoformat(),
                "model": e.model,
                "token_source": e.token_source,
                "input_tokens": e.input_tokens,
                "output_tokens": e.output_tokens,
                "cache_read_tokens": e.cache_read_tokens,
                "cache_write_tokens": e.cache_write_tokens,
                "total_tokens": e.total_tokens,
                "tool_name": e.tool_name,
                "tool_input": e.tool_input,
                "tool_output": e.tool_output,
                "files_read": e.files_read,
                "files_written": e.files_written,
                "token_delta": e.token_delta,
                "cumulative_tokens": e.cumulative_tokens,
            }
            for e in events
        ],
        "cost_breakdowns": [
            {
                "group_by": c.group_by,
                "group_value": c.group_value,
                "input_cost": c.input_cost,
                "output_cost": c.output_cost,
                "cache_read_cost": c.cache_read_cost,
                "cache_write_cost": c.cache_write_cost,
                "total_cost": c.total_cost,
                "input_tokens": c.input_tokens,
                "output_tokens": c.output_tokens,
                "cache_read_tokens": c.cache_read_tokens,
                "cache_write_tokens": c.cache_write_tokens,
                "event_count": c.event_count,
            }
            for c in costs
        ],
    }

    if format == "json":
        content = json.dumps(data, indent=2)
    elif format == "csv":
        import csv
        import io
        output_io = io.StringIO()
        if events:
            writer = csv.DictWriter(output_io, fieldnames=events[0].__dict__.keys())
            writer.writeheader()
            for e in events:
                writer.writerow(e.__dict__)
        content = output_io.getvalue()
    elif format == "markdown":
        content = f"# Session: {session.session_id}\n\n"
        content += f"**Agent:** {session.agent}  \n"
        content += f"**Model:** {session.model or 'N/A'}  \n"
        content += f"**Tokens:** {session.total_tokens:,}  \n"
        content += f"**Cost:** ${session.total_cost:.4f}  \n\n"
        content += "## Events\n\n"
        content += "| Time | Type | Tokens | Tool | Files |\n"
        content += "|------|------|--------|------|-------|\n"
        for e in events:
            tool = e.tool_name or ""
            files = ", ".join(e.files_read) if e.files_read else ""
            content += f"| {e.timestamp.strftime('%H:%M:%S')} | {e.event_type} | {e.total_tokens} | {tool} | {files} |\n"
    else:
        console.print(f"[red]Unknown format: {format}[/red]")
        raise typer.Exit(1)

    if output:
        Path(output).write_text(content)
        console.print(f"[green]Exported to {output}[/green]")
    else:
        console.print(content)