"""Codex CLI session log parser."""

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
from tokenscope.parsers.codex.models import CodexEvent


class CodexParser(BaseParser):
    """Parser for Codex CLI JSONL session logs."""

    @property
    def agent_name(self) -> str:
        return "codex"

    def can_parse(self, path: Path) -> bool:
        """Check if file is a Codex CLI session log."""
        if path.suffix not in (".jsonl", ".json", ".log"):
            return False
        try:
            with path.open("r", encoding="utf-8") as f:
                first_line = f.readline().strip()
                if not first_line:
                    return False
                import json
                data = json.loads(first_line)
                # Codex events have 'type' field and often 'session_id'
                return "type" in data
        except Exception:
            return False

    def parse(self, path: Path) -> RawEvent:
        """Parse raw events from Codex JSONL."""
        if path.suffix == ".json":
            # Single JSON array or object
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
        """Convert raw Codex event to normalized schema."""
        event = CodexEvent.model_validate(raw)

        event_id = str(uuid4())
        session_id = event.session_id or "unknown"
        timestamp = self._parse_timestamp(event.timestamp)

        event_type, message, tool_call = self._classify_event(event)
        tokens_actual = self._extract_tokens(event.usage) if event.usage else None
        model = event.metadata.get("model") if event.metadata else None

        return NormalizedEvent(
            event_id=event_id,
            session_id=session_id,
            agent="codex",
            event_type=event_type,
            timestamp=timestamp,
            message=message,
            tool_call=tool_call,
            tokens_actual=tokens_actual,
            model=model,
            metadata={"raw_type": event.type, **event.metadata},
        )

    def _classify_event(self, event: CodexEvent) -> tuple[EventType, str | None, ToolCall | None]:
        """Classify Codex event."""
        if event.type == "user_message":
            return self._parse_user_message(event)
        elif event.type == "assistant_message":
            return self._parse_assistant_message(event)
        elif event.type == "tool_call":
            return self._parse_tool_call(event)
        elif event.type == "tool_result":
            return self._parse_tool_result(event)
        else:
            return EventType.UNKNOWN, None, None

    def _parse_user_message(self, event: CodexEvent) -> tuple[EventType, str | None, ToolCall | None]:
        if event.message and "content" in event.message:
            return EventType.USER_MESSAGE, str(event.message["content"]), None
        return EventType.USER_MESSAGE, None, None

    def _parse_assistant_message(self, event: CodexEvent) -> tuple[EventType, str | None, ToolCall | None]:
        if event.message and "content" in event.message:
            return EventType.ASSISTANT_MESSAGE, str(event.message["content"]), None
        return EventType.ASSISTANT_MESSAGE, None, None

    def _parse_tool_call(self, event: CodexEvent) -> tuple[EventType, str | None, ToolCall | None]:
        if not event.tool_call:
            return EventType.UNKNOWN, None, None

        name = event.tool_call.get("name", "")
        input_data = event.tool_call.get("input", {})
        files_read, files_written = self._extract_files(name, input_data)

        return (
            EventType.TOOL_CALL,
            None,
            ToolCall(
                name=name,
                input=input_data,
                files_read=files_read,
                files_written=files_written,
            ),
        )

    def _parse_tool_result(self, event: CodexEvent) -> tuple[EventType, str | None, ToolCall | None]:
        if not event.tool_result:
            return EventType.UNKNOWN, None, None

        return (
            EventType.TOOL_RESULT,
            None,
            ToolCall(
                name=event.tool_result.get("name", ""),
                input={},
                output=event.tool_result.get("output"),
                error=event.tool_result.get("error"),
            ),
        )

    def _extract_files(
        self, tool_name: str, tool_input: dict[str, Any]
    ) -> tuple[list[Path], list[Path]]:
        from pathlib import Path

        files_read: list[Path] = []
        files_written: list[Path] = []

        # Codex tool patterns
        if tool_name in ("read_file", "glob", "grep", "list_dir"):
            if "path" in tool_input:
                files_read.append(Path(tool_input["path"]))
            if "pattern" in tool_input:
                # Pattern - can't resolve
                pass

        if tool_name in ("write_file", "edit_file"):
            if "path" in tool_input:
                files_written.append(Path(tool_input["path"]))

        return files_read, files_written

    def _extract_tokens(self, usage: dict[str, Any]) -> TokenBreakdown:
        return TokenBreakdown(
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            cache_read_tokens=usage.get("cached_tokens", 0),
            source=TokenSource.ACTUAL,
        )

    def _parse_timestamp(self, ts: str | None) -> Any:
        from datetime import datetime
        if not ts:
            return datetime.now()
        try:
            return datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except Exception:
            return datetime.now()