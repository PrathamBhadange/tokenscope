"""Main CLI entry point."""

from __future__ import annotations

import typer
from typing import Annotated, Optional
from pathlib import Path

from tokenscope.cli.commands.analyze import analyze_command
from tokenscope.cli.commands import compare, report, config, history, export, monitor, web
from tokenscope.cli.options import (
    configure_from_cli,
    AgentOption,
    ModelOption,
    SinceOption,
    UntilOption,
    IncludeOption,
    ExcludeOption,
)
from tokenscope.cli.state import get_config, set_config
from tokenscope.storage.database import init_database
from tokenscope.utils.logging import get_logger
from tokenscope import __version__

logger = get_logger(__name__)

app = typer.Typer(
    name="tokenscope",
    help="Analyze coding-agent session logs for token consumption and cost optimization",
    add_completion=True,
    no_args_is_help=True,
    rich_markup_mode="rich",
)


def version_callback(value: bool) -> None:
    """Print version and exit."""
    if value:
        typer.echo(f"tokenscope {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    config: Annotated[str | None, typer.Option("--config", "-c", help="Config file path")] = None,
    storage: Annotated[str | None, typer.Option("--storage", "-s", help="SQLite storage path")] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Verbose output")] = False,
    no_color: Annotated[bool, typer.Option("--no-color", help="Disable colors")] = False,
    json_logs: Annotated[bool, typer.Option("--json-logs", help="JSON log format")] = False,
    agent: Annotated[str | None, typer.Option("--agent", "-a", help="Force parser")] = None,
    model: Annotated[str | None, typer.Option("--model", "-m", help="Override model")] = None,
    version: Annotated[
        bool,
        typer.Option("--version", "-V", callback=version_callback, is_eager=True, help="Show version and exit"),
    ] = False,
):
    """TokenScope - Analyze coding-agent session logs."""
    config_path = Path(config) if config else None
    storage_path = Path(storage) if storage else None

    cfg = configure_from_cli(
        config_path=config_path,
        storage_path=storage_path,
        verbose=verbose,
        no_color=no_color,
        json_logs=json_logs,
        agent=agent,
        model=model,
    )
    set_config(cfg)

    # Initialize database if storage enabled
    if cfg.config.storage.enabled:
        db_path = storage_path or Path(cfg.config.storage.path)
        init_database(db_path)

    # Validate and warn
    warnings = cfg.validate()
    for w in warnings:
        logger.warning(w)


@app.command()
def analyze(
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


# Register subcommands
app.add_typer(compare.app, name="compare")
app.add_typer(report.app, name="report")
app.add_typer(config.app, name="config")
app.add_typer(history.app, name="history")
app.add_typer(export.app, name="export")
app.add_typer(monitor.app, name="monitor")
app.add_typer(web.app, name="web")


if __name__ == "__main__":
    app()