"""Pytest configuration and fixtures."""

from __future__ import annotations

import pytest
from pathlib import Path


@pytest.fixture
def sample_claude_session(tmp_path: Path) -> Path:
    """Create a sample Claude Code session file."""
    session_file = tmp_path / "session.jsonl"
    content = """{"type":"user","message":{"role":"user","content":"Hello"},"session_id":"test-1","timestamp":"2024-01-01T10:00:00Z"}
{"type":"assistant","message":{"role":"assistant","content":[{"type":"text","text":"Hi there!"}]},"session_id":"test-1","timestamp":"2024-01-01T10:00:01Z","usage":{"input_tokens":10,"output_tokens":5}}
{"type":"tool_use","tool_use":{"name":"Read","input":{"file_path":"/test.py"},"id":"tool-1"},"session_id":"test-1","timestamp":"2024-01-01T10:00:02Z"}
{"type":"tool_result","tool_result":{"tool_use_id":"tool-1","content":[{"type":"text","text":"print('hello')"}]},"session_id":"test-1","timestamp":"2024-01-01T10:00:03Z"}"""
    session_file.write_text(content)
    return session_file


@pytest.fixture
def config_manager():
    """Create a test config manager."""
    from tokenscope.config.manager import ConfigManager
    from tokenscope.config.defaults import get_default_config
    return ConfigManager(get_default_config())