"""Tests for token estimation utilities."""

from __future__ import annotations

from tokenscope.utils.tokenizers import (
    estimate_tokens,
    estimate_tokens_char,
    estimate_message_tokens,
    count_tool_call_tokens,
    get_encoding,
)


def test_estimate_tokens_basic():
    """Test basic token estimation."""
    text = "Hello, world!"
    count = estimate_tokens(text, "gpt-4o")
    assert count > 0
    assert isinstance(count, int)


def test_estimate_tokens_empty():
    """Test empty string returns 0."""
    assert estimate_tokens("", "gpt-4o") == 0
    assert estimate_tokens(None, "gpt-4o") == 0  # type: ignore


def test_estimate_tokens_char_fallback():
    """Test character-based fallback."""
    text = "a" * 100
    count = estimate_tokens_char(text)
    assert count == 25  # 100/4


def test_estimate_message_tokens():
    """Test message token estimation."""
    messages = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi there!"},
    ]
    count = estimate_message_tokens(messages, "gpt-4o")
    assert count > 0


def test_count_tool_call_tokens():
    """Test tool call token counting."""
    tool_call = {
        "name": "read_file",
        "input": {"path": "/test.py"},
    }
    count = count_tool_call_tokens(tool_call, "gpt-4o")
    assert count > 0


def test_get_encoding_caching():
    """Test encoding is cached."""
    enc1 = get_encoding("gpt-4o")
    enc2 = get_encoding("gpt-4o")
    assert enc1 is enc2


def test_unknown_model_fallback():
    """Test unknown model falls back to default."""
    # Should not raise
    count = estimate_tokens("test", "unknown-model-xyz")
    assert count > 0