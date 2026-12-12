"""Claude Code raw event models."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel


class ClaudeMessage(BaseModel):
    role: str
    content: list[dict[str, Any]] | str


class ClaudeUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0


class ClaudeToolUse(BaseModel):
    name: str
    input: dict[str, Any]
    id: str


class ClaudeToolResult(BaseModel):
    tool_use_id: str
    content: list[dict[str, Any]] | str
    is_error: bool = False


class ClaudeEvent(BaseModel):
    """Raw Claude Code session event."""

    type: str  # "user", "assistant", "tool_use", "tool_result", "system"
    message: ClaudeMessage | None = None
    tool_use: ClaudeToolUse | None = None
    tool_result: ClaudeToolResult | None = None
    usage: ClaudeUsage | None = None
    timestamp: str | None = None
    session_id: str | None = None
    parent_tool_use_id: str | None = None
    # Additional fields that may appear
    uuid: str | None = None
    version: str | None = None