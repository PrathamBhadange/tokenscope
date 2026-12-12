"""Report command - generate formatted reports."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from tokenscope.cli.commands.analyze import _resolve_sessions
from tokenscope.cli.options import (
    AgentOption,
    ModelOption,
    SinceOption,
    UntilOption,
    IncludeOption,
    ExcludeOption,
)
from tokenscope.reporting.generator import ReportGenerator
from tokenscope.cli.state import get_config
from tokenscope.storage.repository import SessionRepository
from tokenscope.parsers.registry import get_registry
from tokenscope.analysis.costs.calculator import calculate_session_costs
from tokenscope.analysis.patterns.detector import detect_patterns
from tokenscope.analysis.recommendations.engine import generate_recommendations
from tokenscope.analysis.tokens.pipeline import enrich_session_tokens
from tokenscope.cli.commands.analyze import _save_to_storage

app = typer.Typer(name="report", help="Generate formatted reports", no_args_is_help=True)
console = Console()


@app.command()
def generate(
    paths: Annotated[
        list[Path],
        typer.Argument(help="Session file(s) or directory(ies) to report on"),
    ] = [],
    all_sessions: Annotated[
        bool,
        typer.Option("--all", help="Auto-discover all sessions in default locations"),
    ] = False,
    format: Annotated[
        str,
        typer.Option("--format", "-f", help="Output format: table, json, markdown, csv"),
    ] = "table",
    section: Annotated[
        list[str],
        typer.Option("--section", "-s", help="Report sections to include"),
    ] = [],
    output: Annotated[
        Optional[Path],
        typer.Option("--output", "-o", help="Output file"),
    ] = None,
    agent: AgentOption = None,
    model: ModelOption = None,
    since: SinceOption = None,
    until: UntilOption = None,
    include: IncludeOption = None,
    exclude: ExcludeOption = None,
    storage: Annotated[
        bool,
        typer.Option("--storage", help="Save results to SQLite history"),
    ] = False,
    from_storage: Annotated[
        bool,
        typer.Option("--from-storage", help="Load session from SQLite storage"),
    ] = False,
):
    """Generate a formatted report for session(s)."""
    config = get_config()

    if from_storage:
        _report_from_storage(paths, format, output, section, storage)
    else:
        _report_from_files(
            paths, all_sessions, format, output, section, agent, model, since, until,
            include, exclude, storage
        )


def _report_from_files(
    paths: list[Path],
    all_sessions: bool,
    format: str,
    output: Optional[Path],
    section: list[str],
    agent: Optional[str],
    model: Optional[str],
    since: Optional[str],
    until: Optional[str],
    include: list[str],
    exclude: list[str],
    storage_enabled: bool,
) -> None:
    """Report by analyzing session files."""
    config = get_config()

    exclude_paths = [output] if output else []
    session_paths = _resolve_sessions(paths, all_sessions, exclude_paths)
    if not session_paths:
        console.print("[red]No session files found[/red]")
        raise typer.Exit(1)

    console.print(f"[cyan]Found {len(session_paths)} session(s) to analyze[/cyan]")

    registry = get_registry()
    all_events = []

    for session_path in session_paths:
        console.print(f"  Parsing [bold]{session_path.name}[/bold]...")
        try:
            events = list(registry.parse_session(
                session_path,
                agent=agent,
                config=config.config.parsers.model_dump() if config.config.parsers else None,
            ))
            all_events.extend(events)
            console.print(f"    [green]✓[/green] {len(events)} events")
        except Exception as e:
            console.print(f"    [red]✗[/red] Failed: {e}")

    if not all_events:
        console.print("[yellow]No events parsed[/yellow]")
        raise typer.Exit(0)

    console.print(f"[cyan]Total events: {len(all_events)}[/cyan]")

    console.print("[cyan]Running token enrichment...[/cyan]")
    events = enrich_session_tokens(all_events, config)

    console.print("[cyan]Calculating costs...[/cyan]")
    total_cost = calculate_session_costs(events, config)

    console.print("[cyan]Detecting patterns...[/cyan]")
    patterns = detect_patterns(events, config)

    console.print("[cyan]Generating recommendations...[/cyan]")
    recommendations = generate_recommendations(events, patterns)

    if storage_enabled and config.config.storage.enabled:
        _save_to_storage(session_paths[0], events, patterns, recommendations, total_cost, config)

    # Generate report
    generator = ReportGenerator(config, console)
    if section:
        # Filter sections
        config.config.report.sections = section
    session_id = session_paths[0].stem if len(session_paths) == 1 else f"multi-session-{len(session_paths)}"
    generator.generate(events, patterns, recommendations, session_id)

    if output and format != "table":
        if format == "json":
            generator.export_json(events, patterns, recommendations, output)
        elif format == "csv":
            generator.export_csv(events, output)
        elif format == "markdown":
            generator.export_markdown(events, patterns, recommendations, output)


def _report_from_storage(
    session_refs: list[Path],
    format: str,
    output: Optional[Path],
    section: list[str],
    storage_enabled: bool,
) -> None:
    """Report from SQLite storage."""
    config = get_config()
    repo = SessionRepository(Path(config.config.storage.path))

    if not session_refs:
        console.print("[red]Session ID required when using --from-storage[/red]")
        raise typer.Exit(1)

    session_id = session_refs[0].stem if len(session_refs) == 1 else session_refs[0].name
    session = repo.get_session(session_id)

    if not session:
        console.print(f"[red]Session not found in storage: {session_id}[/red]")
        raise typer.Exit(1)

    events = repo.get_session_events(session_id)
    patterns = session.patterns_detected or []
    recommendations = session.recommendations_generated or []

    # Display summary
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

    # Token sources
    token_table = Table(title="Token Sources", show_header=True, header_style="bold")
    token_table.add_column("Source")
    token_table.add_column("Tokens", justify="right")
    token_table.add_row("Actual", f"{session.actual_tokens:,}")
    token_table.add_row("Estimated", f"{session.estimated_tokens:,}")
    token_table.add_row("Attributed", f"{session.attributed_tokens:,}")
    console.print(token_table)

    # Cost breakdown
    cost_table = Table(title="Cost Breakdown", show_header=True, header_style="bold")
    cost_table.add_column("Component")
    cost_table.add_column("Cost (USD)", justify="right")
    cost_table.add_row("Input", f"${session.input_cost:.6f}")
    cost_table.add_row("Output", f"${session.output_cost:.6f}")
    cost_table.add_row("Cache Read", f"${session.cache_read_cost:.6f}")
    cost_table.add_row("Cache Write", f"${session.cache_write_cost:.6f}")
    cost_table.add_row("[bold]Total[/bold]", f"[bold]${session.total_cost:.6f}[/bold]")
    console.print(cost_table)

    # Patterns
    if patterns and ("patterns" in section or not section):
        patterns_table = Table(title="Patterns Detected", show_header=True, header_style="bold")
        patterns_table.add_column("Type")
        patterns_table.add_column("Severity")
        patterns_table.add_column("Message")
        for p in patterns:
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

    # Recommendations
    if recommendations and ("recommendations" in section or not section):
        rec_table = Table(title="Recommendations", show_header=True, header_style="bold")
        rec_table.add_column("Type")
        rec_table.add_column("Priority")
        rec_table.add_column("Title")
        rec_table.add_column("Description")
        for r in recommendations:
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

    # Events (if requested)
    if events and ("events" in section or not section):
        events_table = Table(title=f"Events ({len(events)})", show_header=True, header_style="bold")
        events_table.add_column("Time", style="dim")
        events_table.add_column("Type")
        events_table.add_column("Tokens", justify="right")
        events_table.add_column("Tool")
        events_table.add_column("Files")
        for e in events:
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

    # Export if requested
    if output and format != "table":
        _export_storage_data(session, events, patterns, recommendations, format, output)


def _export_storage_data(
    session,
    events,
    patterns,
    recommendations,
    format: str,
    output: Path,
) -> None:
    """Export storage data to file."""
    import json
    import csv
    import io
    from datetime import datetime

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
            "patterns": patterns,
            "recommendations": recommendations,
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
    }

    if format == "json":
        content = json.dumps(data, indent=2)
    elif format == "csv":
        if not events:
            console.print("[red]CSV export requires events[/red]")
            raise typer.Exit(1)
        output_io = io.StringIO()
        writer = csv.DictWriter(output_io, fieldnames=data["events"][0].keys())
        writer.writeheader()
        writer.writerows(data["events"])
        content = output_io.getvalue()
    elif format == "markdown":
        content = f"# Session: {session.session_id}\n\n"
        content += f"**Agent:** {session.agent}  \n"
        content += f"**Model:** {session.model or 'N/A'}  \n"
        content += f"**Tokens:** {session.total_tokens:,}  \n"
        content += f"**Cost:** ${session.total_cost:.4f}  \n\n"
        if patterns:
            content += "## Patterns\n\n"
            for p in patterns:
                content += f"- **{p.get('type', '')}** ({p.get('severity', '')}): {p.get('message', '')}\n"
            content += "\n"
        if recommendations:
            content += "## Recommendations\n\n"
            for r in recommendations:
                content += f"- **{r.get('title', '')}** [{r.get('priority', '')}]: {r.get('description', '')}\n"
            content += "\n"
        if events:
            content += "## Events\n\n"
            content += "| Time | Type | Tokens | Tool | Files |\n"
            content += "|------|------|--------|------|-------|\n"
            for e in data["events"]:
                tool = e.get("tool_name", "")
                files = ", ".join(e.get("files_read", [])) if e.get("files_read") else ""
                content += f"| {e['timestamp'][:19]} | {e['event_type']} | {e['total_tokens']} | {tool} | {files} |\n"
    else:
        console.print(f"[red]Unknown format: {format}[/red]")
        raise typer.Exit(1)

    output.write_text(content)
    console.print(f"[green]Exported to {output}[/green]")