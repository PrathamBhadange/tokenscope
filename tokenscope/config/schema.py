"""Configuration schema with validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class PricingConfig(BaseModel):
    """Model pricing configuration."""

    input_per_1k: float = Field(gt=0, description="Input token cost per 1K tokens")
    output_per_1k: float = Field(gt=0, description="Output token cost per 1K tokens")
    cache_read_per_1k: float | None = Field(
        default=None, ge=0, description="Cached input cost per 1K (optional discount)"
    )
    cache_write_per_1k: float | None = Field(
        default=None, ge=0, description="Cache write cost per 1K (optional)"
    )


class AnalysisThresholds(BaseModel):
    """Detection thresholds for pattern analysis."""

    spike_std_dev: float = Field(
        default=2.0, gt=0, description="Token spike detection (std deviations)"
    )
    spike_min_tokens: int = Field(
        default=1000, ge=0, description="Minimum absolute tokens for spike"
    )
    repeated_read_count: int = Field(
        default=3, ge=2, description="File read count to flag as repeated"
    )
    large_output_tokens: int = Field(
        default=5000, ge=0, description="Tool output token size to flag as large"
    )
    context_growth_percent: float = Field(
        default=80.0, gt=0, le=100, description="Context window % to trigger compaction warning"
    )
    context_velocity_tokens_per_min: int = Field(
        default=10000, ge=0, description="Token velocity for compaction recommendation"
    )


class ParserConfig(BaseModel):
    """Parser-specific configuration."""

    claude_code: dict[str, Any] = Field(default_factory=dict)
    codex: dict[str, Any] = Field(default_factory=dict)
    cursor: dict[str, Any] = Field(default_factory=dict)


class ReportConfig(BaseModel):
    """Report output configuration."""

    format: Literal["table", "json", "markdown", "csv"] = "table"
    sections: list[str] = Field(
        default_factory=lambda: ["summary", "tokens", "costs", "patterns", "recommendations"]
    )
    show_charts: bool = True
    max_file_paths: int = Field(default=20, ge=0, description="Max file paths in attribution table")
    color: bool = True


class StorageConfig(BaseModel):
    """Optional SQLite storage configuration."""

    enabled: bool = False
    path: Path = Field(default=Path.home() / ".local" / "share" / "tokenscope" / "db.sqlite")
    max_sessions: int = Field(default=1000, ge=0, description="Max sessions to retain")


class Config(BaseSettings):
    """Main configuration with precedence: defaults < file < env < CLI."""

    model_config = SettingsConfigDict(
        env_prefix="TOKENSCOPE_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    # Model pricing (key = model name/alias)
    pricing: dict[str, PricingConfig] = Field(default_factory=dict)

    # Analysis thresholds
    thresholds: AnalysisThresholds = Field(default_factory=AnalysisThresholds)

    # Parser config
    parsers: ParserConfig = Field(default_factory=ParserConfig)

    # Report config
    report: ReportConfig = Field(default_factory=ReportConfig)

    # Storage config
    storage: StorageConfig = Field(default_factory=StorageConfig)

    # Default model for estimation when not in logs
    default_model: str = "gpt-4o"

    # Tokenizer fallback
    tokenizer_fallback: Literal["cl100k_base", "char_estimate"] = "cl100k_base"

    @field_validator("pricing", mode="before")
    @classmethod
    def _normalize_pricing_keys(cls, v: Any) -> dict[str, PricingConfig]:
        if isinstance(v, dict):
            return {k.lower(): PricingConfig.model_validate(val) for k, val in v.items()}
        return {}

    def get_pricing(self, model: str) -> PricingConfig | None:
        """Get pricing for model with alias resolution."""
        model_lower = model.lower()
        # Direct match
        if model_lower in self.pricing:
            return self.pricing[model_lower]
        # Alias matching (e.g., "gpt-4o-2024-08-06" -> "gpt-4o")
        for key, pricing in self.pricing.items():
            if model_lower.startswith(key):
                return pricing
        return None