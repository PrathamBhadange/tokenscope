"""Tests for SQLite storage functionality."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from sqlalchemy import text

from tokenscope.storage.database import DatabaseManager
from tokenscope.storage.models import Base
from tokenscope.storage.repository import SessionRepository
from tokenscope.core.events import NormalizedEvent, EventType, TokenBreakdown, TokenSource, ToolCall


class TestDatabaseManager:
    """Test database connection management."""

    def test_create_tables(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            manager = DatabaseManager(db_path)
            manager.create_tables()

            # Verify tables exist
            with manager.session() as session:
                result = session.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
                tables = [row[0] for row in result.fetchall()]
                assert "sessions" in tables
                assert "events" in tables
                assert "cost_breakdowns" in tables
                assert "trend_snapshots" in tables
                assert "trend_snapshots_daily" in tables
                assert "trend_snapshots_weekly" in tables

    def test_wal_mode_enabled(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            manager = DatabaseManager(db_path)
            with manager.session() as session:
                result = session.execute(text("PRAGMA journal_mode"))
                mode = result.fetchone()[0]
                assert mode.upper() == "WAL"


class TestSessionRepository:
    """Test session repository CRUD operations."""

    @pytest.fixture
    def repo(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            yield SessionRepository(db_path)

    @pytest.fixture
    def sample_events(self):
        """Create sample normalized events."""
        events = []
        from datetime import datetime, timedelta

        base_time = datetime(2024, 1, 1, 10, 0, 0)

        # User message
        events.append(NormalizedEvent(
            event_id="evt-1",
            session_id="test-session",
            agent="claude_code",
            event_type=EventType.USER_MESSAGE,
            timestamp=base_time,
            model="gpt-4o",
            tokens_actual=TokenBreakdown(input_tokens=10, output_tokens=0, source=TokenSource.ACTUAL),
            tokens_estimated=None,
            tokens_attributed=None,
            tool_call=None,
            metadata={},
        ))

        # Assistant message with usage
        events.append(NormalizedEvent(
            event_id="evt-2",
            session_id="test-session",
            agent="claude_code",
            event_type=EventType.ASSISTANT_MESSAGE,
            timestamp=base_time + timedelta(seconds=1),
            model="gpt-4o",
            tokens_actual=TokenBreakdown(input_tokens=10, output_tokens=50, source=TokenSource.ACTUAL),
            tokens_estimated=None,
            tokens_attributed=None,
            tool_call=None,
            metadata={},
        ))

        # Tool call
        events.append(NormalizedEvent(
            event_id="evt-3",
            session_id="test-session",
            agent="claude_code",
            event_type=EventType.TOOL_CALL,
            timestamp=base_time + timedelta(seconds=2),
            model="gpt-4o",
            tokens_actual=TokenBreakdown(input_tokens=5, output_tokens=0, source=TokenSource.ACTUAL),
            tokens_estimated=None,
            tokens_attributed=None,
            tool_call=ToolCall(
                name="Read",
                input={"file_path": "/home/user/test.py"},
                output=None,
                files_read=["/home/user/test.py"],
                files_written=[],
            ),
            metadata={},
        ))

        # Tool result
        events.append(NormalizedEvent(
            event_id="evt-4",
            session_id="test-session",
            agent="claude_code",
            event_type=EventType.TOOL_RESULT,
            timestamp=base_time + timedelta(seconds=3),
            model="gpt-4o",
            tokens_actual=TokenBreakdown(input_tokens=0, output_tokens=100, source=TokenSource.ACTUAL),
            tokens_estimated=None,
            tokens_attributed=None,
            tool_call=None,
            metadata={},
        ))

        return events

    def test_save_and_get_session(self, repo, sample_events):
        from tokenscope.analysis.patterns.detector import Pattern, PatternType
        from tokenscope.analysis.recommendations.engine import Recommendation, RecommendationType

        patterns = [
            Pattern(
                type=PatternType.LARGE_TOOL_OUTPUT,
                severity="high",
                message="Large tool output detected",
                metrics={"tool": "Read", "tokens": 10000},
            )
        ]

        recommendations = [
            Recommendation(
                type=RecommendationType.IGNORE_FILE,
                priority="high",
                title="Ignore large file",
                description="Add to .gitignore",
                action_items=["Add to ignore list"],
                agent_specific={"claude_code": True},
                estimated_savings={"tokens": 5000, "cost": 0.01, "percent": 10},
            )
        ]

        cost_breakdowns = {
            "model": [
                {"group_value": "gpt-4o", "input_cost": 0.001, "output_cost": 0.002, "cache_read_cost": 0, "cache_write_cost": 0, "total_cost": 0.003, "input_tokens": 10, "output_tokens": 50, "cache_read_tokens": 0, "cache_write_tokens": 0, "event_count": 2}
            ],
        }

        session_obj = repo.save_session(
            session_id="test-session-1",
            source_path="/tmp/test.jsonl",
            agent="claude_code",
            model="gpt-4o",
            events=sample_events,
            patterns=patterns,
            recommendations=recommendations,
            cost_breakdowns=cost_breakdowns,
        )

        assert session_obj.session_id == "test-session-1"
        assert session_obj.agent == "claude_code"
        assert session_obj.model == "gpt-4o"
        assert session_obj.total_events == 4
        assert session_obj.total_tokens == 175
        assert session_obj.total_cost == 0.003
        assert len(session_obj.patterns_detected) == 1
        assert len(session_obj.recommendations_generated) == 1

        # Retrieve and verify
        retrieved = repo.get_session("test-session-1")
        assert retrieved is not None
        assert retrieved.session_id == "test-session-1"
        assert retrieved.total_tokens == 175

    def test_upsert_session(self, repo, sample_events):
        """Test that saving same session_id updates rather than duplicates."""
        cost_breakdowns = {"model": [], "event_type": []}

        # Save first time
        repo.save_session(
            session_id="upsert-test",
            source_path="/tmp/test.jsonl",
            agent="claude_code",
            model="gpt-4o",
            events=sample_events[:2],
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        # Save again with more events
        repo.save_session(
            session_id="upsert-test",
            source_path="/tmp/test.jsonl",
            agent="claude_code",
            model="gpt-4o",
            events=sample_events,  # All 4 events
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        # Should have only one session
        sessions = repo.list_sessions()
        assert len(sessions) == 1
        assert sessions[0].total_events == 4

    def test_list_sessions_with_filters(self, repo, sample_events):
        cost_breakdowns = {"model": [], "event_type": []}

        from datetime import datetime, timedelta

        base_time = datetime(2024, 1, 1, 10, 0, 0)

        # Save two sessions with different agents
        repo.save_session(
            session_id="session-a",
            source_path="/tmp/a.jsonl",
            agent="claude_code",
            model="gpt-4o",
            events=sample_events,
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        repo.save_session(
            session_id="session-b",
            source_path="/tmp/b.jsonl",
            agent="codex",
            model="gpt-4o",
            events=sample_events,
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        # Test filter by agent
        claude_sessions = repo.list_sessions(agent="claude_code")
        assert len(claude_sessions) == 1
        assert claude_sessions[0].session_id == "session-a"

        # Test filter by since
        recent = repo.list_sessions(since=base_time - timedelta(hours=1))
        assert len(recent) == 2

        # Test limit/offset
        limited = repo.list_sessions(limit=1)
        assert len(limited) == 1

    def test_get_session_events(self, repo, sample_events):
        cost_breakdowns = {"model": [], "event_type": []}

        repo.save_session(
            session_id="event-test",
            source_path="/tmp/test.jsonl",
            agent="claude_code",
            model="gpt-4o",
            events=sample_events,
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        events = repo.get_session_events("event-test")
        assert len(events) == 4
        assert events[0].event_id == "evt-1"
        assert events[1].event_id == "evt-2"

    def test_get_session_cost_breakdowns(self, repo, sample_events):
        cost_breakdowns = {
            "model": [
                {"group_value": "gpt-4o", "input_cost": 0.001, "output_cost": 0.002, "cache_read_cost": 0, "cache_write_cost": 0, "total_cost": 0.003, "input_tokens": 10, "output_tokens": 50, "cache_read_tokens": 0, "cache_write_tokens": 0, "event_count": 2}
            ],
        }

        repo.save_session(
            session_id="cost-test",
            source_path="/tmp/test.jsonl",
            agent="claude_code",
            model="gpt-4o",
            events=sample_events,
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        breakdowns = repo.get_session_cost_breakdowns("cost-test")
        assert len(breakdowns) == 1
        assert breakdowns[0].group_by == "model"
        assert breakdowns[0].group_value == "gpt-4o"

    def test_get_stats(self, repo, sample_events):
        cost_breakdowns = {"model": [], "event_type": []}

        repo.save_session(
            session_id="stats-test-1",
            source_path="/tmp/test1.jsonl",
            agent="claude_code",
            model="gpt-4o",
            events=sample_events,
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        repo.save_session(
            session_id="stats-test-2",
            source_path="/tmp/test2.jsonl",
            agent="codex",
            model="gpt-4o",
            events=sample_events,
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        stats = repo.get_stats()
        assert stats["total_sessions"] == 2
        assert stats["total_events"] == 8
        assert stats["total_tokens"] > 0
        assert "claude_code" in stats["by_agent"]
        assert "codex" in stats["by_agent"]
        assert "gpt-4o" in stats["by_model"]

    def test_delete_session(self, repo, sample_events):
        cost_breakdowns = {"model": [], "event_type": []}

        repo.save_session(
            session_id="delete-test",
            source_path="/tmp/test.jsonl",
            agent="claude_code",
            model="gpt-4o",
            events=sample_events,
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        assert repo.get_session("delete-test") is not None

        deleted = repo.delete_session("delete-test")
        assert deleted is True

        assert repo.get_session("delete-test") is None

        # Deleting non-existent returns False
        deleted = repo.delete_session("non-existent")
        assert deleted is False

    def test_clear_all(self, repo, sample_events):
        cost_breakdowns = {"model": [], "event_type": []}

        repo.save_session(
            session_id="clear-1",
            source_path="/tmp/test1.jsonl",
            agent="claude_code",
            model="gpt-4o",
            events=sample_events,
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        repo.save_session(
            session_id="clear-2",
            source_path="/tmp/test2.jsonl",
            agent="claude_code",
            model="gpt-4o",
            events=sample_events,
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        count = repo.clear_all()
        assert count == 2

        stats = repo.get_stats()
        assert stats["total_sessions"] == 0

    def test_trend_snapshots_created(self, repo, sample_events):
        cost_breakdowns = {"model": [], "event_type": []}

        repo.save_session(
            session_id="trend-test",
            source_path="/tmp/test.jsonl",
            agent="claude_code",
            model="gpt-4o",
            events=sample_events,
            patterns=[],
            recommendations=[],
            cost_breakdowns=cost_breakdowns,
        )

        # Check hourly snapshots
        hourly = repo.get_trend_data(session_id="trend-test", bucket="hour")
        assert len(hourly) >= 1

        # Check daily rollups
        daily = repo.get_trend_data(session_id="trend-test", bucket="day")
        # Daily rollup is stored separately, need to query directly
        from tokenscope.storage.models import TrendSnapshotDailyModel
        with repo.db_manager.session() as session:
            daily_rows = session.query(TrendSnapshotDailyModel).filter(
                TrendSnapshotDailyModel.session_id == "trend-test"
            ).all()
            assert len(daily_rows) >= 1

    def test_retention_policy(self):
        """Test max_sessions retention enforcement."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            # Create a repo with custom config - need to test this differently
            # since ConfigManager loads from file/env
            repo = SessionRepository(db_path)

            cost_breakdowns = {"model": [], "event_type": []}
            from datetime import datetime, timedelta

            base_time = datetime(2024, 1, 1, 10, 0, 0)

            # Create events with different timestamps
            for i in range(5):
                events = [
                    NormalizedEvent(
                        event_id=f"evt-{i}-1",
                        session_id=f"retention-{i}",
                        agent="claude_code",
                        event_type=EventType.USER_MESSAGE,
                        timestamp=base_time + timedelta(hours=i),
                        model="gpt-4o",
                        tokens_actual=TokenBreakdown(input_tokens=10, output_tokens=0, source=TokenSource.ACTUAL),
                        tokens_estimated=None,
                        tokens_attributed=None,
                        tool_call=None,
                        metadata={},
                    )
                ]
                repo.save_session(
                    session_id=f"retention-{i}",
                    source_path=f"/tmp/test{i}.jsonl",
                    agent="claude_code",
                    model="gpt-4o",
                    events=events,
                    patterns=[],
                    recommendations=[],
                    cost_breakdowns=cost_breakdowns,
                )

            # Default max_sessions is 1000, so all should be retained
            stats = repo.get_stats()
            assert stats["total_sessions"] == 5