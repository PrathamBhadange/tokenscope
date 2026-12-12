"""Cursor session log parser."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from tokenscope.parsers.base import BaseParser, RawEvent
from tokenscope.core.events import (
    EventType,
    NormalizedEvent,
    TokenBreakdown,
    TokenSource,
    ToolCall,
)
from tokenscope.parsers.cursor.models import CursorEvent


class CursorParser(BaseParser):
    """Parser for Cursor workspace logs."""

    @property
    def agent_name(self) -> str:
        return "cursor"

    def can_parse(self, path: Path) -> bool:
        """Check if file is a Cursor log."""
        if path.suffix not in (".json", ".log", ".jsonl"):
            return False
        try:
            with path.open("r", encoding="utf-8") as f:
                first_line = f.readline().strip()
                if not first_line:
                    return False
                import json
                data = json.loads(first_line)
                # Cursor logs often have 'type' and 'data' fields
                return "type" in data and "data" in data
        except Exception:
            return False

    def parse(self, path: Path) -> RawEvent:
        """Parse raw events from Cursor log."""
        if path.suffix == ".json":
            data = self._read_json(path)
            if isinstance(data, list):
                for item in data:
                    yield item
            else:
                yield data
        else:
            for raw in self._read_jsonl(path):
                yield raw

    def normalize(self, raw: RawEvent) -> NormalizedEvent:
        """Convert raw Cursor event to normalized schema."""
        event = CursorEvent.model_validate(raw)

        event_id = str(uuid4())
        session_id = event.session_id or "unknown"
        timestamp = self._parse_timestamp(event.timestamp)

        event_type, message, tool_call = self._classify_event(event)
        tokens_actual = self._extract_tokens(event.data) if event.data else None
        model = event.metadata.get("model") if event.metadata else None

        return NormalizedEvent(
            event_id=event_id,
            session_id=session_id,
            agent="cursor",
            event_type=event_type,
            timestamp=timestamp,
            message=message,
            tool_call=tool_call,
            tokens_actual=tokens_actual,
            model=model,
            metadata={"raw_type": event.type, **event.metadata},
        )

    def _classify_event(self, event: CursorEvent) -> tuple[EventType, str | None, ToolCall | None]:
        """Classify Cursor event based on type field."""
        event_type = event.type.lower()

        if event_type in ("user", "user_message", "prompt"):
            return self._parse_user_message(event)
        elif event_type in ("assistant", "assistant_message", "completion"):
            return self._parse_assistant_message(event)
        elif event_type in ("tool_call", "function_call", "tool_use"):
            return self._parse_tool_call(event)
        elif event_type in ("tool_result", "function_result", "tool_result"):
            return self._parse_tool_result(event)
        else:
            return EventType.UNKNOWN, None, None

    def _parse_user_message(self, event: CursorEvent) -> tuple[EventType, str | None, ToolCall | None]:
        data = event.data
        content = data.get("content") or data.get("text") or data.get("prompt")
        return EventType.USER_MESSAGE, str(content) if content else None, None

    def _parse_assistant_message(self, event: CursorEvent) -> tuple[EventType, str | None, ToolCall | None]:
        data = event.data
        content = data.get("content") or data.get("text") or data.get("response")
        return EventType.ASSISTANT_MESSAGE, str(content) if content else None, None

    def _parse_tool_call(self, event: CursorEvent) -> tuple[EventType, str | None, ToolCall | None]:
        data = event.data
        name = data.get("name") or data.get("function") or data.get("tool")
        input_data = data.get("arguments") or data.get("input") or data.get("params") or {}
        files_read, files_written = self._extract_files(name, input_data)

        return (
            EventType.TOOL_CALL,
            None,
            ToolCall(
                name=str(name) if name else "",
                input=input_data,
                files_read=files_read,
                files_written=files_written,
            ),
        )

    def _parse_tool_result(self, event: CursorEvent) -> tuple[EventType, str | None, ToolCall | None]:
        data = event.data
        return (
            EventType.TOOL_RESULT,
            None,
            ToolCall(
                name=data.get("name", ""),
                input={},
                output=data.get("result") or data.get("output"),
                error=data.get("error"),
            ),
        )

    def _extract_files(
        self, tool_name: str | None, tool_input: dict[str, Any]
    ) -> tuple[list[Path], list[Path]]:
        from pathlib import Path

        files_read: list[Path] = []
        files_written: list[Path] = []

        if not tool_name:
            return files_read, files_written

        # Common Cursor tool patterns
        name = tool_name.lower()

        if "read" in name or "view" in name or "glob" in name or "search" in name:
            for key in ("path", "file_path", "paths", "file_paths"):
                if key in tool_input:
                    val = tool_input[key]
                    if isinstance(val, list):
                        files_read.extend(Path(v) for v in val)
                    else:
                        files_read.append(Path(val))

        if "write" in name or "edit" in name or "create" in name:
            for key in ("path", "file_path", "paths", "file_paths"):
                if key in tool_input:
                    val = tool_input[key]
                    if isinstance(val, list):
                        files_written.extend(Path(v) for v in val)
                    else:
                        files_written.append(Path(val))

        return files_read, files_written

    def _extract_tokens(self, data: dict[str, Any]) -> TokenBreakdown | None:
        """Extract tokens from Cursor event data if available."""
        # Cursor may not expose token counts
        if "usage" in data:
            usage = data["usage"]
            return TokenBreakdown(
                input_tokens=usage.get("input_tokens", 0),
                output_tokens=usage.get("output_tokens", 0),
                cache_read_tokens=usage.get("cached_tokens", 0),
                source=TokenSource.ACTUAL,
            )
        return None

    def _parse_timestamp(self, ts: str | None) -> Any:
        from datetime import datetime
        if not ts:
            return datetime.now()
        try:
            return datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except Exception:
            return datetime.now()