"""Custom exceptions for TokenScope."""

from __future__ import annotations

from pathlib import Path


class TokenScopeError(Exception):
    """Base exception for TokenScope."""

    def __init__(self, message: str, *, cause: Exception | None = None):
        super().__init__(message)
        self.cause = cause


class ParseError(TokenScopeError):
    """Failed to parse session log file."""

    def __init__(
        self,
        message: str,
        *,
        path: Path | None = None,
        line: int | None = None,
        cause: Exception | None = None,
    ):
        super().__init__(message, cause=cause)
        self.path = path
        self.line = line


class NormalizationError(TokenScopeError):
    """Failed to normalize raw event to common schema."""

    def __init__(
        self,
        message: str,
        *,
        raw_event: dict | None = None,
        cause: Exception | None = None,
    ):
        super().__init__(message, cause=cause)
        self.raw_event = raw_event


class AnalysisError(TokenScopeError):
    """Error during analysis phase."""

    def __init__(
        self,
        message: str,
        *,
        session_id: str | None = None,
        cause: Exception | None = None,
    ):
        super().__init__(message, cause=cause)
        self.session_id = session_id


class ConfigError(TokenScopeError):
    """Configuration error."""

    def __init__(
        self,
        message: str,
        *,
        config_key: str | None = None,
        cause: Exception | None = None,
    ):
        super().__init__(message, cause=cause)
        self.config_key = config_key


class StorageError(TokenScopeError):
    """Storage/SQLite error."""

    def __init__(
        self,
        message: str,
        *,
        operation: str | None = None,
        cause: Exception | None = None,
    ):
        super().__init__(message, cause=cause)
        self.operation = operation


class TokenizerError(TokenScopeError):
    """Token estimation error."""

    def __init__(
        self,
        message: str,
        *,
        model: str | None = None,
        cause: Exception | None = None,
    ):
        super().__init__(message, cause=cause)
        self.model = model