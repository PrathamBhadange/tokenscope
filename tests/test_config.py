"""Tests for configuration system."""

from __future__ import annotations

from tokenscope.config.defaults import get_default_config, DEFAULT_PRICING
from tokenscope.config.manager import ConfigManager
from tokenscope.config.schema import Config, PricingConfig


def test_default_config():
    """Test default configuration loads correctly."""
    config = get_default_config()
    assert isinstance(config, Config)
    assert config.default_model == "gpt-4o"
    assert "gpt-4o" in config.pricing
    assert config.pricing["gpt-4o"].input_per_1k == 0.005


def test_pricing_config():
    """Test pricing configuration."""
    pricing = PricingConfig(input_per_1k=0.01, output_per_1k=0.03)
    assert pricing.input_per_1k == 0.01
    assert pricing.output_per_1k == 0.03


def test_config_manager_load():
    """Test ConfigManager loads with defaults."""
    manager = ConfigManager.load()
    assert manager.config.default_model == "gpt-4o"


def test_config_manager_overrides():
    """Test CLI overrides work."""
    manager = ConfigManager.load(cli_overrides={"default_model": "gpt-4"})
    assert manager.config.default_model == "gpt-4"


def test_config_get_set():
    """Test config get/set by dot notation."""
    manager = ConfigManager.load()
    assert manager.get("default_model") == "gpt-4o"

    manager.set("default_model", "test-model")
    assert manager.get("default_model") == "test-model"

    manager.set("pricing.custom.input_per_1k", 0.001)
    assert manager.get("pricing.custom.input_per_1k") == 0.001


def test_pricing_lookup():
    """Test pricing model lookup with aliases."""
    manager = ConfigManager.load()
    pricing = manager.config.get_pricing("gpt-4o")
    assert pricing is not None
    assert pricing.input_per_1k == 0.005

    # Test alias matching
    pricing = manager.config.get_pricing("gpt-4o-2024-08-06")
    assert pricing is not None  # Should match gpt-4o prefix


def test_default_pricing_values():
    """Test built-in default pricing has expected models."""
    assert "gpt-4o" in DEFAULT_PRICING
    assert "claude-3-5-sonnet" in DEFAULT_PRICING
    assert "default" in DEFAULT_PRICING