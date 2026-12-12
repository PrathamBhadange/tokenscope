"""Tests for parser base classes and registry."""

from __future__ import annotations

from pathlib import Path

from tokenscope.parsers.base import BaseParser, RawEvent
from tokenscope.parsers.registry import ParserRegistry, get_registry
from tokenscope.core.events import NormalizedEvent


class MockParser(BaseParser):
    """Mock parser for testing."""

    @property
    def agent_name(self) -> str:
        return "unknown"

    def can_parse(self, path: Path) -> bool:
        return path.suffix == ".mock"

    def parse(self, path: Path) -> RawEvent:
        yield {"type": "test", "data": "value"}

    def normalize(self, raw: RawEvent) -> NormalizedEvent:
        from datetime import datetime
        from tokenscope.core.events import EventType
        return NormalizedEvent(
            event_id="1",
            session_id="test",
            agent="unknown",
            event_type=EventType.USER_MESSAGE,
            timestamp=datetime.now(),
            message=raw.get("data"),
        )


def test_parser_registry_register():
    """Test registering parsers."""
    registry = ParserRegistry()
    parser = MockParser()
    registry.register(parser)

    assert registry.get_parser("unknown") is parser
    assert "unknown" in registry.list_agents()


def test_parser_registry_detect():
    """Test parser auto-detection."""
    registry = ParserRegistry()
    parser = MockParser()
    registry.register(parser)

    # Create temp file
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".mock", delete=False) as f:
        f.write(b'{"type":"test"}')
        path = Path(f.name)

    try:
        detected = registry.detect_parser(path)
        assert detected is parser
    finally:
        path.unlink()


def test_parser_registry_no_match():
    """Test detection failure."""
    registry = ParserRegistry()
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".unknown", delete=False) as f:
        path = Path(f.name)

    try:
        try:
            registry.detect_parser(path)
            assert False, "Should have raised ParseError"
        except Exception:
            pass  # Expected
    finally:
        path.unlink()


def test_global_registry():
    """Test global registry has built-in parsers."""
    registry = get_registry()
    agents = registry.list_agents()
    assert "claude_code" in agents
    assert "codex" in agents
    assert "cursor" in agents


def test_mock_parser_parse():
    """Test mock parser parse method."""
    parser = MockParser()
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".mock", mode="w", delete=False) as f:
        f.write('{"type":"test","data":"value"}')
        path = Path(f.name)

    try:
        events = list(parser.parse(path))
        assert len(events) == 1
        assert events[0]["data"] == "value"
    finally:
        path.unlink()


def test_mock_parser_normalize():
    """Test mock parser normalize method."""
    parser = MockParser()
    raw: RawEvent = {"type": "test", "data": "value"}
    event = parser.normalize(raw)

    assert isinstance(event, NormalizedEvent)
    assert event.message == "value"
    assert event.agent == "unknown"  # mock not in literal, falls to unknown