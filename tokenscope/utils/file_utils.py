"""File utilities for session discovery and path handling."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable


def find_session_files(
    paths: list[Path],
    recursive: bool = True,
    patterns: list[str] | None = None,
) -> list[Path]:
    """Find session log files from given paths."""
    if patterns is None:
        patterns = ["*.jsonl", "*.json", "*.log"]

    files: list[Path] = []
    for path in paths:
        path = Path(path).expanduser().resolve()
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            if recursive:
                for pattern in patterns:
                    files.extend(path.rglob(pattern))
            else:
                for pattern in patterns:
                    files.extend(path.glob(pattern))

    # Deduplicate and sort
    seen = set()
    unique_files = []
    for f in files:
        try:
            resolved = f.resolve()
            if resolved not in seen:
                seen.add(resolved)
                unique_files.append(f)
        except OSError:
            pass

    return sorted(unique_files)


def is_session_file(path: Path) -> bool:
    """Quick check if file looks like a session log."""
    suffixes = {".jsonl", ".json", ".log"}
    return path.suffix in suffixes


def get_session_id_from_path(path: Path) -> str:
    """Extract session ID from file path."""
    return path.stem


def safe_read_json(path: Path) -> dict | list | None:
    """Safely read JSON file."""
    import json

    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def safe_read_jsonl(path: Path) -> Iterable[dict]:
    """Safely read JSONL file line by line."""
    import json

    try:
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        continue
    except Exception:
        return


def ensure_dir(path: Path) -> Path:
    """Ensure directory exists."""
    path.mkdir(parents=True, exist_ok=True)
    return path