"""SQLAlchemy models for session storage."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for all models."""
    pass


class SessionModel(Base):
    """Session metadata stored in database."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    source_path: Mapped[str] = mapped_column(Text)
    agent: Mapped[str] = mapped_column(String(32), index=True)
    model: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Aggregated metrics
    total_events: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    actual_tokens: Mapped[int] = mapped_column(Integer, default=0)
    estimated_tokens: Mapped[int] = mapped_column(Integer, default=0)
    attributed_tokens: Mapped[int] = mapped_column(Integer, default=0)

    total_cost: Mapped[float] = mapped_column(Float, default=0.0)
    input_cost: Mapped[float] = mapped_column(Float, default=0.0)
    output_cost: Mapped[float] = mapped_column(Float, default=0.0)
    cache_read_cost: Mapped[float] = mapped_column(Float, default=0.0)
    cache_write_cost: Mapped[float] = mapped_column(Float, default=0.0)

    # Token breakdown
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, default=0)

    # Event type counts
    user_messages: Mapped[int] = mapped_column(Integer, default=0)
    assistant_messages: Mapped[int] = mapped_column(Integer, default=0)
    tool_calls: Mapped[int] = mapped_column(Integer, default=0)
    tool_results: Mapped[int] = mapped_column(Integer, default=0)

    # Patterns and recommendations (JSON)
    patterns_detected: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    recommendations_generated: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)

    # Config snapshot
    config_snapshot: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=func.now(), onupdate=func.now())

    # Relationships
    events: Mapped[list["EventModel"]] = relationship(
        "EventModel", back_populates="session", cascade="all, delete-orphan"
    )
    cost_breakdowns: Mapped[list["CostBreakdownModel"]] = relationship(
        "CostBreakdownModel", back_populates="session", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_sessions_agent_started", "agent", "started_at"),
    )

    def __repr__(self) -> str:
        return f"<SessionModel(id={self.id}, session_id={self.session_id}, agent={self.agent})>"


class EventModel(Base):
    """Individual normalized events."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("sessions.id"), index=True)
    event_id: Mapped[str] = mapped_column(String(64), index=True)
    event_type: Mapped[str] = mapped_column(String(32), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, index=True)
    model: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # Token accounting
    token_source: Mapped[str] = mapped_column(String(16))  # actual/estimated/attributed
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)

    # Tool info
    tool_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    tool_input: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    tool_output: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    files_read: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    files_written: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)

    # Computed
    token_delta: Mapped[int] = mapped_column(Integer, default=0)
    cumulative_tokens: Mapped[int] = mapped_column(Integer, default=0)

    # Raw metadata
    event_metadata: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    # Relationship
    session: Mapped["SessionModel"] = relationship("SessionModel", back_populates="events")

    __table_args__ = (
        Index("ix_events_session_timestamp", "session_id", "timestamp"),
        Index("ix_events_type_timestamp", "event_type", "timestamp"),
    )

    def __repr__(self) -> str:
        return f"<EventModel(id={self.id}, session={self.session_id}, type={self.event_type})>"

    def to_dict(self) -> dict[str, Any]:
        """Convert event to dictionary for API response."""
        return {
            "id": self.id,
            "event_id": self.event_id,
            "event_type": self.event_type,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "model": self.model,
            "token_source": self.token_source,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cache_write_tokens": self.cache_write_tokens,
            "total_tokens": self.total_tokens,
            "tool_name": self.tool_name,
            "tool_input": self.tool_input,
            "tool_output": self.tool_output,
            "files_read": self.files_read,
            "files_written": self.files_written,
            "token_delta": self.token_delta,
            "cumulative_tokens": self.cumulative_tokens,
            "event_metadata": self.event_metadata,
        }


class CostBreakdownModel(Base):
    """Cost breakdowns by various dimensions."""

    __tablename__ = "cost_breakdowns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("sessions.id"), index=True)

    # Grouping dimension
    group_by: Mapped[str] = mapped_column(String(32), index=True)  # model, event_type, agent
    group_value: Mapped[str] = mapped_column(String(128), index=True)

    # Costs
    input_cost: Mapped[float] = mapped_column(Float, default=0.0)
    output_cost: Mapped[float] = mapped_column(Float, default=0.0)
    cache_read_cost: Mapped[float] = mapped_column(Float, default=0.0)
    cache_write_cost: Mapped[float] = mapped_column(Float, default=0.0)
    total_cost: Mapped[float] = mapped_column(Float, default=0.0)

    # Token counts
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, default=0)

    # Event count
    event_count: Mapped[int] = mapped_column(Integer, default=0)

    # Relationship
    session: Mapped["SessionModel"] = relationship("SessionModel", back_populates="cost_breakdowns")

    __table_args__ = (
        UniqueConstraint("session_id", "group_by", "group_value", name="uq_cost_breakdown"),
        Index("ix_cost_session_group", "session_id", "group_by"),
    )

    def __repr__(self) -> str:
        return f"<CostBreakdownModel(session={self.session_id}, by={self.group_by}, value={self.group_value})>"


