"""Configuration manager - load, merge, validate, and access config."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tokenscope.config.defaults import get_default_config
from tokenscope.config.schema import Config
from tokenscope.core.exceptions import ConfigError


class ConfigManager:
    """Manages configuration with precedence: defaults < file < env < CLI overrides."""

    def __init__(self, config: Config | None = None):
        self._config = config or get_default_config()

    @classmethod
    def load(
        cls,
        config_path: Path | None = None,
        cli_overrides: dict[str, Any] | None = None,
    ) -> ConfigManager:
        """Load config with optional file path and CLI overrides."""
        # Base config from defaults + env + config file (handled by pydantic-settings)
        from tokenscope.config.defaults import get_default_config
        config = get_default_config()

        # Apply CLI overrides if provided
        if cli_overrides:
            config = cls._apply_overrides(config, cli_overrides)

        return cls(config)

    @staticmethod
    def _apply_overrides(config: Config, overrides: dict[str, Any]) -> Config:
        """Apply nested overrides using dot notation."""
        import copy

        config_dict = config.model_dump()
        for key, value in overrides.items():
            ConfigManager._set_nested(config_dict, key, value)
        return Config.model_validate(config_dict)

    @staticmethod
    def _set_nested(d: dict, key: str, value: Any) -> None:
        """Set nested dict value using dot notation (e.g., 'pricing.gpt-4o.input_per_1k')."""
        parts = key.split(".")
        current = d
        for part in parts[:-1]:
            if part not in current:
                current[part] = {}
            current = current[part]
        current[parts[-1]] = value

    @property
    def config(self) -> Config:
        return self._config

    def get(self, key: str, default: Any = None) -> Any:
        """Get config value by dot-notation key."""
        parts = key.split(".")
        current: Any = self._config
        for part in parts:
            if hasattr(current, part):
                current = getattr(current, part)
            elif isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return default
        return current

    def set(self, key: str, value: Any) -> None:
        """Set config value by dot-notation key (runtime only). Creates nested dicts as needed."""
        parts = key.split(".")
        current: Any = self._config
        for part in parts[:-1]:
            if hasattr(current, part):
                current = getattr(current, part)
            elif isinstance(current, dict):
                if part not in current:
                    current[part] = {}
                current = current[part]
            else:
                raise ConfigError(f"Config path not found: {key}", config_key=key)
        last = parts[-1]
        if hasattr(current, last):
            setattr(current, last, value)
        elif isinstance(current, dict):
            current[last] = value
        else:
            raise ConfigError(f"Cannot set value on: {key}", config_key=key)

    def to_dict(self) -> dict[str, Any]:
        """Export config as dictionary."""
        return self._config.model_dump()

    def validate(self) -> list[str]:
        """Validate config and return list of warnings."""
        warnings = []
        if not self._config.pricing:
            warnings.append("No model pricing configured - cost estimates will be unavailable")
        if self._config.default_model not in self._config.pricing:
            warnings.append(
                f"Default model '{self._config.default_model}' not in pricing - "
                "using generic fallback"
            )
        return warnings