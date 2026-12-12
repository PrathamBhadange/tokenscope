"""Pytest configuration and fixtures."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tokenscope.cli.main import app

TEST_SESSION_FILE = Path("test_session.jsonl")
DEMO_SESSION_ID = "demo-session"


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


@pytest.fixture(scope="session")
def integration_db():
    """Create a shared temp database for integration tests."""
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as f:
        db_path = f.name
    # Set env var globally for this process
    os.environ["TOKENSCOPE_STORAGE__PATH"] = db_path
    yield db_path
    # Cleanup
    try:
        os.unlink(db_path)
    except OSError:
        pass
    os.environ.pop("TOKENSCOPE_STORAGE__PATH", None)


@pytest.fixture
def integration_runner(integration_db):
    """CliRunner with shared integration database (env set globally)."""
    return CliRunner()


@pytest.fixture
def demo_session(integration_runner):
    """Create demo session in shared DB for tests that need it."""
    result = integration_runner.invoke(app, ["analyze", str(TEST_SESSION_FILE), "--storage", "--no-report"])
    assert result.exit_code == 0
    yield