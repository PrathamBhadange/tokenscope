"""Analyze command - primary analysis entry point."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console

from tokenscope.analysis.costs.calculator import calculate_session_costs
from tokenscope.analysis.patterns.detector import detect_patterns
from tokenscope.analysis.recommendations.engine import generate_recommendations
from tokenscope.analysis.tokens.pipeline import enrich_session_tokens
from tokenscope.cli.state import get_config
from tokenscope.cli.options import (
    AgentOption,
    ModelOption,
    SinceOption,
    UntilOption,
    IncludeOption,
    ExcludeOption,
)
from tokenscope.parsers.registry import get_registry
from tokenscope.reporting.generator import ReportGenerator
from tokenscope.storage.repository import SessionRepository
from tokenscope.utils.file_utils import find_session_files
from tokenscope.utils.logging import get_logger

logger = get_logger(__name__)
console = Console()


def analyze_command(
    paths: list[Path],
    all_sessions: bool,
    agent: Optional[str],
    model: Optional[str],
    since: Optional[str],
    until: Optional[str],
    include: list[str],
    exclude: list[str],
    output: Optional[Path],
    format: str,
    no_report: bool,
    storage_enabled: bool = False,
) -> None:
    """Analyze session logs for token usage, costs, and patterns."""
    config = get_config()

    # Enable storage in config if CLI flag is set
    if storage_enabled:
        config.config.storage.enabled = True

    # Determine sessions to analyze (exclude output file)
    exclude_paths = [output] if output else []
    session_paths = _resolve_sessions(paths, all_sessions, exclude_paths)
    if not session_paths:
        console.print("[red]No session files found[/red]")
        raise typer.Exit(1)

    console.print(f"[cyan]Found {len(session_paths)} session(s) to analyze[/cyan]")

    # Parse each session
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
            logger.error(f"Parse failed for {session_path}: {e}")

    if not all_events:
        console.print("[yellow]No events parsed[/yellow]")
        raise typer.Exit(0)

    console.print(f"[cyan]Total events: {len(all_events)}[/cyan]")

    # Run analysis pipeline
    console.print("[cyan]Running token enrichment...[/cyan]")
    events = enrich_session_tokens(all_events, config)

    console.print("[cyan]Calculating costs...[/cyan]")
    total_cost = calculate_session_costs(events, config)

    console.print("[cyan]Detecting patterns...[/cyan]")
    patterns = detect_patterns(events, config)

    console.print("[cyan]Generating recommendations...[/cyan]")
    recommendations = generate_recommendations(events, patterns)

    # Save to storage if enabled
    if storage_enabled:
        _save_to_storage(session_paths[0], events, patterns, recommendations, total_cost, config)

    # Generate report
    if not no_report:
        session_id = session_paths[0].stem if len(session_paths) == 1 else f"multi-session-{len(session_paths)}"
        generator = ReportGenerator(config, console)
        generator.generate(events, patterns, recommendations, session_id)

    # Export if requested
    if output:
        generator = ReportGenerator(config, console)
        if format == "json":
            generator.export_json(events, patterns, recommendations, output)
        elif format == "csv":
            generator.export_csv(events, output)
        elif format == "markdown":
            generator.export_markdown(events, patterns, recommendations, output)
        else:
            console.print(f"[red]Unknown format: {format}[/red]")
            raise typer.Exit(1)


def _save_to_storage(
    session_path: Path,
    events: list,
    patterns: list,
    recommendations: list,
    total_cost,  # CostBreakdown object
    config,
) -> None:
    """Save analysis results to SQLite storage."""
    try:
        from tokenscope.analysis.costs.calculator import CostCalculator

        storage_path = Path(config.config.storage.path) if config.config.storage.enabled else None
        repo = SessionRepository(storage_path)
        # Use session_id from events if available, otherwise file stem
        session_ids = set(e.session_id for e in events)
        session_id = session_ids.pop() if session_ids else session_path.stem

        # Determine primary agent and model
        agents = set(e.agent for e in events)
        models = set(e.model for e in events if e.model)
        primary_agent = agents.pop() if agents else "unknown"
        primary_model = models.pop() if models else config.config.default_model

        # Calculate cost breakdowns by dimension
        calculator = CostCalculator(config)
        cost_by_model = calculator.calculate_by_model(events)
        cost_by_event_type = calculator.calculate_by_event_type(events)
        cost_by_agent = calculator.calculate_by_agent(events)

        # Convert to dict format expected by repository
        cost_breakdowns = {
            "model": [
                {
                    "group_value": model,
                    **cb.to_dict(),
                    "input_tokens": sum(e.get_best_tokens().input_tokens for e in events if (e.get_best_tokens().model or "") == model),
                    "output_tokens": sum(e.get_best_tokens().output_tokens for e in events if (e.get_best_tokens().model or "") == model),
                    "event_count": sum(1 for e in events if (e.get_best_tokens().model or "") == model),
                }
                for model, cb in cost_by_model.items()
            ],
            "event_type": [
                {
                    "group_value": etype,
                    **cb.to_dict(),
                    "input_tokens": sum(e.get_best_tokens().input_tokens for e in events if e.event_type.value == etype),
                    "output_tokens": sum(e.get_best_tokens().output_tokens for e in events if e.event_type.value == etype),
                    "event_count": sum(1 for e in events if e.event_type.value == etype),
                }
                for etype, cb in cost_by_event_type.items()
            ],
            "agent": [
                {
                    "group_value": agent,
                    **cb.to_dict(),
                    "input_tokens": sum(e.get_best_tokens().input_tokens for e in events if e.agent == agent),
                    "output_tokens": sum(e.get_best_tokens().output_tokens for e in events if e.agent == agent),
                    "event_count": sum(1 for e in events if e.agent == agent),
                }
                for agent, cb in cost_by_agent.items()
            ],
        }

        repo.save_session(
            session_id=session_id,
            source_path=str(session_path),
            agent=primary_agent,
            model=primary_model,
            events=events,
            patterns=patterns,
            recommendations=recommendations,
            cost_breakdowns=cost_breakdowns,
        )
        console.print(f"[green]✓[/green] Saved to history: {session_id}")
    except Exception as e:
        logger.warning(f"Failed to save to storage: {e}")
        console.print(f"[yellow]Warning: Could not save to history: {e}[/yellow]")


def _resolve_sessions(paths: list[Path], all_sessions: bool, exclude: list[Path] | None = None) -> list[Path]:
    """Resolve session file paths."""
    exclude = exclude or []
    exclude_resolved = {p.resolve() for p in exclude}

    if all_sessions:
        # Default locations
        default_dirs = [
            Path.home() / ".claude" / "sessions",
            Path.home() / ".codex" / "sessions",
            Path.home() / ".cursor" / "sessions",
            Path.cwd(),
        ]
        files = find_session_files(default_dirs)
    elif not paths:
        # Default to current directory
        files = find_session_files([Path.cwd()])
    else:
        files = find_session_files(paths)

    # Filter out excluded files
    return [f for f in files if f.resolve() not in exclude_resolved]


# Create Typer app for backward compatibility
app = typer.Typer(
    name="analyze",
    help="Analyze coding-agent session logs",
    no_args_is_help=True,
)


@app.command()
def run(
    paths: Annotated[
        list[Path],
        typer.Argument(help="Session file(s) or directory(ies) to analyze"),
    ] = [],
    all_sessions: Annotated[
        bool,
        typer.Option("--all", help="Auto-discover all sessions in default locations"),
    ] = False,
    agent: AgentOption = None,
    model: ModelOption = None,
    since: SinceOption = None,
    until: UntilOption = None,
    include: IncludeOption = None,
    exclude: ExcludeOption = None,
    output: Annotated[
        Optional[Path],
        typer.Option("--output", "-o", help="Output file for results"),
    ] = None,
    format: Annotated[
        str,
        typer.Option("--format", "-f", help="Output format: table, json, markdown, csv"),
    ] = "table",
    no_report: Annotated[
        bool,
        typer.Option("--no-report", help="Skip report generation, just parse"),
    ] = False,
    storage: Annotated[
        bool,
        typer.Option("--storage", "-s", help="Save results to SQLite history"),
    ] = False,
):
    """Analyze session logs for token usage, costs, and patterns."""
    analyze_command(paths, all_sessions, agent, model, since, until, include, exclude, output, format, no_report, storage)