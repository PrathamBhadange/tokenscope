"""Real-time file monitoring for live session analysis."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable, Optional

try:
    from watchdog.events import FileSystemEventHandler
    from watchdog.observers import Observer
    WATCHDOG_AVAILABLE = True
except ImportError:
    WATCHDOG_AVAILABLE = False
    FileSystemEventHandler = object
    Observer = object


class SessionFileHandler(FileSystemEventHandler):
    """Handle file system events for session files."""

    def __init__(
        self,
        callback: Callable[[Path], None],
        patterns: list[str] = None,
        debounce_seconds: float = 1.0,
    ):
        super().__init__()
        self.callback = callback
        self.patterns = patterns or ["*.jsonl", "*.json"]
        self._last_modified: dict[str, float] = {}
        self.debounce_seconds = debounce_seconds

    def on_modified(self, event):
        if event.is_directory:
            return

        path = Path(event.src_path)
        if not any(path.match(p) for p in self.patterns):
            return

        # Debounce: ignore rapid successive modifications
        now = time.time()
        key = str(path)
        if key in self._last_modified and now - self._last_modified[key] < self.debounce_seconds:
            return
        self._last_modified[key] = now

        self.callback(path)

    def on_created(self, event):
        """Also handle new file creation."""
        self.on_modified(event)


class SessionWatcher:
    """Watch session directories for new/modified session files."""

    def __init__(
        self,
        paths: list[Path],
        callback: Callable[[Path], None],
        patterns: list[str] = None,
        recursive: bool = True,
        debounce_seconds: float = 1.0,
    ):
        if not WATCHDOG_AVAILABLE:
            raise RuntimeError(
                "watchdog package required for monitoring. Install with: pip install watchdog"
            )

        self.paths = paths
        self.callback = callback
        self.patterns = patterns or ["*.jsonl", "*.json"]
        self.recursive = recursive
        self.debounce_seconds = debounce_seconds
        self.observer: Optional[Observer] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False

    def start(self) -> None:
        """Start watching in background thread."""
        if self._running:
            return

        self.observer = Observer()
        handler = SessionFileHandler(self.callback, self.patterns, self.debounce_seconds)

        for path in self.paths:
            path = Path(path)
            if path.exists():
                self.observer.schedule(handler, str(path), recursive=self.recursive)

        self.observer.start()
        self._running = True

    def stop(self) -> None:
        """Stop watching."""
        if self.observer and self._running:
            self.observer.stop()
            self.observer.join(timeout=5)
            self._running = False

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()


def create_analyze_callback(
    storage_path: Path | None = None,
    model: str | None = None,
    agent: str | None = None,
) -> Callable[[Path], None]:
    """Create a callback that runs the analyze pipeline on file change."""
    from tokenscope.analysis.tokens.pipeline import enrich_session_tokens
    from tokenscope.analysis.costs.calculator import CostCalculator, calculate_session_costs
    from tokenscope.analysis.patterns.detector import detect_patterns
    from tokenscope.analysis.recommendations.engine import generate_recommendations
    from tokenscope.parsers.registry import ParserRegistry
    from tokenscope.storage.repository import SessionRepository
    from tokenscope.config.manager import ConfigManager

    registry = ParserRegistry()
    config = ConfigManager()
    calculator = CostCalculator(config)
    repo = SessionRepository(storage_path) if storage_path else None

    def callback(path: Path):
        try:
            print(f"[Monitor] Analyzing changed session file: {path}")

            # Parse and normalize using registry
            parser = registry.detect_parser(path)
            if not parser:
                print(f"[Monitor] No parser for {path}")
                return

            normalized_events = list(registry.parse_file(path))

            # Enrich tokens
            enriched_events = enrich_session_tokens(normalized_events, config)

            # Calculate costs
            cost_result = calculate_session_costs(enriched_events, config)
            cost_by_model = calculator.calculate_by_model(enriched_events)
            cost_by_event_type = calculator.calculate_by_event_type(enriched_events)
            cost_by_agent = calculator.calculate_by_agent(enriched_events)

            # Detect patterns
            patterns = detect_patterns(enriched_events, cost_result)

            # Generate recommendations
            recommendations = generate_recommendations(patterns, enriched_events, cost_result, agent=agent)

            # Save to storage if available
            if repo:
                session_id = path.stem
                cost_breakdowns = {
                    "model": [
                        {"group_value": k, **v.to_dict()} for k, v in cost_by_model.items()
                    ],
                    "event_type": [
                        {"group_value": k, **v.to_dict()} for k, v in cost_by_event_type.items()
                    ],
                    "agent": [
                        {"group_value": k, **v.to_dict()} for k, v in cost_by_agent.items()
                    ],
                }
                repo.save_session(
                    session_id=session_id,
                    source_path=str(path),
                    agent=parser.agent_type.value,
                    model=model or (enriched_events[0].model if enriched_events else None),
                    events=enriched_events,
                    patterns=patterns,
                    recommendations=recommendations,
                    cost_breakdowns=cost_breakdowns,
                )
                print(f"[Monitor] Saved session {session_id} to storage")

        except Exception as e:
            print(f"[Monitor] Error analyzing {path}: {e}")

    return callback


def create_watcher(
    paths: list[Path] | None = None,
    callback: Callable[[Path], None] | None = None,
    storage_path: Path | None = None,
    model: str | None = None,
    agent: str | None = None,
    debounce_seconds: float = 1.0,
) -> Optional[SessionWatcher]:
    """Factory to create a watcher with default paths and analyze callback."""
    if not WATCHDOG_AVAILABLE:
        return None

    if paths is None:
        paths = [
            Path.home() / ".claude" / "sessions",
            Path.home() / ".codex" / "sessions",
            Path.home() / ".cursor" / "sessions",
            Path.cwd(),
        ]

    # Filter to existing paths
    paths = [p for p in paths if p.exists()]

    if not paths:
        return None

    if callback is None:
        callback = create_analyze_callback(storage_path, model, agent)

    return SessionWatcher(paths, callback, debounce_seconds=debounce_seconds)