class TrendSnapshotModel(Base):
    """Historical trend snapshots for time-series analysis."""

    __tablename__ = "trend_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("sessions.id"), index=True)

    # Time bucket
    bucket_start: Mapped[datetime] = mapped_column(DateTime, index=True)
    bucket_end: Mapped[datetime] = mapped_column(DateTime)

    # Aggregated metrics
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_cost: Mapped[float] = mapped_column(Float, default=0.0)
    event_count: Mapped[int] = mapped_column(Integer, default=0)

    # By type
    user_message_tokens: Mapped[int] = mapped_column(Integer, default=0)
    assistant_message_tokens: Mapped[int] = mapped_column(Integer, default=0)
    tool_call_tokens: Mapped[int] = mapped_column(Integer, default=0)
    tool_result_tokens: Mapped[int] = mapped_column(Integer, default=0)

    # Peak metrics
    peak_tokens_per_min: Mapped[float] = mapped_column(Float, default=0.0)
    peak_cost_per_min: Mapped[float] = mapped_column(Float, default=0.0)

    # Patterns in this bucket
    pattern_count: Mapped[int] = mapped_column(Integer, default=0)
    critical_patterns: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (
        UniqueConstraint("session_id", "bucket_start", name="uq_trend_snapshot"),
        Index("ix_trend_bucket", "bucket_start"),
    )

    def __repr__(self) -> str:
        return f"<TrendSnapshotModel(session={self.session_id}, bucket={self.bucket_start})>"


class TrendSnapshotDailyModel(Base):
    """Daily trend rollups for fast long-range queries."""

    __tablename__ = "trend_snapshots_daily"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("sessions.id"), index=True)

    # Date bucket
    bucket_date: Mapped[datetime] = mapped_column(DateTime, index=True)

    # Aggregated metrics
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_cost: Mapped[float] = mapped_column(Float, default=0.0)
    event_count: Mapped[int] = mapped_column(Integer, default=0)
    session_count: Mapped[int] = mapped_column(Integer, default=0)

    # By type
    user_message_tokens: Mapped[int] = mapped_column(Integer, default=0)
    assistant_message_tokens: Mapped[int] = mapped_column(Integer, default=0)
    tool_call_tokens: Mapped[int] = mapped_column(Integer, default=0)
    tool_result_tokens: Mapped[int] = mapped_column(Integer, default=0)

    # Peak metrics
    peak_tokens_per_min: Mapped[float] = mapped_column(Float, default=0.0)
    peak_cost_per_min: Mapped[float] = mapped_column(Float, default=0.0)

    # Patterns
    pattern_count: Mapped[int] = mapped_column(Integer, default=0)
    critical_patterns: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (
        UniqueConstraint("session_id", "bucket_date", name="uq_trend_snapshot_daily"),
        Index("ix_trend_daily_date", "bucket_date"),
    )

    def __repr__(self) -> str:
        return f"<TrendSnapshotDailyModel(session={self.session_id}, date={self.bucket_date})>"


class TrendSnapshotWeeklyModel(Base):
    """Weekly trend rollups for fast long-range queries."""

    __tablename__ = "trend_snapshots_weekly"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("sessions.id"), index=True)

    # Week bucket (Monday start)
    bucket_week_start: Mapped[datetime] = mapped_column(DateTime, index=True)

    # Aggregated metrics
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_cost: Mapped[float] = mapped_column(Float, default=0.0)
    event_count: Mapped[int] = mapped_column(Integer, default=0)
    session_count: Mapped[int] = mapped_column(Integer, default=0)

    # By type
    user_message_tokens: Mapped[int] = mapped_column(Integer, default=0)
    assistant_message_tokens: Mapped[int] = mapped_column(Integer, default=0)
    tool_call_tokens: Mapped[int] = mapped_column(Integer, default=0)
    tool_result_tokens: Mapped[int] = mapped_column(Integer, default=0)

    # Peak metrics
    peak_tokens_per_min: Mapped[float] = mapped_column(Float, default=0.0)
    peak_cost_per_min: Mapped[float] = mapped_column(Float, default=0.0)

    # Patterns
    pattern_count: Mapped[int] = mapped_column(Integer, default=0)
    critical_patterns: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (
        UniqueConstraint("session_id", "bucket_week_start", name="uq_trend_snapshot_weekly"),
        Index("ix_trend_weekly_start", "bucket_week_start"),
    )

    def __repr__(self) -> str:
        return f"<TrendSnapshotWeeklyModel(session={self.session_id}, week={self.bucket_week_start})>"