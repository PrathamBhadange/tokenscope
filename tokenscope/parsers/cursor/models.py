"""Cursor raw event models."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel


class CursorEvent(BaseModel):
    """Raw Cursor workspace event."""

    type: str
    timestamp: str | None = None
    session_id: str | None = None
    # Event data varies widely
    data: dict[str, Any] = {}
    metadata: dict[str, Any] = {}