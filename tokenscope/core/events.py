"""Normalized event schema - single source of truth for all analyzers."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class EventType(str, Enum):
    """Normalized event types across all agents."""

    USER_MESSAGE = "user_message"
    ASSISTANT_MESSAGE = "assistant_message"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    SYSTEM = "system"
    UNKNOWN = "unknown"


class TokenSource(str, Enum):
    """Source of token counts - never mix these."""

    ACTUAL = "actual"           # Reported by agent
    ESTIMATED = "estimated"     # tiktoken estimate
    ATTRIBUTED = "attributed"   # Proportional split across files


class TokenBreakdown(BaseModel):
    """Token counts with source tracking."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0      # Cached input (discounted pricing)
    cache_write_tokens: int = 0     # Written to cache
    source: TokenSource = TokenSource.ESTIMATED
    model: Optional[str] = None     # Model used for estimation
    details: dict[str, Any] = Field(default_factory=dict)  # Per-file attribution etc.

    @property
    def total_tokens(self) -> int:
        """Total tokens (input + output, excluding cache which overlaps)."""
        return self.input_tokens + self.output_tokens

    @property
    def billable_tokens(self) -> int:
        """Tokens that incur cost (input - cache_read + output)."""
        return max(0, self.input_tokens - self.cache_read_tokens) + self.output_tokens

    def merge(self, other: TokenBreakdown) -> TokenBreakdown:
        """Merge two breakdowns (only valid for same source)."""
        if self.source != other.source:
            raise ValueError("Cannot merge token breakdowns from different sources")
        return TokenBreakdown(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens + other.cache_write_tokens,
            source=self.source,
            model=self.model or other.model,
            details={**self.details, **other.details},
        )


class ToolCall(BaseModel):
    """Normalized tool call with file tracking."""

    name: str
    input: dict[str, Any]
    output: Optional[dict[str, Any]] = None
    duration_ms: Optional[int] = None
    error: Optional[str] = None
    files_read: list[Path] = Field(default_factory=list)
    files_written: list[Path] = Field(default_factory=list)

    @field_validator("files_read", "files_written", mode="before")
    @classmethod
    def _coerce_paths(cls, v: Any) -> list[Path]:
        if isinstance(v, list):
            return [Path(p) if isinstance(p, str) else p for p in v]
        return []


class NormalizedEvent(BaseModel):
    """Single normalized event from any agent."""

    # Identity
    event_id: str
    session_id: str
    agent: Literal["claude_code", "codex", "cursor", "unknown"]
    event_type: EventType
    timestamp: datetime

    # Content
    message: Optional[str] = None           # For user/assistant messages
    tool_call: Optional[ToolCall] = None    # For tool_call/tool_result

    # Token accounting (mutually exclusive sources, never summed)
    tokens_actual: Optional[TokenBreakdown] = None
    tokens_estimated: Optional[TokenBreakdown] = None
    tokens_attributed: Optional[TokenBreakdown] = None

    # Context
    model: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)  # Agent-specific extras

    # Computed (populated by analyzers)
    token_delta: Optional[int] = None       # Net token change this event
    cumulative_tokens: Optional[int] = None # Running total (input+output)

    def get_best_tokens(self) -> TokenBreakdown:
        """Return highest-fidelity available token breakdown."""
        return (
            self.tokens_actual
            or self.tokens_estimated
            or self.tokens_attributed
            or TokenBreakdown()
        )

    def get_token_delta(self) -> int:
        """Get token delta for timeline analysis."""
        if self.token_delta is not None:
            return self.token_delta
        tokens = self.get_best_tokens()
        return tokens.input_tokens + tokens.output_tokens

    def is_user_message(self) -> bool:
        return self.event_type == EventType.USER_MESSAGE

    def is_assistant_message(self) -> bool:
        return self.event_type == EventType.ASSISTANT_MESSAGE

    def is_tool_call(self) -> bool:
        return self.event_type == EventType.TOOL_CALL

    def is_tool_result(self) -> bool:
        return self.event_type == EventType.TOOL_RESULT