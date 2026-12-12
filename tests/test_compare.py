"""Tests for compare and trends commands."""

from __future__ import annotations

import tempfile
from pathlib import Path
import json

import pytest
from typer.testing import CliRunner

from tokenscope.cli.main import app


class TestCompareCommands:
    """Test compare and trends CLI commands."""

    @pytest.fixture
    def runner(self):
        return CliRunner()

    def create_session_file(self, session_id: str, num_tool_results: int = 1) -> Path:
        """Create a temporary session JSONL file."""
        f = tempfile.NamedTemporaryFile(suffix=".jsonl", mode="w", delete=False)
        events = [
            {"type": "user", "message": {"role": "user", "content": "Hello"}, "session_id": session_id, "timestamp": "2024-01-01T10:00:00Z"},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Hi there!"}], "usage": {"input_tokens": 10, "output_tokens": 5}}, "session_id": session_id, "timestamp": "2024-01-01T10:00:01Z"},
        ]
        for i in range(num_tool_results):
            events.append({"type": "tool_use", "tool_use": {"name": "Read", "input": {"file_path": f"/home/user/file{i}.py"}, "id": f"tool-{i}"}, "session_id": session_id, "timestamp": f"2024-01-01T10:00:{2+i:02d}Z"})
            events.append({"type": "tool_result", "tool_result": {"tool_use_id": f"tool-{i}", "content": [{"type": "text", "text": "x" * 20000}]}, "session_id": session_id, "timestamp": f"2024-01-01T10:00:{3+i:02d}Z"})

        for e in events:
            f.write(json.dumps(e) + "\n")
        f.close()
        return Path(f.name)

    def test_compare_sessions(self, runner):
        """Test comparing two sessions."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            path_a = self.create_session_file("session-a", num_tool_results=1)
            path_b = self.create_session_file("session-b", num_tool_results=2)

            # Analyze both with storage
            for p in [path_a, path_b]:
                result = runner.invoke(app, ["--storage", str(db_path), "analyze", str(p), "--storage"])
                assert result.exit_code == 0, f"Analyze failed: {result.output}"

            # Compare
            result = runner.invoke(app, ["--storage", str(db_path), "compare", "compare", "session-a", "session-b", "--storage"])
            assert result.exit_code == 0, f"Compare failed: {result.output}"
            assert "Total Tokens" in result.output
            assert "Session A" in result.output
            assert "Session B" in result.output

            path_a.unlink()
            path_b.unlink()

    def test_compare_sessions_json_output(self, runner):
        """Test compare with JSON output."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            path_a = self.create_session_file("session-a-json", num_tool_results=1)
            path_b = self.create_session_file("session-b-json", num_tool_results=2)

            for p in [path_a, path_b]:
                result = runner.invoke(app, ["--storage", str(db_path), "analyze", str(p), "--storage"])
                assert result.exit_code == 0

            with tempfile.NamedTemporaryFile(suffix=".json", mode="w", delete=False) as out:
                out_path = Path(out.name)

            result = runner.invoke(app, ["--storage", str(db_path), "compare", "compare", "session-a-json", "session-b-json", "--storage", "-o", str(out_path)])
            assert result.exit_code == 0

            # Verify output file exists and is valid JSON
            assert out_path.exists()
            with open(out_path) as f:
                data = json.load(f)
            assert "session_a" in data
            assert "session_b" in data

            path_a.unlink()
            path_b.unlink()
            out_path.unlink()

    def test_compare_trends(self, runner):
        """Test trends command."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            path = self.create_session_file("trend-test", num_tool_results=1)

            result = runner.invoke(app, ["--storage", str(db_path), "analyze", str(path), "--storage"])
            assert result.exit_code == 0

            # Test trends
            result = runner.invoke(app, ["--storage", str(db_path), "compare", "trends"])
            assert result.exit_code == 0
            assert "Historical Trends" in result.output
            assert "Total Tokens" in result.output

            # Test with chart
            result = runner.invoke(app, ["--storage", str(db_path), "compare", "trends", "--chart"])
            assert result.exit_code == 0
            assert "Historical Trends" in result.output

            # Test with granularity
            result = runner.invoke(app, ["--storage", str(db_path), "compare", "trends", "--granularity", "day"])
            assert result.exit_code == 0

            path.unlink()

    def test_compare_trends_with_filters(self, runner):
        """Test trends with agent filter."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            path = self.create_session_file("trend-filter", num_tool_results=1)

            result = runner.invoke(app, ["--storage", str(db_path), "analyze", str(path), "--storage"])
            assert result.exit_code == 0

            result = runner.invoke(app, ["--storage", str(db_path), "compare", "trends", "--agent", "claude_code"])
            assert result.exit_code == 0

            path.unlink()


