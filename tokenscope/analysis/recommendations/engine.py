"""Recommendation engine for token optimization."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from tokenscope.analysis.patterns.detector import Pattern, PatternType
from tokenscope.core.events import NormalizedEvent, EventType


class RecommendationType(str, Enum):
    """Types of recommendations."""

    COMPACT_CONTEXT = "compact_context"
    IGNORE_FILE = "ignore_file"
    REDUCE_TOOL_OUTPUT = "reduce_tool_output"
    USE_CACHE = "use_cache"
    BATCH_OPERATIONS = "batch_operations"
    SMALLER_MODEL = "smaller_model"
    REMOVE_DUPLICATE_READS = "remove_duplicate_reads"
    TRUNCATE_HISTORY = "truncate_history"


@dataclass
class Recommendation:
    """An optimization recommendation."""

    type: RecommendationType
    priority: str  # "low", "medium", "high", "critical"
    title: str
    description: str
    estimated_savings: dict[str, Any] = field(default_factory=dict)  # tokens, cost, percent
    action_items: list[str] = field(default_factory=list)
    agent_specific: dict[str, list[str]] = field(default_factory=dict)  # agent -> ignore patterns
    related_patterns: list[PatternType] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type.value,
            "priority": self.priority,
            "title": self.title,
            "description": self.description,
            "estimated_savings": self.estimated_savings,
            "action_items": self.action_items,
            "agent_specific": self.agent_specific,
            "related_patterns": [p.value for p in self.related_patterns],
        }


class RecommendationEngine:
    """Generates optimization recommendations from patterns and events."""

    def __init__(self):
        pass

    def generate(
        self,
        events: list[NormalizedEvent],
        patterns: list[Pattern],
    ) -> list[Recommendation]:
        """Generate recommendations based on detected patterns."""
        recommendations = []

        # Map patterns to recommendations
        for pattern in patterns:
            recs = self._pattern_to_recommendations(pattern, events)
            recommendations.extend(recs)

        # Add general recommendations based on session analysis
        recommendations.extend(self._general_recommendations(events))

        # Deduplicate and sort by priority
        return self._deduplicate_and_sort(recommendations)

    def _pattern_to_recommendations(
        self,
        pattern: Pattern,
        events: list[NormalizedEvent],
    ) -> list[Recommendation]:
        """Map a pattern to specific recommendations."""
        recs = []

        if pattern.type == PatternType.CONTEXT_GROWTH:
            recs.append(Recommendation(
                type=RecommendationType.COMPACT_CONTEXT,
                priority="high",
                title="Compact context to avoid window overflow",
                description="Context is approaching the model's window limit. Consider summarizing or truncating older messages.",
                estimated_savings={"tokens_percent": 30, "cost_percent": 30},
                action_items=[
                    "Enable automatic context compaction",
                    "Summarize older conversation turns",
                    "Remove redundant file contents from context",
                ],
                agent_specific={
                    "claude_code": ["--compact", "Use /compact command"],
                    "codex": ["Use --compact flag", "Enable auto-compact in config"],
                    "cursor": ["Use 'Compress Context' command"],
                },
                related_patterns=[PatternType.CONTEXT_GROWTH, PatternType.HIGH_TOKEN_VELOCITY],
            ))

        elif pattern.type == PatternType.REPEATED_FILE_READ:
            file_path = pattern.file_paths[0] if pattern.file_paths else "unknown"
            recs.append(Recommendation(
                type=RecommendationType.IGNORE_FILE,
                priority="medium",
                title=f"Add {file_path} to ignore list",
                description=f"File read {len(pattern.event_ids)} times. Consider adding to agent's ignore patterns to prevent re-reading.",
                estimated_savings={"tokens_per_read": "variable", "reads_avoided": len(pattern.event_ids) - 1},
                action_items=[
                    f"Add {file_path} to ignore patterns",
                    "Cache file content locally if static",
                ],
                agent_specific={
                    "claude_code": [f"Add '{file_path}' to .claudeignore"],
                    "codex": [f"Add '{file_path}' to .codexignore"],
                    "cursor": [f"Add '{file_path}' to .cursorignore"],
                },
                related_patterns=[PatternType.REPEATED_FILE_READ],
            ))

        elif pattern.type == PatternType.LARGE_TOOL_OUTPUT:
            tool = pattern.metrics.get("tool", "unknown")
            recs.append(Recommendation(
                type=RecommendationType.REDUCE_TOOL_OUTPUT,
                priority="medium",
                title=f"Reduce output from {tool} tool",
                description=f"Tool returned {pattern.metrics.get('output_tokens', 0)} tokens. Consider filtering or paginating results.",
                estimated_savings={"output_tokens": pattern.metrics.get("output_tokens", 0) * 0.5},
                action_items=[
                    "Use --max-lines or --head flags",
                    "Filter output with grep/awk",
                    "Request summary instead of full output",
                ],
                agent_specific={
                    "claude_code": ["Use 'head -n 100' or 'grep' to filter"],
                    "codex": ["Use --max-output-tokens flag"],
                    "cursor": ["Use 'Limit Output' setting"],
                },
                related_patterns=[PatternType.LARGE_TOOL_OUTPUT],
            ))

        elif pattern.type == PatternType.CACHE_MISS_STORM:
            recs.append(Recommendation(
                type=RecommendationType.USE_CACHE,
                priority="high",
                title="Enable prompt caching for repeated context",
                description="No cache reads detected despite high input tokens. Enable caching for repeated system prompts or file contents.",
                estimated_savings={"input_cost_percent": 50, "cache_read_discount": "50-90%"},
                action_items=[
                    "Use cache_control in API requests",
                    "Structure prompts with static prefix",
                    "Reuse conversation IDs for related tasks",
                ],
                agent_specific={
                    "claude_code": ["Use --cache-control flag", "Reuse session for related tasks"],
                    "codex": ["Enable caching in config"],
                    "cursor": ["Reuse chat sessions"],
                },
                related_patterns=[PatternType.CACHE_MISS_STORM],
            ))

        elif pattern.type == PatternType.HIGH_TOKEN_VELOCITY:
            recs.append(Recommendation(
                type=RecommendationType.BATCH_OPERATIONS,
                priority="medium",
                title="Batch operations to reduce token velocity",
                description=f"Consuming {pattern.metrics.get('velocity_tokens_per_min', 0):.0f} tokens/min. Batch related operations.",
                estimated_savings={"velocity_reduction": "30-50%"},
                action_items=[
                    "Combine multiple file reads into one tool call",
                    "Batch related questions",
                    "Use multi-file edit tools",
                ],
                agent_specific={
                    "claude_code": ["Use MultiEdit tool", "Batch read with glob patterns"],
                    "codex": ["Use batch operations flag"],
                    "cursor": ["Use multi-file operations"],
                },
                related_patterns=[PatternType.HIGH_TOKEN_VELOCITY],
            ))

        elif pattern.type == PatternType.TOKEN_SPIKE:
            recs.append(Recommendation(
                type=RecommendationType.TRUNCATE_HISTORY,
                priority="medium",
                title="Investigate token spike cause",
                description=f"Event used {pattern.metrics.get('tokens', 0)} tokens. Check for large file inclusions or verbose outputs.",
                estimated_savings={"tokens_avoided": pattern.metrics.get("tokens", 0) * 0.5},
                action_items=[
                    "Review what triggered the spike",
                    "Truncate large inputs",
                    "Use smaller model for simple tasks",
                ],
                related_patterns=[PatternType.TOKEN_SPIKE],
            ))

        return recs

    def _general_recommendations(self, events: list[NormalizedEvent]) -> list[Recommendation]:
        """Generate general recommendations based on session analysis."""
        recs = []

        # Check model usage
        models = set(e.model for e in events if e.model)
        if "gpt-4o" in models and "gpt-4o-mini" not in models:
            total_tokens = sum(e.get_token_delta() for e in events)
            if total_tokens > 50000:
                recs.append(Recommendation(
                    type=RecommendationType.SMALLER_MODEL,
                    priority="low",
                    title="Consider gpt-4o-mini for simpler tasks",
                    description="High token usage with GPT-4o. Simpler tasks may work well with cheaper mini model.",
                    estimated_savings={"cost_percent": 80, "tokens_same": True},
                    action_items=[
                        "Use gpt-4o-mini for code reviews, simple edits",
                        "Reserve gpt-4o for complex reasoning",
                    ],
                    related_patterns=[],
                ))

        # Check for excessive tool calls
        tool_calls = [e for e in events if e.is_tool_call()]
        if len(tool_calls) > 50:
            recs.append(Recommendation(
                type=RecommendationType.BATCH_OPERATIONS,
                priority="low",
                title="High tool call count - consider batching",
                description=f"{len(tool_calls)} tool calls in session. Batching can reduce overhead.",
                estimated_savings={"tool_calls_reduced": len(tool_calls) * 0.3},
                action_items=[
                    "Combine sequential reads",
                    "Use multi-file operations",
                ],
                related_patterns=[],
            ))

        return recs

    def _deduplicate_and_sort(self, recommendations: list[Recommendation]) -> list[Recommendation]:
        """Deduplicate by type and sort by priority."""
        priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}

        # Deduplicate by type (keep highest priority)
        by_type: dict[RecommendationType, Recommendation] = {}
        for rec in recommendations:
            if rec.type not in by_type or priority_order[rec.priority] < priority_order[by_type[rec.type].priority]:
                by_type[rec.type] = rec

        # Sort by priority
        sorted_recs = sorted(by_type.values(), key=lambda r: priority_order[r.priority])
        return sorted_recs


def generate_recommendations(
    events: list[NormalizedEvent],
    patterns: list[Pattern],
) -> list[Recommendation]:
    """Convenience function to generate recommendations."""
    engine = RecommendationEngine()
    return engine.generate(events, patterns)