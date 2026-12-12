"""Export command - export session data."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console

from tokenscope.cli.commands.analyze import analyze_command
from tokenscope.cli.options import (
    AgentOption,
    ModelOption,
    SinceOption,
    UntilOption,
    IncludeOption,
    ExcludeOption,
)
from tokenscope.storage.repository import SessionRepository
from tokenscope.cli.state import get_config

app = typer.Typer(name="export", help="Export session data", no_args_is_help=True)
console = Console()


def _get_repo() -> SessionRepository:
    """Get repository with storage path from config."""
    config = get_config()
    return SessionRepository(Path(config.config.storage.path))


@app.command(name="export")
def export_cmd(
    session: Annotated[str, typer.Argument(help="Session ID or file path to export")],
    format: Annotated[
        str,
        typer.Option("--format", "-f", help="Export format: json, csv, markdown"),
    ] = "json",
    output: Annotated[
        Optional[Path],
        typer.Option("--output", "-o", help="Output file"),
    ] = None,
    events: Annotated[
        bool,
        typer.Option("--events", help="Export raw normalized events"),
    ] = False,
    analysis: Annotated[
        bool,
        typer.Option("--analysis", help="Export analysis results"),
    ] = False,
    from_storage: Annotated[
        bool,
        typer.Option("--storage", "-s", help="Load from SQLite storage instead of file"),
    ] = False,
):
    """Export session data."""
    if from_storage:
        _export_from_storage(session, format, output, events, analysis)
    else:
        _export_from_file(Path(session), format, output, events, analysis)


def _export_from_file(
    session_path: Path,
    format: str,
    output: Optional[Path],
    include_events: bool,
    include_analysis: bool,
) -> None:
    """Export by analyzing a session file."""
    if not session_path.exists():
        console.print(f"[red]Session file not found: {session_path}[/red]")
        raise typer.Exit(1)

    # Run analysis without report
    analyze_command(
        paths=[session_path],
        all_sessions=False,
        agent=None,
        model=None,
        since=None,
        until=None,
        include=[],
        exclude=[],
        output=output,
        format=format,
        no_report=True,
    )


def _export_from_storage(
    session_id: str,
    format: str,
    output: Optional[Path],
    include_events: bool,
    include_analysis: bool,
) -> None:
    """Export session from SQLite storage."""
    import json

    repo = _get_repo()
    session = repo.get_session(session_id)

    if not session:
        console.print(f"[red]Session not found in storage: {session_id}[/red]")
        raise typer.Exit(1)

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
        },
    }

    if include_analysis:
        data["session"]["patterns"] = session.patterns_detected or []
        data["session"]["recommendations"] = session.recommendations_generated or []

        costs = repo.get_session_cost_breakdowns(session_id)
        data["cost_breakdowns"] = [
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
        ]

    if include_events:
        events = repo.get_session_events(session_id)
        data["events"] = [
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
        ]

    if format == "json":
        content = json.dumps(data, indent=2)
    elif format == "csv":
        if not include_events or "events" not in data:
            console.print("[red]CSV export requires --events flag[/red]")
            raise typer.Exit(1)
        import csv
        import io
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

        if include_analysis and session.patterns_detected:
            content += "## Patterns\n\n"
            for p in session.patterns_detected:
                content += f"- **{p.get('type', '')}** ({p.get('severity', '')}): {p.get('message', '')}\n"
            content += "\n"

        if include_analysis and session.recommendations_generated:
            content += "## Recommendations\n\n"
            for r in session.recommendations_generated:
                content += f"- **{r.get('title', '')}** [{r.get('priority', '')}]: {r.get('description', '')}\n"
            content += "\n"

        if include_events and "events" in data:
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

    if output:
        output.write_text(content)
        console.print(f"[green]Exported to {output}[/green]")
    else:
        console.print(content)