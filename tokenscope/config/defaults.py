"""Default configuration values."""

from __future__ import annotations

from tokenscope.config.schema import Config, PricingConfig


DEFAULT_PRICING: dict[str, PricingConfig] = {
    # OpenAI
    "gpt-4o": PricingConfig(input_per_1k=0.005, output_per_1k=0.015, cache_read_per_1k=0.0025),
    "gpt-4o-mini": PricingConfig(input_per_1k=0.00015, output_per_1k=0.0006, cache_read_per_1k=0.000075),
    "gpt-4-turbo": PricingConfig(input_per_1k=0.01, output_per_1k=0.03, cache_read_per_1k=0.005),
    "gpt-4": PricingConfig(input_per_1k=0.03, output_per_1k=0.06),
    "gpt-3.5-turbo": PricingConfig(input_per_1k=0.0005, output_per_1k=0.0015),
    # Anthropic
    "claude-3-5-sonnet": PricingConfig(input_per_1k=0.003, output_per_1k=0.015, cache_read_per_1k=0.0003),
    "claude-3-5-haiku": PricingConfig(input_per_1k=0.0008, output_per_1k=0.004, cache_read_per_1k=0.00008),
    "claude-3-opus": PricingConfig(input_per_1k=0.015, output_per_1k=0.075, cache_read_per_1k=0.0015),
    "claude-3-sonnet": PricingConfig(input_per_1k=0.003, output_per_1k=0.015, cache_read_per_1k=0.0003),
    "claude-3-haiku": PricingConfig(input_per_1k=0.00025, output_per_1k=0.00125, cache_read_per_1k=0.000025),
    # Generic fallbacks
    "default": PricingConfig(input_per_1k=0.005, output_per_1k=0.015, cache_read_per_1k=0.0025),
}


def get_default_config() -> Config:
    """Get configuration with all defaults populated."""
    return Config(pricing=DEFAULT_PRICING)