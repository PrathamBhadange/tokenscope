"""Parser registry and auto-detection."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tokenscope.parsers.base import BaseParser, Parser, RawEvent
from tokenscope.core.events import NormalizedEvent
from tokenscope.core.exceptions import ParseError


class ParserRegistry:
    """Registry of available parsers with auto-detection."""

    def __init__(self):
        self._parsers: list[Parser] = []
        self._parser_map: dict[str, Parser] = {}

    def register(self, parser: Parser) -> None:
        """Register a parser."""
        self._parsers.append(parser)
        self._parser_map[parser.agent_name] = parser

    def get_parser(self, agent_name: str) -> Parser | None:
        """Get parser by agent name."""
        return self._parser_map.get(agent_name)

    def detect_parser(self, path: Path) -> Parser:
        """Auto-detect parser for a session file."""
        for parser in self._parsers:
            if parser.can_parse(path):
                return parser
        raise ParseError(
            f"Could not detect parser for {path}. "
            "Specify --agent explicitly or check file format."
        )

    def parse_session(
        self,
        path: Path,
        agent: str | None = None,
        config: dict[str, Any] | None = None,
    ) -> Iterator[NormalizedEvent]:
        """Parse a session file with optional agent override."""
        parser = self.get_parser(agent) if agent else self.detect_parser(path)

        # Apply config if parser supports it
        if hasattr(parser, "config") and config:
            parser.config.update(config.get(parser.agent_name, {}))

        for raw_event in parser.parse(path):
            try:
                yield parser.normalize(raw_event)
            except Exception as e:
                raise ParseError(
                    f"Failed to normalize event: {e}",
                    path=path,
                    cause=e,
                )

    def list_agents(self) -> list[str]:
        """List registered agent names."""
        return list(self._parser_map.keys())


# Global registry instance
_registry: ParserRegistry | None = None


def get_registry() -> ParserRegistry:
    """Get or create global parser registry."""
    global _registry
    if _registry is None:
        _registry = ParserRegistry()
        _register_builtin_parsers(_registry)
    return _registry


def _register_builtin_parsers(registry: ParserRegistry) -> None:
    """Register built-in parsers (lazy imports to avoid circular deps)."""
    # Import here to avoid circular imports
    from tokenscope.parsers.claude_code.parser import ClaudeCodeParser
    from tokenscope.parsers.codex.parser import CodexParser
    from tokenscope.parsers.cursor.parser import CursorParser

    registry.register(ClaudeCodeParser())
    registry.register(CodexParser())
    registry.register(CursorParser())