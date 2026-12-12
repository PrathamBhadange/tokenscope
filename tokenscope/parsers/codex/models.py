"""Codex CLI raw event models."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel


class CodexEvent(BaseModel):
    """Raw Codex CLI event."""

    type: str
    timestamp: str | None = None
    session_id: str | None = None
    # Event-specific fields
    message: dict[str, Any] | None = None
    tool_call: dict[str, Any] | None = None
    tool_result: dict[str, Any] | None = None
    usage: dict[str, Any] | None = None
    metadata: dict[str, Any] = {}