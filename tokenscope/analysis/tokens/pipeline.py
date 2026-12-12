"""Token counting pipeline - enriches events with token breakdowns."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tokenscope.config.manager import ConfigManager
from tokenscope.core.events import (
    EventType,
    NormalizedEvent,
    TokenBreakdown,
    TokenSource,
    ToolCall,
)
from tokenscope.utils.tokenizers import (
    count_tool_call_tokens,
    count_tool_result_tokens,
    estimate_message_tokens,
    estimate_tokens,
)


@dataclass
class AttributionResult:
    """Result of token attribution to files."""
    file_tokens: dict[str, TokenBreakdown]
    unmatched_tokens: TokenBreakdown


class TokenPipeline:
    """Enriches events with token breakdowns from multiple sources."""

    def __init__(self, config: ConfigManager):
        self.config = config
        self.default_model = config.get("default_model", "gpt-4o")
        self.fallback = config.get("tokenizer_fallback", "cl100k_base")

    def process(self, events: list[NormalizedEvent]) -> list[NormalizedEvent]:
        """Process events through token pipeline: actual -> estimated -> attributed."""
        # Step 1: Ensure actual tokens are preserved (already in events from parsers)
        events = self._preserve_actual_tokens(events)

        # Step 2: Estimate tokens for events without actual tokens
        events = self._estimate_missing_tokens(events)

        # Step 3: Attribute tokens to files based on tool calls
        events = self._attribute_tokens_to_files(events)

        # Step 4: Compute running totals and deltas
        events = self._compute_running_totals(events)

        return events

    def _preserve_actual_tokens(self, events: list[NormalizedEvent]) -> list[NormalizedEvent]:
        """Actual tokens from parsers are already in events.tokens_actual. Nothing to do."""
        return events

    def _estimate_missing_tokens(self, events: list[NormalizedEvent]) -> list[NormalizedEvent]:
        """Estimate tokens for events lacking actual token data."""
        for event in events:
            if event.tokens_actual is not None:
                continue  # Already have actual tokens

            model = event.model or self.default_model

            if event.event_type == EventType.USER_MESSAGE and event.message:
                tokens = estimate_tokens(event.message, model)
                event.tokens_estimated = TokenBreakdown(
                    input_tokens=tokens,
                    output_tokens=0,
                    source=TokenSource.ESTIMATED,
                    model=model,
                )

            elif event.event_type == EventType.ASSISTANT_MESSAGE and event.message:
                # Assistant message: estimate output tokens
                tokens = estimate_tokens(event.message, model)
                event.tokens_estimated = TokenBreakdown(
                    input_tokens=0,
                    output_tokens=tokens,
                    source=TokenSource.ESTIMATED,
                    model=model,
                )

            elif event.event_type == EventType.TOOL_CALL and event.tool_call:
                tokens = count_tool_call_tokens(event.tool_call.input, model)
                event.tokens_estimated = TokenBreakdown(
                    input_tokens=tokens,
                    output_tokens=0,
                    source=TokenSource.ESTIMATED,
                    model=model,
                )

            elif event.event_type == EventType.TOOL_RESULT and event.tool_call:
                tokens = count_tool_result_tokens(event.tool_call.output or {}, model)
                event.tokens_estimated = TokenBreakdown(
                    input_tokens=0,
                    output_tokens=tokens,
                    source=TokenSource.ESTIMATED,
                    model=model,
                )

        return events

    def _attribute_tokens_to_files(self, events: list[NormalizedEvent]) -> list[NormalizedEvent]:
        """Attribute tokens to files read/written via tool calls."""
        # Build file -> token mapping from tool calls
        file_token_map: dict[str, TokenBreakdown] = defaultdict(
            lambda: TokenBreakdown(source=TokenSource.ATTRIBUTED)
        )

        for event in events:
            if not event.is_tool_call() or not event.tool_call:
                continue

            tokens = event.get_best_tokens()
            if tokens.total_tokens == 0:
                continue

            # Distribute tokens across files read/written
            all_files = event.tool_call.files_read + event.tool_call.files_written
            if not all_files:
                continue

            tokens_per_file = tokens.total_tokens // len(all_files)
            remainder = tokens.total_tokens % len(all_files)

            for i, file_path in enumerate(all_files):
                file_key = str(file_path)
                extra = 1 if i < remainder else 0
                file_tokens = TokenBreakdown(
                    input_tokens=tokens.input_tokens // len(all_files) + (extra if i < remainder else 0),
                    output_tokens=tokens.output_tokens // len(all_files),
                    cache_read_tokens=tokens.cache_read_tokens // len(all_files),
                    cache_write_tokens=tokens.cache_write_tokens // len(all_files),
                    source=TokenSource.ATTRIBUTED,
                    model=tokens.model,
                    details={"attributed_from_event": event.event_id},
                )
                file_token_map[file_key] = file_token_map[file_key].merge(file_tokens)

        # Attach attribution to events (only for tool calls that touched files)
        for event in events:
            if not event.is_tool_call() or not event.tool_call:
                continue

            all_files = event.tool_call.files_read + event.tool_call.files_written
            if not all_files:
                continue

            details = {}
            for file_path in all_files:
                file_key = str(file_path)
                if file_key in file_token_map:
                    details[file_key] = file_token_map[file_key].model_dump()

            if details:
                event.tokens_attributed = TokenBreakdown(
                    input_tokens=0,
                    output_tokens=0,
                    source=TokenSource.ATTRIBUTED,
                    model=event.get_best_tokens().model,
                    details=details,
                )

        return events

    def _compute_running_totals(self, events: list[NormalizedEvent]) -> list[NormalizedEvent]:
        """Compute token deltas and cumulative totals."""
        cumulative = 0
        for event in events:
            delta = event.get_token_delta()
            event.token_delta = delta
            cumulative += delta
            event.cumulative_tokens = cumulative
        return events


def enrich_session_tokens(
    events: list[NormalizedEvent],
    config: ConfigManager,
) -> list[NormalizedEvent]:
    """Convenience function to run token pipeline on a session."""
    pipeline = TokenPipeline(config)
    return pipeline.process(events)