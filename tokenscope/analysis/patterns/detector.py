"""Pattern detection for token usage anomalies."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any

from tokenscope.config.manager import ConfigManager
from tokenscope.core.events import NormalizedEvent, EventType


class PatternType(str, Enum):
    """Types of patterns detected."""

    TOKEN_SPIKE = "token_spike"
    REPEATED_FILE_READ = "repeated_file_read"
    LARGE_TOOL_OUTPUT = "large_tool_output"
    CONTEXT_GROWTH = "context_growth"
    HIGH_TOKEN_VELOCITY = "high_token_velocity"
    CACHE_MISS_STORM = "cache_miss_storm"
    IDLE_COST = "idle_cost"


@dataclass
class Pattern:
    """A detected pattern with metadata."""

    type: PatternType
    severity: str  # "low", "medium", "high", "critical"
    message: str
    event_ids: list[str] = field(default_factory=list)
    file_paths: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type.value,
            "severity": self.severity,
            "message": self.message,
            "event_ids": self.event_ids,
            "file_paths": self.file_paths,
            "metrics": self.metrics,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
        }


class PatternDetector:
    """Detects token usage patterns and anomalies."""

    def __init__(self, config: ConfigManager):
        self.config = config
        self.thresholds = config.config.thresholds

    def detect(self, events: list[NormalizedEvent]) -> list[Pattern]:
        """Run all pattern detectors on events."""
        patterns = []

        patterns.extend(self._detect_token_spikes(events))
        patterns.extend(self._detect_repeated_file_reads(events))
        patterns.extend(self._detect_large_tool_outputs(events))
        patterns.extend(self._detect_context_growth(events))
        patterns.extend(self._detect_high_token_velocity(events))
        patterns.extend(self._detect_cache_miss_storm(events))
        patterns.extend(self._detect_idle_cost(events))

        return patterns

    def _detect_token_spikes(self, events: list[NormalizedEvent]) -> list[Pattern]:
        """Detect events with unusually high token counts."""
        patterns = []
        token_counts = [e.get_token_delta() for e in events if e.get_token_delta() > 0]

        if len(token_counts) < 2:
            return patterns

        import statistics
        mean_tokens = statistics.mean(token_counts)
        stdev_tokens = statistics.stdev(token_counts) if len(token_counts) > 1 else 0
        threshold = mean_tokens + (self.thresholds.spike_std_dev * stdev_tokens)
        threshold = max(threshold, self.thresholds.spike_min_tokens)

        for event in events:
            delta = event.get_token_delta()
            if delta >= threshold:
                severity = "high" if delta > threshold * 2 else "medium"
                patterns.append(Pattern(
                    type=PatternType.TOKEN_SPIKE,
                    severity=severity,
                    message=f"Token spike: {delta} tokens (threshold: {threshold:.0f})",
                    event_ids=[event.event_id],
                    metrics={
                        "tokens": delta,
                        "threshold": threshold,
                        "mean": mean_tokens,
                        "stdev": stdev_tokens,
                    },
                    timestamp=event.timestamp,
                ))

        return patterns

    def _detect_repeated_file_reads(self, events: list[NormalizedEvent]) -> list[Pattern]:
        """Detect files read multiple times."""
        patterns = []
        file_read_counts: dict[str, list[str]] = defaultdict(list)

        for event in events:
            if not event.is_tool_call() or not event.tool_call:
                continue
            for file_path in event.tool_call.files_read:
                file_read_counts[str(file_path)].append(event.event_id)

        for file_path, event_ids in file_read_counts.items():
            if len(event_ids) >= self.thresholds.repeated_read_count:
                severity = "high" if len(event_ids) > self.thresholds.repeated_read_count * 2 else "medium"
                patterns.append(Pattern(
                    type=PatternType.REPEATED_FILE_READ,
                    severity=severity,
                    message=f"File read {len(event_ids)} times: {file_path}",
                    event_ids=event_ids,
                    file_paths=[file_path],
                    metrics={"read_count": len(event_ids)},
                ))

        return patterns

    def _detect_large_tool_outputs(self, events: list[NormalizedEvent]) -> list[Pattern]:
        """Detect tool calls with large outputs."""
        patterns = []

        for event in events:
            if not event.is_tool_result() or not event.tool_call or not event.tool_call.output:
                continue

            tokens = event.get_best_tokens()
            if tokens.output_tokens >= self.thresholds.large_output_tokens:
                severity = "high" if tokens.output_tokens > self.thresholds.large_output_tokens * 3 else "medium"
                tool_name = event.tool_call.name if event.tool_call else "unknown"
                patterns.append(Pattern(
                    type=PatternType.LARGE_TOOL_OUTPUT,
                    severity=severity,
                    message=f"Large tool output: {tool_name} returned {tokens.output_tokens} tokens",
                    event_ids=[event.event_id],
                    metrics={
                        "tool": tool_name,
                        "output_tokens": tokens.output_tokens,
                        "threshold": self.thresholds.large_output_tokens,
                    },
                    timestamp=event.timestamp,
                ))

        return patterns

    def _detect_context_growth(self, events: list[NormalizedEvent]) -> list[Pattern]:
        """Detect rapid context window growth."""
        patterns = []

        # Group by session (assuming single session for now)
        cumulative = 0
        for event in events:
            delta = event.get_token_delta()
            if delta > 0:
                cumulative += delta

            # Check if cumulative exceeds threshold percentage of typical context window
            # Typical context windows: 128k for GPT-4o, 200k for Claude
            # We'll use a heuristic: warn at 80% of 128k = ~102k tokens
            context_window = 128000  # Default assumption
            threshold = int(context_window * (self.thresholds.context_growth_percent / 100))

            if cumulative >= threshold:
                patterns.append(Pattern(
                    type=PatternType.CONTEXT_GROWTH,
                    severity="high" if cumulative > threshold * 1.5 else "medium",
                    message=f"Context at {cumulative} tokens ({cumulative/context_window*100:.0f}% of {context_window})",
                    event_ids=[event.event_id],
                    metrics={
                        "cumulative_tokens": cumulative,
                        "context_window": context_window,
                        "percent_used": cumulative / context_window * 100,
                        "threshold_percent": self.thresholds.context_growth_percent,
                    },
                    timestamp=event.timestamp,
                ))
                break  # Only report once per session

        return patterns

    def _detect_high_token_velocity(self, events: list[NormalizedEvent]) -> list[Pattern]:
        """Detect high token consumption rate (tokens per minute)."""
        patterns = []
        if len(events) < 2:
            return patterns

        # Calculate tokens per minute over sliding windows
        from datetime import timezone
        t0 = events[0].timestamp
        t1 = events[-1].timestamp
        # Ensure both are offset-aware or both offset-naive
        if t0.tzinfo != t1.tzinfo:
            if t0.tzinfo is None:
                t0 = t0.replace(tzinfo=timezone.utc)
            if t1.tzinfo is None:
                t1 = t1.replace(tzinfo=timezone.utc)
        time_span = (t1 - t0).total_seconds() / 60
        if time_span <= 0:
            return patterns

        total_tokens = sum(e.get_token_delta() for e in events)
        velocity = total_tokens / time_span

        if velocity >= self.thresholds.context_velocity_tokens_per_min:
            severity = "high" if velocity > self.thresholds.context_velocity_tokens_per_min * 2 else "medium"
            patterns.append(Pattern(
                type=PatternType.HIGH_TOKEN_VELOCITY,
                severity=severity,
                message=f"High token velocity: {velocity:.0f} tokens/min",
                event_ids=[e.event_id for e in events],
                metrics={
                    "velocity_tokens_per_min": velocity,
                    "threshold": self.thresholds.context_velocity_tokens_per_min,
                    "total_tokens": total_tokens,
                    "duration_min": time_span,
                },
                timestamp=events[0].timestamp,
            ))

        return patterns

    def _detect_cache_miss_storm(self, events: list[NormalizedEvent]) -> list[Pattern]:
        """Detect many cache misses (high input tokens, low cache reads)."""
        patterns = []
        total_input = sum(e.get_best_tokens().input_tokens for e in events)
        total_cache_read = sum(e.get_best_tokens().cache_read_tokens for e in events)

        if total_input > 0 and total_cache_read == 0 and total_input > 10000:
            patterns.append(Pattern(
                type=PatternType.CACHE_MISS_STORM,
                severity="medium",
                message=f"No cache reads detected despite {total_input} input tokens",
                event_ids=[e.event_id for e in events if e.get_best_tokens().input_tokens > 0],
                metrics={
                    "total_input_tokens": total_input,
                    "cache_read_tokens": total_cache_read,
                    "cache_hit_rate": 0.0,
                },
                timestamp=events[0].timestamp if events else None,
            ))

        return patterns

    def _detect_idle_cost(self, events: list[NormalizedEvent]) -> list[Pattern]:
        """Detect cost from events with no token delta (idle/overhead)."""
        patterns = []
        idle_events = [e for e in events if e.get_token_delta() == 0 and e.event_type != EventType.SYSTEM]

        if len(idle_events) > 10:
            patterns.append(Pattern(
                type=PatternType.IDLE_COST,
                severity="low",
                message=f"{len(idle_events)} events with zero token delta (possible overhead)",
                event_ids=[e.event_id for e in idle_events[:10]],
                metrics={"idle_event_count": len(idle_events)},
                timestamp=idle_events[0].timestamp if idle_events else None,
            ))

        return patterns


def detect_patterns(
    events: list[NormalizedEvent],
    config: ConfigManager,
) -> list[Pattern]:
    """Convenience function to detect patterns in a session."""
    detector = PatternDetector(config)
    return detector.detect(events)