class TestHistoryCommands:
    """Test history management commands."""

    @pytest.fixture
    def runner(self):
        return CliRunner()

    def create_session_file(self, session_id: str) -> Path:
        """Create a temporary session JSONL file."""
        f = tempfile.NamedTemporaryFile(suffix=".jsonl", mode="w", delete=False)
        events = [
            {"type": "user", "message": {"role": "user", "content": "Hello"}, "session_id": session_id, "timestamp": "2024-01-01T10:00:00Z"},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Hi there!"}], "usage": {"input_tokens": 10, "output_tokens": 5}}, "session_id": session_id, "timestamp": "2024-01-01T10:00:01Z"},
        ]
        for i in range(1):
            events.append({"type": "tool_use", "tool_use": {"name": "Read", "input": {"file_path": f"/home/user/file{i}.py"}, "id": f"tool-{i}"}, "session_id": session_id, "timestamp": f"2024-01-01T10:00:{2+i:02d}Z"})
            events.append({"type": "tool_result", "tool_result": {"tool_use_id": f"tool-{i}", "content": [{"type": "text", "text": "x" * 20000}]}, "session_id": session_id, "timestamp": f"2024-01-01T10:00:{3+i:02d}Z"})

        for e in events:
            f.write(json.dumps(e) + "\n")
        f.close()
        return Path(f.name)

    def test_history_list(self, runner):
        """Test history list command."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            path = self.create_session_file("history-list-test")

            result = runner.invoke(app, ["--storage", str(db_path), "analyze", str(path), "--storage"])
            assert result.exit_code == 0

            result = runner.invoke(app, ["--storage", str(db_path), "history", "list"])
            assert result.exit_code == 0
            assert "history" in result.output  # Truncated in table

            path.unlink()

    def test_history_show(self, runner):
        """Test history show command."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            path = self.create_session_file("history-show-test")

            result = runner.invoke(app, ["--storage", str(db_path), "analyze", str(path), "--storage"])
            assert result.exit_code == 0

            result = runner.invoke(app, ["--storage", str(db_path), "history", "show", "history-show-test", "--events", "--patterns", "--recommendations", "--costs"])
            assert result.exit_code == 0
            assert "history-show-test" in result.output

            path.unlink()

    def test_history_stats(self, runner):
        """Test history stats command."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            path = self.create_session_file("history-stats-test")

            result = runner.invoke(app, ["--storage", str(db_path), "analyze", str(path), "--storage"])
            assert result.exit_code == 0

            result = runner.invoke(app, ["--storage", str(db_path), "history", "stats"])
            assert result.exit_code == 0
            assert "Total Sessions: 1" in result.output

            path.unlink()

    def test_history_export(self, runner):
        """Test history export command."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            path = self.create_session_file("history-export-test")

            result = runner.invoke(app, ["--storage", str(db_path), "analyze", str(path), "--storage"])
            assert result.exit_code == 0

            with tempfile.NamedTemporaryFile(suffix=".json", mode="w", delete=False) as out:
                out_path = Path(out.name)

            result = runner.invoke(app, ["--storage", str(db_path), "history", "export", "history-export-test", "--format", "json", "--output", str(out_path)])
            assert result.exit_code == 0
            assert out_path.exists()

            with open(out_path) as f:
                data = json.load(f)
            assert data["session"]["id"] == "history-export-test"

            path.unlink()
            out_path.unlink()


class TestExportCommand:
    """Test export command."""

    @pytest.fixture
    def runner(self):
        return CliRunner()

    def create_session_file(self, session_id: str) -> Path:
        f = tempfile.NamedTemporaryFile(suffix=".jsonl", mode="w", delete=False)
        events = [
            {"type": "user", "message": {"role": "user", "content": "Hello"}, "session_id": session_id, "timestamp": "2024-01-01T10:00:00Z"},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Hi there!"}], "usage": {"input_tokens": 10, "output_tokens": 5}}, "session_id": session_id, "timestamp": "2024-01-01T10:00:01Z"},
        ]
        for e in events:
            f.write(json.dumps(e) + "\n")
        f.close()
        return Path(f.name)

    def test_export_from_storage(self, runner):
        """Test export command with --storage flag."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            path = self.create_session_file("export-test")

            result = runner.invoke(app, ["--storage", str(db_path), "analyze", str(path), "--storage"])
            assert result.exit_code == 0

            # Export from storage
            result = runner.invoke(app, ["--storage", str(db_path), "export", "export", "export-test", "--storage", "--format", "json"])
            assert result.exit_code == 0
            assert "export-test" in result.output

            path.unlink()

    def test_export_from_file(self, runner):
        """Test export command from file (without storage)."""
        path = self.create_session_file("export-file-test")

        with tempfile.NamedTemporaryFile(suffix=".json", mode="w", delete=False) as out:
            out_path = Path(out.name)

        result = runner.invoke(app, ["export", "export", str(path), "--format", "json", "--output", str(out_path)])
        assert result.exit_code == 0
        assert out_path.exists()

        with open(out_path) as f:
            data = json.load(f)
        assert "session" in data
        assert data["session"]["event_count"] == 2
        assert "events" in data
        assert len(data["events"]) == 2

        path.unlink()
        out_path.unlink()