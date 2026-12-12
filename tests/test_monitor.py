"""Tests for monitor command and watcher."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from tokenscope.monitoring.watcher import SessionWatcher, SessionFileHandler, create_watcher, WATCHDOG_AVAILABLE


class TestSessionFileHandler:
    """Test file system event handler."""

    def test_on_modified_matches_pattern(self):
        callback = MagicMock()
        handler = SessionFileHandler(callback, patterns=["*.jsonl"])

        event = MagicMock()
        event.is_directory = False
        event.src_path = "/tmp/test.jsonl"

        handler.on_modified(event)
        callback.assert_called_once()

    def test_on_modified_ignores_directory(self):
        callback = MagicMock()
        handler = SessionFileHandler(callback, patterns=["*.jsonl"])

        event = MagicMock()
        event.is_directory = True
        event.src_path = "/tmp/somedir"

        handler.on_modified(event)
        callback.assert_not_called()

    def test_on_modified_ignores_non_matching_pattern(self):
        callback = MagicMock()
        handler = SessionFileHandler(callback, patterns=["*.jsonl"])

        event = MagicMock()
        event.is_directory = False
        event.src_path = "/tmp/test.txt"

        handler.on_modified(event)
        callback.assert_not_called()

    def test_debounce(self):
        callback = MagicMock()
        handler = SessionFileHandler(callback, patterns=["*.jsonl"])

        event = MagicMock()
        event.is_directory = False
        event.src_path = "/tmp/test.jsonl"

        # First call
        handler.on_modified(event)
        assert callback.call_count == 1

        # Rapid second call (within debounce)
        handler.on_modified(event)
        assert callback.call_count == 1

        # Wait for debounce to expire (default is 1.0 second)
        time.sleep(1.1)
        handler.on_modified(event)
        assert callback.call_count == 2

    def test_on_created(self):
        callback = MagicMock()
        handler = SessionFileHandler(callback, patterns=["*.jsonl", "**/*.jsonl"])

        event = MagicMock()
        event.is_directory = False
        event.src_path = "/tmp/new.jsonl"

        handler.on_created(event)
        callback.assert_called_once()


class TestSessionWatcher:
    """Test session watcher."""

    def test_start_stop(self):
        if not WATCHDOG_AVAILABLE:
            pytest.skip("watchdog not available")

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            callback = MagicMock()

            watcher = SessionWatcher([path], callback)
            watcher.start()
            assert watcher._running is True

            watcher.stop()
            assert watcher._running is False

    def test_context_manager(self):
        if not WATCHDOG_AVAILABLE:
            pytest.skip("watchdog not available")

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            callback = MagicMock()

            with SessionWatcher([path], callback) as watcher:
                assert watcher._running is True
            assert watcher._running is False

    def test_watch_nonexistent_path(self):
        if not WATCHDOG_AVAILABLE:
            pytest.skip("watchdog not available")

        callback = MagicMock()
        watcher = SessionWatcher([Path("/nonexistent/path")], callback)
        watcher.start()
        # Should not crash, just not watch anything
        watcher.stop()


class TestCreateWatcher:
    """Test watcher factory function."""

    def test_create_watcher_no_watchdog(self):
        with patch("tokenscope.monitoring.watcher.WATCHDOG_AVAILABLE", False):
            watcher = create_watcher()
            assert watcher is None

    def test_create_watcher_no_valid_paths(self):
        with patch("tokenscope.monitoring.watcher.WATCHDOG_AVAILABLE", True):
            watcher = create_watcher(paths=[Path("/nonexistent")])
            assert watcher is None

    def test_create_watcher_with_callback(self):
        if not WATCHDOG_AVAILABLE:
            pytest.skip("watchdog not available")

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir)
            callback = MagicMock()

            watcher = create_watcher(paths=[path], callback=callback)
            assert watcher is not None
            watcher.stop()


class TestAnalyzeCallback:
    """Test the auto-analysis callback creation."""

    def test_create_analyze_callback(self):
        from tokenscope.monitoring.watcher import create_analyze_callback

        with tempfile.TemporaryDirectory() as tmpdir:
            storage_path = Path(tmpdir) / "test.db"
            callback = create_analyze_callback(storage_path=storage_path)
            assert callable(callback)

    def test_analyze_callback_handles_missing_parser(self):
        from tokenscope.monitoring.watcher import create_analyze_callback

        with tempfile.TemporaryDirectory() as tmpdir:
            storage_path = Path(tmpdir) / "test.db"
            callback = create_analyze_callback(storage_path=storage_path)

            # Create a file with unknown format
            unknown_file = Path(tmpdir) / "unknown.xyz"
            unknown_file.write_text("not a valid session format")

            # Should not raise, just log error
            callback(unknown_file)