"""Cost calculation with pricing registry and cache discounts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from tokenscope.config.manager import ConfigManager
from tokenscope.core.events import NormalizedEvent, TokenBreakdown


@dataclass
class CostBreakdown:
    """Cost breakdown for a set of tokens."""

    input_cost: float = 0.0
    output_cost: float = 0.0
    cache_read_cost: float = 0.0
    cache_write_cost: float = 0.0
    total_cost: float = 0.0
    currency: str = "USD"

    @property
    def billable_cost(self) -> float:
        """Total cost excluding cache writes (which are often free)."""
        return self.input_cost + self.output_cost + self.cache_read_cost

    def __add__(self, other: CostBreakdown) -> CostBreakdown:
        return CostBreakdown(
            input_cost=self.input_cost + other.input_cost,
            output_cost=self.output_cost + other.output_cost,
            cache_read_cost=self.cache_read_cost + other.cache_read_cost,
            cache_write_cost=self.cache_write_cost + other.cache_write_cost,
            total_cost=self.total_cost + other.total_cost,
            currency=self.currency,
        )

    def to_dict(self) -> dict[str, float]:
        return {
            "input_cost": round(self.input_cost, 6),
            "output_cost": round(self.output_cost, 6),
            "cache_read_cost": round(self.cache_read_cost, 6),
            "cache_write_cost": round(self.cache_write_cost, 6),
            "total_cost": round(self.total_cost, 6),
            "billable_cost": round(self.billable_cost, 6),
        }


class CostCalculator:
    """Calculates costs from token breakdowns using pricing config."""

    def __init__(self, config: ConfigManager):
        self.config = config

    def calculate(self, tokens: TokenBreakdown) -> CostBreakdown:
        """Calculate cost for a token breakdown."""
        pricing = self.config.config.get_pricing(tokens.model or self.config.get("default_model", "gpt-4o"))
        if not pricing:
            # Fallback to default pricing
            from tokenscope.config.defaults import DEFAULT_PRICING
            pricing = DEFAULT_PRICING.get("default")
            if not pricing:
                return CostBreakdown()

        input_tokens = max(0, tokens.input_tokens - tokens.cache_read_tokens)
        cache_read_tokens = tokens.cache_read_tokens

        input_cost = (input_tokens / 1000) * pricing.input_per_1k
        output_cost = (tokens.output_tokens / 1000) * pricing.output_per_1k
        cache_read_cost = (cache_read_tokens / 1000) * (pricing.cache_read_per_1k or pricing.input_per_1k)
        cache_write_cost = (tokens.cache_write_tokens / 1000) * (pricing.cache_write_per_1k or 0)

        return CostBreakdown(
            input_cost=input_cost,
            output_cost=output_cost,
            cache_read_cost=cache_read_cost,
            cache_write_cost=cache_write_cost,
            total_cost=input_cost + output_cost + cache_read_cost + cache_write_cost,
        )

    def calculate_session(self, events: list[NormalizedEvent]) -> CostBreakdown:
        """Calculate total cost for a session."""
        total = CostBreakdown()
        for event in events:
            tokens = event.get_best_tokens()
            if tokens.total_tokens > 0:
                total += self.calculate(tokens)
        return total

    def calculate_by_model(self, events: list[NormalizedEvent]) -> dict[str, CostBreakdown]:
        """Calculate costs grouped by model."""
        by_model: dict[str, CostBreakdown] = {}
        for event in events:
            tokens = event.get_best_tokens()
            if tokens.total_tokens == 0:
                continue
            model = tokens.model or "unknown"
            if model not in by_model:
                by_model[model] = CostBreakdown()
            by_model[model] += self.calculate(tokens)
        return by_model

    def calculate_by_event_type(self, events: list[NormalizedEvent]) -> dict[str, CostBreakdown]:
        """Calculate costs grouped by event type."""
        from tokenscope.core.events import EventType
        by_type: dict[str, CostBreakdown] = {}
        for event in events:
            tokens = event.get_best_tokens()
            if tokens.total_tokens == 0:
                continue
            etype = event.event_type.value
            if etype not in by_type:
                by_type[etype] = CostBreakdown()
            by_type[etype] += self.calculate(tokens)
        return by_type

    def calculate_by_agent(self, events: list[NormalizedEvent]) -> dict[str, CostBreakdown]:
        """Calculate costs grouped by agent."""
        by_agent: dict[str, CostBreakdown] = {}
        for event in events:
            tokens = event.get_best_tokens()
            if tokens.total_tokens == 0:
                continue
            agent = event.agent
            if agent not in by_agent:
                by_agent[agent] = CostBreakdown()
            by_agent[agent] += self.calculate(tokens)
        return by_agent


def calculate_session_costs(
    events: list[NormalizedEvent],
    config: ConfigManager,
) -> CostBreakdown:
    """Convenience function to calculate costs for a session."""
    calculator = CostCalculator(config)
    return calculator.calculate_session(events)