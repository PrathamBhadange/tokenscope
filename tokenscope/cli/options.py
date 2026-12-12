"""Shared CLI options and callbacks."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from typing_extensions import Optional

from tokenscope.config.manager import ConfigManager
from tokenscope.config.schema import Config
from tokenscope.utils.logging import setup_logging


# Common options
ConfigPathOption = Annotated[
    Optional[Path],
    typer.Option(
        "--config",
        "-c",
        help="Path to config file",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
]

StoragePathOption = Annotated[
    Optional[Path],
    typer.Option(
        "--storage",
        "-s",
        help="Path to SQLite storage file",
        file_okay=True,
        dir_okay=False,
    ),
]

VerboseOption = Annotated[
    bool,
    typer.Option("--verbose", "-v", help="Enable verbose output"),
]

NoColorOption = Annotated[
    bool,
    typer.Option("--no-color", help="Disable colored output"),
]

JsonLogsOption = Annotated[
    bool,
    typer.Option("--json-logs", help="Output logs as JSON"),
]

AgentOption = Annotated[
    Optional[str],
    typer.Option(
        "--agent",
        "-a",
        help="Force parser: claude_code, codex, cursor, or auto",
        case_sensitive=False,
    ),
]

ModelOption = Annotated[
    Optional[str],
    typer.Option("--model", "-m", help="Override model for token estimation"),
]

SinceOption = Annotated[
    Optional[str],
    typer.Option("--since", help="Filter events after timestamp (ISO format)"),
]

UntilOption = Annotated[
    Optional[str],
    typer.Option("--until", help="Filter events before timestamp (ISO format)"),
]

IncludeOption = Annotated[
    Optional[list[str]],
    typer.Option("--include", help="Include file glob patterns"),
]

ExcludeOption = Annotated[
    Optional[list[str]],
    typer.Option("--exclude", help="Exclude file glob patterns"),
]


def configure_from_cli(
    config_path: ConfigPathOption = None,
    storage_path: StoragePathOption = None,
    verbose: VerboseOption = False,
    no_color: NoColorOption = False,
    json_logs: JsonLogsOption = False,
    agent: AgentOption = None,
    model: ModelOption = None,
) -> ConfigManager:
    """Create ConfigManager from CLI options."""
    # Setup logging
    log_level = "DEBUG" if verbose else "INFO"
    setup_logging(level=log_level, json_format=json_logs)

    # Build CLI overrides
    overrides = {}
    if storage_path:
        overrides["storage.enabled"] = True
        overrides["storage.path"] = str(storage_path)
    if no_color:
        overrides["report.color"] = False
    if agent:
        overrides["cli.agent"] = agent
    if model:
        overrides["cli.model"] = model

    return ConfigManager.load(config_path, overrides if overrides else None)