"""Tests for normalized event schema."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from tokenscope.core.events import (
    EventType,
    NormalizedEvent,
    TokenBreakdown,
    TokenSource,
    ToolCall,
)


def test_token_breakdown_properties():
    """Test TokenBreakdown computed properties."""
    tb = TokenBreakdown(
        input_tokens=100,
        output_tokens=50,
        cache_read_tokens=20,
        cache_write_tokens=10,
    )
    assert tb.total_tokens == 150
    assert tb.billable_tokens == 130  # (100-20) + 50


def test_token_breakdown_merge():
    """Test merging token breakdowns."""
    tb1 = TokenBreakdown(input_tokens=100, output_tokens=50, source=TokenSource.ACTUAL)
    tb2 = TokenBreakdown(input_tokens=50, output_tokens=25, source=TokenSource.ACTUAL)
    merged = tb1.merge(tb2)
    assert merged.input_tokens == 150
    assert merged.output_tokens == 75
    assert merged.source == TokenSource.ACTUAL


def test_token_breakdown_merge_different_sources_fails():
    """Test merging different sources raises error."""
    tb1 = TokenBreakdown(source=TokenSource.ACTUAL)
    tb2 = TokenBreakdown(source=TokenSource.ESTIMATED)
    try:
        tb1.merge(tb2)
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


def test_normalized_event_creation():
    """Test creating a normalized event."""
    event = NormalizedEvent(
        event_id="test-1",
        session_id="session-1",
        agent="claude_code",
        event_type=EventType.USER_MESSAGE,
        timestamp=datetime.now(),
        message="Hello",
    )
    assert event.event_id == "test-1"
    assert event.is_user_message()
    assert not event.is_tool_call()


def test_normalized_event_tool_call():
    """Test event with tool call."""
    tool = ToolCall(
        name="Read",
        input={"file_path": "/test.py"},
        files_read=[Path("/test.py")],
    )
    event = NormalizedEvent(
        event_id="test-2",
        session_id="session-1",
        agent="claude_code",
        event_type=EventType.TOOL_CALL,
        timestamp=datetime.now(),
        tool_call=tool,
    )
    assert event.is_tool_call()
    assert event.tool_call.name == "Read"
    assert event.tool_call.files_read == [Path("/test.py")]


def test_get_best_tokens_priority():
    """Test get_best_tokens returns highest fidelity."""
    event = NormalizedEvent(
        event_id="test-3",
        session_id="session-1",
        agent="claude_code",
        event_type=EventType.ASSISTANT_MESSAGE,
        timestamp=datetime.now(),
        tokens_actual=TokenBreakdown(input_tokens=10, source=TokenSource.ACTUAL),
        tokens_estimated=TokenBreakdown(input_tokens=20, source=TokenSource.ESTIMATED),
    )
    best = event.get_best_tokens()
    assert best.source == TokenSource.ACTUAL
    assert best.input_tokens == 10


def test_get_best_tokens_fallback():
    """Test get_best_tokens falls back to estimated."""
    event = NormalizedEvent(
        event_id="test-4",
        session_id="session-1",
        agent="claude_code",
        event_type=EventType.ASSISTANT_MESSAGE,
        timestamp=datetime.now(),
        tokens_estimated=TokenBreakdown(input_tokens=20, source=TokenSource.ESTIMATED),
    )
    best = event.get_best_tokens()
    assert best.source == TokenSource.ESTIMATED
    assert best.input_tokens == 20


def test_get_best_tokens_empty():
    """Test get_best_tokens returns empty breakdown when none available."""
    event = NormalizedEvent(
        event_id="test-5",
        session_id="session-1",
        agent="claude_code",
        event_type=EventType.USER_MESSAGE,
        timestamp=datetime.now(),
    )
    best = event.get_best_tokens()
    assert best.total_tokens == 0