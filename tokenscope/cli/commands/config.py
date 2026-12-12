"""Config command - manage configuration."""

from __future__ import annotations

from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from tokenscope.cli.state import get_config
from tokenscope.config.manager import ConfigManager

app = typer.Typer(name="config", help="Manage configuration", no_args_is_help=True)
console = Console()


@app.command()
def show():
    """Show current configuration."""
    config = get_config()
    _print_config(config.config)


@app.command()
def get(key: Annotated[str, typer.Argument(help="Config key (dot notation)")]):
    """Get a config value."""
    config = get_config()
    value = config.get(key)
    if value is not None:
        console.print(value)
    else:
        console.print(f"[red]Key not found: {key}[/red]")


@app.command()
def set(
    key: Annotated[str, typer.Argument(help="Config key (dot notation)")],
    value: Annotated[str, typer.Argument(help="Value to set")],
):
    """Set a config value (runtime only)."""
    config = get_config()
    try:
        # Try to parse as JSON for complex types
        import json
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            parsed = value
        config.set(key, parsed)
        console.print(f"[green]Set {key} = {parsed}[/green]")
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")


@app.command()
def reset():
    """Reset to default configuration."""
    from tokenscope.config.defaults import get_default_config
    from tokenscope.cli.main import set_config
    set_config(ConfigManager(get_default_config()))
    console.print("[green]Configuration reset to defaults[/green]")


@app.command()
def validate():
    """Validate current configuration."""
    config = get_config()
    warnings = config.validate()
    if warnings:
        console.print("[yellow]Warnings:[/yellow]")
        for w in warnings:
            console.print(f"  • {w}")
    else:
        console.print("[green]Configuration valid[/green]")


def _print_config(config) -> None:
    """Print configuration as table."""
    table = Table(title="TokenScope Configuration")
    table.add_column("Key", style="cyan")
    table.add_column("Value", style="white")

    def add_items(prefix: str, obj: any):
        if hasattr(obj, "model_dump"):
            for k, v in obj.model_dump().items():
                add_items(f"{prefix}.{k}" if prefix else k, v)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                add_items(f"{prefix}.{k}" if prefix else k, v)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                add_items(f"{prefix}[{i}]", v)
        else:
            table.add_row(prefix, str(obj))

    add_items("", config)
    console.print(table)