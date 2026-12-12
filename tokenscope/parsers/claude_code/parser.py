"""Claude Code session log parser."""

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
from tokenscope.parsers.claude_code.models import (
    ClaudeEvent,
    ClaudeToolResult,
    ClaudeToolUse,
    ClaudeUsage,
)


class ClaudeCodeParser(BaseParser):
    """Parser for Claude Code JSONL session logs."""

    @property
    def agent_name(self) -> str:
        return "claude_code"

    def can_parse(self, path: Path) -> bool:
        """Check if file is a Claude Code session log."""
        if path.suffix not in (".jsonl", ".log"):
            return False
        try:
            # Peek at first line
            with path.open("r", encoding="utf-8") as f:
                first_line = f.readline().strip()
                if not first_line:
                    return False
                import json
                data = json.loads(first_line)
                return "session_id" in data or "type" in data
        except Exception:
            return False

    def parse(self, path: Path) -> RawEvent:
        """Parse raw events from Claude Code JSONL."""
        for raw in self._read_jsonl(path):
            yield raw

    def normalize(self, raw: RawEvent) -> NormalizedEvent:
        """Convert raw Claude event to normalized schema."""
        event = ClaudeEvent.model_validate(raw)

        # Generate event ID
        event_id = event.uuid or str(uuid4())
        session_id = event.session_id or "unknown"
        timestamp = self._parse_timestamp(event.timestamp)

        # Determine event type and extract content
        event_type, message, tool_call = self._classify_event(event)

        # Extract token usage
        tokens_actual = self._extract_tokens(event.usage) if event.usage else None

        # Extract model from metadata
        model = self._extract_model(event)

        return NormalizedEvent(
            event_id=event_id,
            session_id=session_id,
            agent="claude_code",
            event_type=event_type,
            timestamp=timestamp,
            message=message,
            tool_call=tool_call,
            tokens_actual=tokens_actual,
            model=model,
            metadata={"raw_type": event.type},
        )

    def _classify_event(self, event: ClaudeEvent) -> tuple[EventType, str | None, ToolCall | None]:
        """Classify event and extract content."""
        if event.type == "user":
            return self._parse_user_message(event)
        elif event.type == "assistant":
            return self._parse_assistant_message(event)
        elif event.type == "tool_use":
            return self._parse_tool_use(event)
        elif event.type == "tool_result":
            return self._parse_tool_result(event)
        elif event.type == "system":
            return EventType.SYSTEM, None, None
        else:
            return EventType.UNKNOWN, None, None

    def _parse_user_message(self, event: ClaudeEvent) -> tuple[EventType, str | None, ToolCall | None]:
        content = ""
        if isinstance(event.message.content, str):
            content = event.message.content
        elif isinstance(event.message.content, list):
            for block in event.message.content:
                if block.get("type") == "text":
                    content += block.get("text", "")
        return EventType.USER_MESSAGE, content, None

    def _parse_assistant_message(self, event: ClaudeEvent) -> tuple[EventType, str | None, ToolCall | None]:
        content = ""
        if isinstance(event.message.content, str):
            content = event.message.content
        elif isinstance(event.message.content, list):
            for block in event.message.content:
                if block.get("type") == "text":
                    content += block.get("text", "")
        return EventType.ASSISTANT_MESSAGE, content, None

    def _parse_tool_use(self, event: ClaudeEvent) -> tuple[EventType, str | None, ToolCall | None]:
        if not event.tool_use:
            return EventType.UNKNOWN, None, None

        tool = event.tool_use
        files_read, files_written = self._extract_files_from_tool(tool.name, tool.input)

        return (
            EventType.TOOL_CALL,
            None,
            ToolCall(
                name=tool.name,
                input=tool.input,
                files_read=files_read,
                files_written=files_written,
            ),
        )

    def _parse_tool_result(self, event: ClaudeEvent) -> tuple[EventType, str | None, ToolCall | None]:
        if not event.tool_result:
            return EventType.UNKNOWN, None, None

        result = event.tool_result
        output = result.content
        if isinstance(output, list):
            output = {"content": output}

        return (
            EventType.TOOL_RESULT,
            None,
            ToolCall(
                name="",  # Name not in result, would need correlation
                input={},
                output=output,
                error=str(result.content) if result.is_error else None,
            ),
        )

    def _extract_files_from_tool(
        self, tool_name: str, tool_input: dict[str, Any]
    ) -> tuple[list[Path], list[Path]]:
        """Extract file paths from tool input based on tool type."""
        from pathlib import Path

        files_read: list[Path] = []
        files_written: list[Path] = []

        # Common file tools
        if tool_name in ("Read", "Edit", "MultiEdit", "Glob", "Grep", "LS"):
            if "file_path" in tool_input:
                files_read.append(Path(tool_input["file_path"]))
            if "path" in tool_input:
                files_read.append(Path(tool_input["path"]))
            if "pattern" in tool_input and tool_name == "Glob":
                # Glob pattern - can't resolve without workspace
                pass

        if tool_name in ("Write", "Edit", "MultiEdit"):
            if "file_path" in tool_input:
                files_written.append(Path(tool_input["file_path"]))
            if "path" in tool_input:
                files_written.append(Path(tool_input["path"]))

        # Bash tool - try to extract file paths from command
        if tool_name == "Bash":
            cmd = tool_input.get("command", "")
            # Simple heuristic: look for file paths in command
            import re
            for match in re.finditer(r'[\w\./~-]+\.\w+', cmd):
                files_read.append(Path(match.group()))

        return files_read, files_written

    def _extract_tokens(self, usage: ClaudeUsage) -> TokenBreakdown:
        """Extract token breakdown from Claude usage."""
        return TokenBreakdown(
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_write_tokens=usage.cache_creation_input_tokens,
            cache_read_tokens=usage.cache_read_input_tokens,
            source=TokenSource.ACTUAL,
            model=None,  # Model not in usage, extracted separately
        )

    def _extract_model(self, event: ClaudeEvent) -> str | None:
        """Extract model from event metadata."""
        # Model info may be in system messages or metadata
        return None

    def _parse_timestamp(self, ts: str | None) -> Any:
        """Parse ISO timestamp string."""
        from datetime import datetime, timezone
        if not ts:
            return datetime.now(timezone.utc)
        try:
            # Handle Z suffix and ensure proper format
            ts = ts.replace("Z", "+00:00")
            return datetime.fromisoformat(ts)
        except Exception:
            # Try parsing with dateutil if available
            try:
                from dateutil import parser as dateutil_parser
                return dateutil_parser.isoparse(ts)
            except Exception:
                return datetime.now(timezone.utc)