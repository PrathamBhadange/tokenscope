"""Integration tests for CLI."""

from __future__ import annotations

from pathlib import Path
import tempfile
from typer.testing import CliRunner

from tokenscope.cli.main import app


runner = CliRunner()


def test_cli_help():
    """Test CLI shows help."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "Analyze coding-agent session logs" in result.output
    assert "analyze" in result.output


def test_cli_version():
    """Test CLI shows version."""
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "tokenscope" in result.output
    assert "0.1.0" in result.output


def test_analyze_help():
    """Test analyze command help."""
    result = runner.invoke(app, ["analyze", "--help"])
    assert result.exit_code == 0
    assert "Analyze session logs for token usage" in result.output


def test_analyze_no_files():
    """Test analyze with no session files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        result = runner.invoke(app, ["analyze", tmpdir, "--no-report"])
        # Exits with 1 when no files found
        assert result.exit_code == 1
        assert "No session files found" in result.output


def test_config_help():
    """Test config command help."""
    result = runner.invoke(app, ["config", "--help"])
    assert result.exit_code == 0
    assert "Manage configuration" in result.output


def test_config_show():
    """Test config show command."""
    result = runner.invoke(app, ["config", "show"])
    assert result.exit_code == 0
    assert "TokenScope Configuration" in result.output
    assert "gpt-4o" in result.output


def test_config_get():
    """Test config get command."""
    result = runner.invoke(app, ["config", "get", "default_model"])
    assert result.exit_code == 0
    assert "gpt-4o" in result.output


def test_config_set():
    """Test config set command."""
    result = runner.invoke(app, ["config", "set", "default_model", "gpt-4"])
    assert result.exit_code == 0
    assert "Set default_model = gpt-4" in result.output

    # Verify it was set
    result = runner.invoke(app, ["config", "get", "default_model"])
    assert result.exit_code == 0
    assert "gpt-4" in result.output


def test_config_validate():
    """Test config validate command."""
    result = runner.invoke(app, ["config", "validate"])
    assert result.exit_code == 0
    # Should pass with defaults


def test_config_reset():
    """Test config reset command."""
    result = runner.invoke(app, ["config", "reset"])
    assert result.exit_code == 0
    assert "reset to defaults" in result.output.lower()


def test_history_help():
    """Test history command help."""
    result = runner.invoke(app, ["history", "--help"])
    assert result.exit_code == 0
    assert "Manage session history" in result.output


def test_history_list():
    """Test history list command."""
    result = runner.invoke(app, ["history", "list"])
    assert result.exit_code == 0
    # May have sessions from previous runs, or show "No sessions found"
    assert "Session History" in result.output or "No sessions found" in result.output


def test_history_stats():
    """Test history stats command."""
    result = runner.invoke(app, ["history", "stats"])
    assert result.exit_code == 0
    assert "History Statistics" in result.output


def test_export_help():
    """Test export command help."""
    result = runner.invoke(app, ["export", "--help"])
    assert result.exit_code == 0
    assert "Export session data" in result.output


def test_compare_help():
    """Test compare command help."""
    result = runner.invoke(app, ["compare", "--help"])
    assert result.exit_code == 0
    assert "Compare multiple sessions" in result.output


def test_compare_trends_help():
    """Test compare trends subcommand help."""
    result = runner.invoke(app, ["compare", "trends", "--help"])
    assert result.exit_code == 0
    assert "historical trends" in result.output.lower()


def test_report_help():
    """Test report command help."""
    result = runner.invoke(app, ["report", "--help"])
    assert result.exit_code == 0
    assert "Generate formatted reports" in result.output


def test_monitor_help():
    """Test monitor command help."""
    result = runner.invoke(app, ["monitor", "--help"])
    assert result.exit_code == 0
    assert "Real-time session monitoring" in result.output


def test_monitor_watch_help():
    """Test monitor watch subcommand help."""
    result = runner.invoke(app, ["monitor", "watch", "--help"])
    assert result.exit_code == 0
    assert "Watch for new/modified session files" in result.output


def test_monitor_tail_help():
    """Test monitor tail subcommand help."""
    result = runner.invoke(app, ["monitor", "tail", "--help"])
    assert result.exit_code == 0
    assert "Tail a session file" in result.output


def test_web_help():
    """Test web command help."""
    result = runner.invoke(app, ["web", "--help"])
    assert result.exit_code == 0
    assert "web dashboard" in result.output.lower()


def test_web_serve_help():
    """Test web serve subcommand help."""
    result = runner.invoke(app, ["web", "serve", "--help"])
    assert result.exit_code == 0
    assert "Start the TokenScope web dashboard server" in result.output


def test_web_build_help():
    """Test web build subcommand help."""
    result = runner.invoke(app, ["web", "build", "--help"])
    assert result.exit_code == 0
    assert "Build the React frontend" in result.output