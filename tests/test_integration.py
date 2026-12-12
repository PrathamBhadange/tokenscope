"""Integration tests for CLI with real session data."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from tokenscope.cli.main import app

TEST_SESSION_FILE = Path("test_session.jsonl")
DEMO_SESSION_ID = "demo-session"


@pytest.fixture(autouse=True)
def setup_demo_session(integration_runner):
    """Create demo session in shared DB before each integration test."""
    result = integration_runner.invoke(app, ["analyze", str(TEST_SESSION_FILE), "--storage", "--no-report"])
    assert result.exit_code == 0
    yield
    # No cleanup needed - DB is recreated per session


def test_analyze_real_session_file():
    """Test analyze with the real test session file (no storage)."""
    runner = CliRunner()
    result = runner.invoke(app, ["analyze", str(TEST_SESSION_FILE), "--no-report"])
    assert result.exit_code == 0
    assert "Found 1 session(s) to analyze" in result.output
    assert "Parsing test_session.jsonl" in result.output
    assert "Total events: 4" in result.output
    assert "Running token enrichment" in result.output
    assert "Calculating costs" in result.output
    assert "Detecting patterns" in result.output
    assert "Generating recommendations" in result.output


def test_analyze_real_session_with_report():
    """Test analyze with report output using real session file."""
    runner = CliRunner()
    result = runner.invoke(app, ["analyze", str(TEST_SESSION_FILE)])
    assert result.exit_code == 0
    assert "Total events: 4" in result.output
    assert "Session Summary" in result.output
    assert "Token Breakdown" in result.output


def test_analyze_with_storage_flag(integration_runner):
    """Test analyze saves to storage."""
    result = integration_runner.invoke(app, ["analyze", str(TEST_SESSION_FILE), "--storage", "--no-report"])
    assert result.exit_code == 0
    assert "Total events: 4" in result.output
    # Storage save happens silently, verify by checking history
    result = integration_runner.invoke(app, ["history", "list"])
    assert result.exit_code == 0
    assert "demo-se" in result.output


def test_report_generate_from_storage(integration_runner):
    """Test report generate from storage with demo session."""
    result = integration_runner.invoke(app, ["report", "generate", DEMO_SESSION_ID, "--from-storage"])
    assert result.exit_code == 0
    assert "Session: demo-session" in result.output
    assert "Agent: claude_code" in result.output
    assert "Model: gpt-4o" in result.output
    assert "Tokens: 394" in result.output
    assert "Cost: $0.0134" in result.output


def test_report_generate_from_storage_json(integration_runner):
    """Test report generate from storage with JSON export."""
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        tmp_path = f.name
    try:
        result = integration_runner.invoke(app, [
            "report", "generate", DEMO_SESSION_ID,
            "--from-storage", "--format", "json", "--output", tmp_path
        ])
        assert result.exit_code == 0
        assert "Exported to" in result.output

        # Verify JSON content
        import json
        with open(tmp_path) as f:
            data = json.load(f)
        assert data["session"]["id"] == DEMO_SESSION_ID
        assert data["session"]["total_tokens"] == 394
        assert data["session"]["total_cost"] == 0.01341
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def test_report_generate_from_storage_csv(integration_runner):
    """Test report generate from storage with CSV export."""
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
        tmp_path = f.name
    try:
        result = integration_runner.invoke(app, [
            "report", "generate", DEMO_SESSION_ID,
            "--from-storage", "--format", "csv", "--output", tmp_path
        ])
        assert result.exit_code == 0
        assert "Exported to" in result.output

        # Verify CSV content
        with open(tmp_path) as f:
            content = f.read()
        assert "user_message" in content
        assert "394" in content
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def test_report_sections_filter(integration_runner):
    """Test report with specific sections only."""
    result = integration_runner.invoke(app, [
        "report", "generate", DEMO_SESSION_ID,
        "--from-storage", "--section", "summary", "--section", "costs"
    ])
    assert result.exit_code == 0
    assert "Session: demo-session" in result.output
    assert "Cost Breakdown" in result.output


def test_history_list_shows_demo_session(integration_runner):
    """Test history list shows the demo session."""
    result = integration_runner.invoke(app, ["history", "list"])
    assert result.exit_code == 0
    assert "Session History" in result.output
    # Table truncates ID to "demo-se..."
    assert "demo-se" in result.output


def test_history_show_demo_session(integration_runner):
    """Test history show with demo session."""
    result = integration_runner.invoke(app, ["history", "show", DEMO_SESSION_ID])
    assert result.exit_code == 0
    assert "Session: demo-session" in result.output
    assert "Events: 4" in result.output


def test_history_show_with_events(integration_runner):
    """Test history show with events flag."""
    result = integration_runner.invoke(app, ["history", "show", DEMO_SESSION_ID, "--events"])
    assert result.exit_code == 0
    assert "Event Types" in result.output


def test_history_stats(integration_runner):
    """Test history stats command."""
    result = integration_runner.invoke(app, ["history", "stats"])
    assert result.exit_code == 0
    assert "History Statistics" in result.output
    assert "Total Sessions" in result.output
    assert "Total Tokens" in result.output
    assert "Total Cost" in result.output


def test_history_export_json(integration_runner):
    """Test history export to JSON."""
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        tmp_path = f.name
    try:
        result = integration_runner.invoke(app, [
            "history", "export", DEMO_SESSION_ID,
            "--format", "json", "--output", tmp_path
        ])
        assert result.exit_code == 0
        assert "Exported to" in result.output

        import json
        with open(tmp_path) as f:
            data = json.load(f)
        assert data["session"]["id"] == DEMO_SESSION_ID
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def test_compare_sessions_from_storage(integration_runner):
    """Test compare two sessions from storage."""
    result = integration_runner.invoke(app, [
        "compare", "compare", DEMO_SESSION_ID, DEMO_SESSION_ID, "--storage"
    ])
    assert result.exit_code == 0
    assert "Session Comparison" in result.output
    assert "Total Tokens" in result.output
    assert "394" in result.output
    assert "+0.0%" in result.output


def test_compare_trends_from_storage(integration_runner):
    """Test compare trends from storage."""
    result = integration_runner.invoke(app, ["compare", "trends", "--storage"])
    assert result.exit_code == 0
    assert "Historical Trends" in result.output
    assert "394" in result.output
    assert "claude_code" in result.output


def test_export_from_storage(integration_runner):
    """Test export command from storage."""
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        tmp_path = f.name
    try:
        result = integration_runner.invoke(app, [
            "export", "export", DEMO_SESSION_ID,
            "--storage", "--format", "json", "--output", tmp_path
        ])
        assert result.exit_code == 0
        assert "Exported to" in result.output

        import json
        with open(tmp_path) as f:
            data = json.load(f)
        assert data["session"]["id"] == DEMO_SESSION_ID
        assert data["session"]["total_tokens"] == 394
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def test_config_workflow(integration_runner):
    """Test full config get/set/reset workflow."""
    # Get default
    result = integration_runner.invoke(app, ["config", "get", "default_model"])
    assert result.exit_code == 0
    assert "gpt-4o" in result.output

    # Set new value
    result = integration_runner.invoke(app, ["config", "set", "default_model", "gpt-4"])
    assert result.exit_code == 0

    # Verify
    result = integration_runner.invoke(app, ["config", "get", "default_model"])
    assert result.exit_code == 0
    assert "gpt-4" in result.output

    # Reset
    result = integration_runner.invoke(app, ["config", "reset"])
    assert result.exit_code == 0

    # Verify reset
    result = integration_runner.invoke(app, ["config", "get", "default_model"])
    assert result.exit_code == 0
    assert "gpt-4o" in result.output


def test_monitor_tail_real_file():
    """Test monitor tail with real session file."""
    runner = CliRunner()
    result = runner.invoke(app, [
        "monitor", "tail", str(TEST_SESSION_FILE),
        "--lines", "2", "--no-follow"
    ])
    assert result.exit_code == 0
    assert "Tailing test_session.jsonl" in result.output
    assert '"type":"user"' in result.output
    assert '"type":"assistant"' in result.output


def test_web_build_help():
    """Test web build command help."""
    runner = CliRunner()
    result = runner.invoke(app, ["web", "build", "--help"])
    assert result.exit_code == 0
    assert "Build the React frontend" in result.output


def test_web_dev_help():
    """Test web dev command help."""
    runner = CliRunner()
    result = runner.invoke(app, ["web", "dev", "--help"])
    assert result.exit_code == 0
    assert "development" in result.output.lower()


def test_web_install_help():
    """Test web install command help."""
    runner = CliRunner()
    result = runner.invoke(app, ["web", "install", "--help"])
    assert result.exit_code == 0
    assert "install" in result.output.lower()