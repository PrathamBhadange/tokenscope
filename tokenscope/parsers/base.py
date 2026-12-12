"""Parser base classes and protocol."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Protocol

from tokenscope.core.events import NormalizedEvent
from tokenscope.core.exceptions import ParseError


class RawEvent(dict):
    """Raw event from agent log - just a typed dict for clarity."""
    pass


class Parser(Protocol):
    """Protocol for agent log parsers."""

    @property
    def agent_name(self) -> str:
        """Agent identifier (e.g., 'claude_code')."""
        ...

    def can_parse(self, path: Path) -> bool:
        """Check if this parser can handle the given file."""
        ...

    def parse(self, path: Path) -> Iterator[RawEvent]:
        """Parse raw events from session log file."""
        ...

    def normalize(self, raw: RawEvent) -> NormalizedEvent:
        """Convert raw agent event to normalized schema."""
        ...


class BaseParser(ABC):
    """Abstract base parser with common functionality."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}

    @property
    @abstractmethod
    def agent_name(self) -> str:
        pass

    @abstractmethod
    def can_parse(self, path: Path) -> bool:
        pass

    @abstractmethod
    def parse(self, path: Path) -> Iterator[RawEvent]:
        pass

    @abstractmethod
    def normalize(self, raw: RawEvent) -> NormalizedEvent:
        pass

    def _read_jsonl(self, path: Path) -> Iterator[dict[str, Any]]:
        """Stream JSONL file line by line."""
        import json

        try:
            with path.open("r", encoding="utf-8") as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError as e:
                        raise ParseError(
                            f"Invalid JSON on line {line_num}: {e}",
                            path=path,
                            line=line_num,
                            cause=e,
                        )
        except OSError as e:
            raise ParseError(f"Cannot read file: {e}", path=path, cause=e)

    def _read_json(self, path: Path) -> dict[str, Any]:
        """Read entire JSON file."""
        import json

        try:
            with path.open("r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            raise ParseError(f"Invalid JSON: {e}", path=path, cause=e)
        except OSError as e:
            raise ParseError(f"Cannot read file: {e}", path=path, cause=e)