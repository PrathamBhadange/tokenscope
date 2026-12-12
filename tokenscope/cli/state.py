"""CLI global state - avoids circular imports."""

from __future__ import annotations

from tokenscope.config.manager import ConfigManager


_state: dict = {}


def get_config() -> ConfigManager:
    """Get current config manager."""
    return _state.get("config", ConfigManager())


def set_config(config: ConfigManager) -> None:
    """Set current config manager."""
    _state["config"] = config