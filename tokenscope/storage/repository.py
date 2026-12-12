"""Repository for session storage operations."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from tokenscope.config.manager import ConfigManager
from tokenscope.storage.database import get_database_manager, create_database_manager
from tokenscope.storage.models import (
    Base,
    CostBreakdownModel,
    EventModel,
    SessionModel,
    TrendSnapshotModel,
    TrendSnapshotDailyModel,
    TrendSnapshotWeeklyModel,
)


class SessionRepository:
    """Repository for session CRUD and query operations."""

    def __init__(self, db_path: Optional[Path] = None):
        if db_path is not None:
            self.db_manager = create_database_manager(db_path)
            self.db_manager.create_tables()
        else:
            self.db_manager = get_database_manager(db_path)
        self._config = ConfigManager()

    def _enforce_retention(self, session: Session) -> None:
        """Enforce max_sessions retention policy by deleting oldest sessions."""
        max_sessions = self._config.config.storage.max_sessions
        if max_sessions <= 0:
            return  # No limit

        count = session.execute(
            select(func.count(SessionModel.id))
        ).scalar() or 0

        if count > max_sessions:
            # Delete oldest sessions beyond the limit
            excess = count - max_sessions
            oldest_ids = session.execute(
                select(SessionModel.id)
                .order_by(SessionModel.started_at.asc())
                .limit(excess)
            ).scalars().all()

            if oldest_ids:
                session.execute(
                    SessionModel.__table__.delete().where(
                        SessionModel.id.in_(oldest_ids)
                    )
                )

    def save_session(
        self,
        session_id: str,
        source_path: str,
        agent: str,
        model: Optional[str],
        events: list[Any],  # NormalizedEvent objects
        patterns: list[Any],  # Pattern objects
        recommendations: list[Any],  # Recommendation objects
        cost_breakdowns: dict[str, list[dict[str, Any]]],
    ) -> SessionModel:
        """Save a complete session with all analysis results."""
        with self.db_manager.session() as session:
            # Check if session already exists
            existing = session.execute(
                select(SessionModel).where(SessionModel.session_id == session_id)
            ).scalar_one_or_none()

            if existing:
                session_obj = existing
            else:
                session_obj = SessionModel(
                    id=session_id,
                    session_id=session_id,
                    source_path=source_path,
                    agent=agent,
                    model=model,
                )
                session.add(session_obj)

            # Update session metadata from events
            if events:
                timestamps = [e.timestamp for e in events]
                session_obj.started_at = min(timestamps)
                session_obj.ended_at = max(timestamps)
                session_obj.duration_seconds = (
                    session_obj.ended_at - session_obj.started_at
                ).total_seconds()

            # Aggregate metrics
            session_obj.total_events = len(events)
            session_obj.total_tokens = sum(e.get_best_tokens().total_tokens for e in events)
            session_obj.actual_tokens = sum(
                e.tokens_actual.total_tokens if e.tokens_actual else 0 for e in events
            )
            session_obj.estimated_tokens = sum(
                e.tokens_estimated.total_tokens if e.tokens_estimated else 0 for e in events
            )
            session_obj.attributed_tokens = sum(
                e.tokens_attributed.total_tokens if e.tokens_attributed else 0 for e in events
            )

            # Cost totals
            total_cost = sum(
                cb.get("total_cost", 0) for cb_list in cost_breakdowns.values() for cb in cb_list
            )
            session_obj.total_cost = total_cost
            session_obj.input_cost = sum(
                cb.get("input_cost", 0) for cb_list in cost_breakdowns.values() for cb in cb_list
            )
            session_obj.output_cost = sum(
                cb.get("output_cost", 0) for cb_list in cost_breakdowns.values() for cb in cb_list
            )
            session_obj.cache_read_cost = sum(
                cb.get("cache_read_cost", 0) for cb_list in cost_breakdowns.values() for cb in cb_list
            )
            session_obj.cache_write_cost = sum(
                cb.get("cache_write_cost", 0) for cb_list in cost_breakdowns.values() for cb in cb_list
            )

            # Event type counts
            session_obj.user_messages = sum(1 for e in events if e.is_user_message())
            session_obj.assistant_messages = sum(1 for e in events if e.is_assistant_message())
            session_obj.tool_calls = sum(1 for e in events if e.is_tool_call())
            session_obj.tool_results = sum(1 for e in events if e.is_tool_result())

            # Patterns and recommendations
            session_obj.patterns_detected = [
                {
                    "type": p.type.value if hasattr(p.type, "value") else str(p.type),
                    "severity": p.severity if isinstance(p.severity, str) else (p.severity.value if hasattr(p.severity, "value") else str(p.severity)),
                    "message": p.message,
                    "details": p.metrics,
                }
                for p in patterns
            ]
            session_obj.recommendations_generated = [
                {
                    "type": r.type.value if hasattr(r.type, "value") else str(r.type),
                    "priority": r.priority if isinstance(r.priority, str) else (r.priority.value if hasattr(r.priority, "value") else str(r.priority)),
                    "title": r.title,
                    "description": r.description,
                    "action_items": r.action_items,
                    "agent_specific": r.agent_specific,
                    "estimated_savings": r.estimated_savings,
                }
                for r in recommendations
            ]

            # Save events
            self._save_events(session, session_id, events)

            # Save cost breakdowns
            self._save_cost_breakdowns(session, session_id, cost_breakdowns)

            # Save trend snapshots
            self._save_trend_snapshots(session, session_id, events)

            # Enforce retention policy
            self._enforce_retention(session)

            session.flush()
            return session_obj

    def _save_events(
        self, session: Session, session_id: str, events: list[Any]
    ) -> None:
        """Save normalized events."""
        # Delete existing events for this session
        session.query(EventModel).filter(EventModel.session_id == session_id).delete()

        for event in events:
            tokens = event.get_best_tokens()
            tool_call = event.tool_call

            event_model = EventModel(
                session_id=session_id,
                event_id=event.event_id,
                event_type=event.event_type.value,
                timestamp=event.timestamp,
                model=event.model,
                token_source=tokens.source.value,
                input_tokens=tokens.input_tokens,
                output_tokens=tokens.output_tokens,
                cache_read_tokens=tokens.cache_read_tokens,
                cache_write_tokens=tokens.cache_write_tokens,
                total_tokens=tokens.total_tokens,
                tool_name=tool_call.name if tool_call else None,
                tool_input=tool_call.input if tool_call else None,
                tool_output=tool_call.output if tool_call else None,
                files_read=[str(p) for p in tool_call.files_read] if tool_call else None,
                files_written=[str(p) for p in tool_call.files_written] if tool_call else None,
                token_delta=event.get_token_delta(),
                cumulative_tokens=event.cumulative_tokens or 0,
                event_metadata=event.metadata,
            )
            session.add(event_model)

    def _save_cost_breakdowns(
        self, session: Session, session_id: str, cost_breakdowns: dict[str, list[dict[str, Any]]]
    ) -> None:
        """Save cost breakdowns by dimension."""
        # Delete existing
        session.query(CostBreakdownModel).filter(
            CostBreakdownModel.session_id == session_id
        ).delete()

        for group_by, breakdowns in cost_breakdowns.items():
            for cb in breakdowns:
                cost_model = CostBreakdownModel(
                    session_id=session_id,
                    group_by=group_by,
                    group_value=cb.get("group_value", ""),
                    input_cost=cb.get("input_cost", 0.0),
                    output_cost=cb.get("output_cost", 0.0),
                    cache_read_cost=cb.get("cache_read_cost", 0.0),
                    cache_write_cost=cb.get("cache_write_cost", 0.0),
                    total_cost=cb.get("total_cost", 0.0),
                    input_tokens=cb.get("input_tokens", 0),
                    output_tokens=cb.get("output_tokens", 0),
                    cache_read_tokens=cb.get("cache_read_tokens", 0),
                    cache_write_tokens=cb.get("cache_write_tokens", 0),
                    event_count=cb.get("event_count", 0),
                )
                session.add(cost_model)

    def _save_trend_snapshots(
        self, session: Session, session_id: str, events: list[Any]
    ) -> None:
        """Create trend snapshots by time buckets (hourly, daily, weekly)."""
        if not events:
            return

        # Delete existing
        session.query(TrendSnapshotModel).filter(
            TrendSnapshotModel.session_id == session_id
        ).delete()
        session.query(TrendSnapshotDailyModel).filter(
            TrendSnapshotDailyModel.session_id == session_id
        ).delete()
        session.query(TrendSnapshotWeeklyModel).filter(
            TrendSnapshotWeeklyModel.session_id == session_id
        ).delete()

        # Group events by hour
        hourly_buckets: dict[datetime, list[Any]] = {}
        for event in events:
            bucket_start = event.timestamp.replace(minute=0, second=0, microsecond=0)
            if bucket_start not in hourly_buckets:
                hourly_buckets[bucket_start] = []
            hourly_buckets[bucket_start].append(event)

        # Group by day for daily rollup
        daily_buckets: dict[datetime, list[Any]] = {}
        for event in events:
            bucket_date = event.timestamp.replace(hour=0, minute=0, second=0, microsecond=0)
            if bucket_date not in daily_buckets:
                daily_buckets[bucket_date] = []
            daily_buckets[bucket_date].append(event)

        # Group by week for weekly rollup (Monday start)
        weekly_buckets: dict[datetime, list[Any]] = {}
        for event in events:
            # Monday = 0, Sunday = 6
            days_since_monday = event.timestamp.weekday()
            week_start = event.timestamp.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days_since_monday)
            if week_start not in weekly_buckets:
                weekly_buckets[week_start] = []
            weekly_buckets[week_start].append(event)

        # Save hourly snapshots
        for bucket_start, bucket_events in sorted(hourly_buckets.items()):
            bucket_end = bucket_start + timedelta(hours=1)

            total_tokens = sum(e.get_best_tokens().total_tokens for e in bucket_events)
            total_cost = sum(
                e.tokens_actual.total_tokens * 0.00001 if e.tokens_actual else
                e.tokens_estimated.total_tokens * 0.00001 if e.tokens_estimated else 0
                for e in bucket_events
            )

            duration_min = max(1, (bucket_end - bucket_start).total_seconds() / 60)
            peak_tokens_per_min = total_tokens / duration_min

            user_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_user_message()
            )
            assistant_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_assistant_message()
            )
            tool_call_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_tool_call()
            )
            tool_result_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_tool_result()
            )

            snapshot = TrendSnapshotModel(
                session_id=session_id,
                bucket_start=bucket_start,
                bucket_end=bucket_end,
                total_tokens=total_tokens,
                total_cost=total_cost,
                event_count=len(bucket_events),
                user_message_tokens=user_tokens,
                assistant_message_tokens=assistant_tokens,
                tool_call_tokens=tool_call_tokens,
                tool_result_tokens=tool_result_tokens,
                peak_tokens_per_min=peak_tokens_per_min,
                peak_cost_per_min=total_cost / duration_min,
                pattern_count=0,
                critical_patterns=0,
            )
            session.add(snapshot)

        # Save daily rollups
        for bucket_date, bucket_events in sorted(daily_buckets.items()):
            total_tokens = sum(e.get_best_tokens().total_tokens for e in bucket_events)
            total_cost = sum(
                e.tokens_actual.total_tokens * 0.00001 if e.tokens_actual else
                e.tokens_estimated.total_tokens * 0.00001 if e.tokens_estimated else 0
                for e in bucket_events
            )

            user_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_user_message()
            )
            assistant_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_assistant_message()
            )
            tool_call_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_tool_call()
            )
            tool_result_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_tool_result()
            )

            # Peak within day (approximate)
            peak_tokens_per_min = total_tokens / (24 * 60)
            peak_cost_per_min = total_cost / (24 * 60)

            daily_snapshot = TrendSnapshotDailyModel(
                session_id=session_id,
                bucket_date=bucket_date,
                total_tokens=total_tokens,
                total_cost=total_cost,
                event_count=len(bucket_events),
                session_count=1,
                user_message_tokens=user_tokens,
                assistant_message_tokens=assistant_tokens,
                tool_call_tokens=tool_call_tokens,
                tool_result_tokens=tool_result_tokens,
                peak_tokens_per_min=peak_tokens_per_min,
                peak_cost_per_min=peak_cost_per_min,
                pattern_count=0,
                critical_patterns=0,
            )
            session.add(daily_snapshot)

        # Save weekly rollups
        for week_start, bucket_events in sorted(weekly_buckets.items()):
            total_tokens = sum(e.get_best_tokens().total_tokens for e in bucket_events)
            total_cost = sum(
                e.tokens_actual.total_tokens * 0.00001 if e.tokens_actual else
                e.tokens_estimated.total_tokens * 0.00001 if e.tokens_estimated else 0
                for e in bucket_events
            )

            user_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_user_message()
            )
            assistant_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_assistant_message()
            )
            tool_call_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_tool_call()
            )
            tool_result_tokens = sum(
                e.get_best_tokens().total_tokens for e in bucket_events if e.is_tool_result()
            )

            peak_tokens_per_min = total_tokens / (7 * 24 * 60)
            peak_cost_per_min = total_cost / (7 * 24 * 60)

            weekly_snapshot = TrendSnapshotWeeklyModel(
                session_id=session_id,
                bucket_week_start=week_start,
                total_tokens=total_tokens,
                total_cost=total_cost,
                event_count=len(bucket_events),
                session_count=1,
                user_message_tokens=user_tokens,
                assistant_message_tokens=assistant_tokens,
                tool_call_tokens=tool_call_tokens,
                tool_result_tokens=tool_result_tokens,
                peak_tokens_per_min=peak_tokens_per_min,
                peak_cost_per_min=peak_cost_per_min,
                pattern_count=0,
                critical_patterns=0,
            )
            session.add(weekly_snapshot)

    def get_session(self, session_id: str) -> Optional[SessionModel]:
        """Get session by ID."""
        with self.db_manager.session() as session:
            return session.execute(
                select(SessionModel).where(SessionModel.session_id == session_id)
            ).scalar_one_or_none()

    def list_sessions(
        self,
        limit: int = 20,
        offset: int = 0,
        agent: Optional[str] = None,
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
    ) -> list[SessionModel]:
        """List sessions with filters."""
        with self.db_manager.session() as session:
            query = select(SessionModel).order_by(desc(SessionModel.started_at))

            if agent:
                query = query.where(SessionModel.agent == agent)
            if since:
                query = query.where(SessionModel.started_at >= since)
            if until:
                query = query.where(SessionModel.started_at <= until)

            query = query.limit(limit).offset(offset)
            return list(session.execute(query).scalars().all())

    def get_session_events(self, session_id: str) -> list[EventModel]:
        """Get all events for a session."""
        with self.db_manager.session() as session:
            return list(
                session.execute(
                    select(EventModel)
                    .where(EventModel.session_id == session_id)
                    .order_by(EventModel.timestamp)
                ).scalars().all()
            )

    def get_session_cost_breakdowns(
        self, session_id: str, group_by: Optional[str] = None
    ) -> list[CostBreakdownModel]:
        """Get cost breakdowns for a session."""
        with self.db_manager.session() as session:
            query = select(CostBreakdownModel).where(
                CostBreakdownModel.session_id == session_id
            )
            if group_by:
                query = query.where(CostBreakdownModel.group_by == group_by)
            return list(session.execute(query).scalars().all())

    def get_stats(self) -> dict[str, Any]:
        """Get overall statistics."""
        with self.db_manager.session() as session:
            total_sessions = session.execute(
                select(func.count(SessionModel.id))
            ).scalar() or 0

            total_events = session.execute(
                select(func.count(EventModel.id))
            ).scalar() or 0

            total_tokens = session.execute(
                select(func.sum(SessionModel.total_tokens))
            ).scalar() or 0

            total_cost = session.execute(
                select(func.sum(SessionModel.total_cost))
            ).scalar() or 0.0

            agents = session.execute(
                select(SessionModel.agent, func.count(SessionModel.id))
                .group_by(SessionModel.agent)
            ).all()

            models = session.execute(
                select(SessionModel.model, func.count(SessionModel.id))
                .where(SessionModel.model.is_not(None))
                .group_by(SessionModel.model)
            ).all()

            return {
                "total_sessions": total_sessions,
                "total_events": total_events,
                "total_tokens": total_tokens,
                "total_cost": total_cost,
                "by_agent": dict(agents),
                "by_model": dict(models),
            }

    def delete_session(self, session_id: str) -> bool:
        """Delete a session and all related data."""
        with self.db_manager.session() as session:
            session_obj = session.execute(
                select(SessionModel).where(SessionModel.session_id == session_id)
            ).scalar_one_or_none()

            if session_obj:
                session.delete(session_obj)
                return True
            return False

    def clear_all(self) -> int:
        """Clear all sessions. Returns count deleted."""
        with self.db_manager.session() as session:
            count = session.query(SessionModel).count()
            session.query(SessionModel).delete()
            return count

    def get_trend_data(
        self,
        session_id: Optional[str] = None,
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
        bucket: str = "hour",
    ) -> list[dict[str, Any]]:
        """Get trend data for visualization."""
        with self.db_manager.session() as session:
            query = select(TrendSnapshotModel)

            if session_id:
                query = query.where(TrendSnapshotModel.session_id == session_id)
            if since:
                query = query.where(TrendSnapshotModel.bucket_start >= since)
            if until:
                query = query.where(TrendSnapshotModel.bucket_start <= until)

            query = query.order_by(TrendSnapshotModel.bucket_start)
            snapshots = session.execute(query).scalars().all()

            return [
                {
                    "bucket_start": s.bucket_start.isoformat(),
                    "bucket_end": s.bucket_end.isoformat(),
                    "total_tokens": s.total_tokens,
                    "total_cost": s.total_cost,
                    "event_count": s.event_count,
                    "user_message_tokens": s.user_message_tokens,
                    "assistant_message_tokens": s.assistant_message_tokens,
                    "tool_call_tokens": s.tool_call_tokens,
                    "tool_result_tokens": s.tool_result_tokens,
                    "peak_tokens_per_min": s.peak_tokens_per_min,
                    "peak_cost_per_min": s.peak_cost_per_min,
                    "pattern_count": s.pattern_count,
                    "critical_patterns": s.critical_patterns,
                }
                for s in snapshots
            ]

    # --- Additional methods for Web API ---

    def count_sessions(self, **filters) -> int:
        """Count sessions with filters."""
        with self.db_manager.session() as session:
            query = select(func.count(SessionModel.id))

            if filters.get("agent"):
                query = query.where(SessionModel.agent == filters["agent"])
            if filters.get("model"):
                query = query.where(SessionModel.model == filters["model"])
            if filters.get("start_date"):
                query = query.where(SessionModel.started_at >= filters["start_date"])
            if filters.get("end_date"):
                query = query.where(SessionModel.started_at <= filters["end_date"])
            if filters.get("min_cost") is not None:
                query = query.where(SessionModel.total_cost >= filters["min_cost"])
            if filters.get("max_cost") is not None:
                query = query.where(SessionModel.total_cost <= filters["max_cost"])
            if filters.get("search"):
                query = query.where(SessionModel.session_id.ilike(f"%{filters['search']}%"))

            return session.execute(query).scalar() or 0

    def list_sessions(self, limit: int = 20, offset: int = 0, **filters) -> list[SessionModel]:
        """List sessions with extended filters."""
        with self.db_manager.session() as session:
            query = select(SessionModel).order_by(desc(SessionModel.started_at))

            if filters.get("agent"):
                query = query.where(SessionModel.agent == filters["agent"])
            if filters.get("model"):
                query = query.where(SessionModel.model == filters["model"])
            if filters.get("start_date"):
                query = query.where(SessionModel.started_at >= filters["start_date"])
            if filters.get("end_date"):
                query = query.where(SessionModel.started_at <= filters["end_date"])
            if filters.get("min_cost") is not None:
                query = query.where(SessionModel.total_cost >= filters["min_cost"])
            if filters.get("max_cost") is not None:
                query = query.where(SessionModel.total_cost <= filters["max_cost"])
            if filters.get("search"):
                query = query.where(SessionModel.session_id.ilike(f"%{filters['search']}%"))

            query = query.limit(limit).offset(offset)
            return list(session.execute(query).scalars().all())

    def get_statistics(self) -> dict:
        """Get aggregated statistics across all sessions."""
        with self.db_manager.session() as session:
            total_sessions = session.execute(
                select(func.count(SessionModel.id))
            ).scalar() or 0

            total_tokens = session.execute(
                select(func.sum(SessionModel.total_tokens))
            ).scalar() or 0

            total_cost = session.execute(
                select(func.sum(SessionModel.total_cost))
            ).scalar() or 0.0

            avg_tokens = session.execute(
                select(func.avg(SessionModel.total_tokens))
            ).scalar() or 0

            avg_cost = session.execute(
                select(func.avg(SessionModel.total_cost))
            ).scalar() or 0.0

            unique_agents = session.execute(
                select(func.count(func.distinct(SessionModel.agent)))
            ).scalar() or 0

            unique_models = session.execute(
                select(func.count(func.distinct(SessionModel.model)))
                .where(SessionModel.model.is_not(None))
            ).scalar() or 0

            date_range = session.execute(
                select(func.min(SessionModel.started_at), func.max(SessionModel.started_at))
            ).first()

            return {
                "total_sessions": total_sessions,
                "total_tokens": total_tokens,
                "total_cost_usd": float(total_cost),
                "avg_tokens_per_session": float(avg_tokens),
                "avg_cost_per_session": float(avg_cost),
                "unique_agents": unique_agents,
                "unique_models": unique_models,
                "date_range": {
                    "start": date_range[0].isoformat() if date_range and date_range[0] else None,
                    "end": date_range[1].isoformat() if date_range and date_range[1] else None,
                },
            }

    def get_cost_breakdown(self, session_id: str) -> dict:
        """Get detailed cost breakdown for a session."""
        with self.db_manager.session() as session:
            breakdowns = session.execute(
                select(CostBreakdownModel).where(CostBreakdownModel.session_id == session_id)
            ).scalars().all()

            result = {}
            for cb in breakdowns:
                if cb.group_by not in result:
                    result[cb.group_by] = []
                result[cb.group_by].append({
                    "group_value": cb.group_value,
                    "input_tokens": cb.input_tokens,
                    "output_tokens": cb.output_tokens,
                    "cache_read_tokens": cb.cache_read_tokens,
                    "cache_write_tokens": cb.cache_write_tokens,
                    "total_tokens": cb.input_tokens + cb.output_tokens + cb.cache_read_tokens + cb.cache_write_tokens,
                    "input_cost_usd": cb.input_cost,
                    "output_cost_usd": cb.output_cost,
                    "cache_read_cost_usd": cb.cache_read_cost,
                    "cache_write_cost_usd": cb.cache_write_cost,
                    "total_cost_usd": cb.total_cost,
                    "event_count": cb.event_count,
                })
            return result

    def get_aggregated_cost_breakdown(self, **filters) -> dict:
        """Get aggregated cost breakdown across all sessions."""
        with self.db_manager.session() as session:
            # Build base query
            query = select(SessionModel)
            if filters.get("agent"):
                query = query.where(SessionModel.agent == filters["agent"])
            if filters.get("model"):
                query = query.where(SessionModel.model == filters["model"])
            if filters.get("start_date"):
                query = query.where(SessionModel.started_at >= filters["start_date"])
            if filters.get("end_date"):
                query = query.where(SessionModel.started_at <= filters["end_date"])

            sessions = session.execute(query).scalars().all()

            # Aggregate by model
            by_model = {}
            by_agent = {}
            by_event_type = {}

            total_cost = 0.0
            total_tokens = 0
            total_input = 0
            total_output = 0
            total_cache_read = 0
            total_cache_write = 0

            for s in sessions:
                total_cost += s.total_cost or 0
                total_tokens += s.total_tokens or 0
                total_input += s.input_tokens or 0
                total_output += s.output_tokens or 0
                total_cache_read += s.cache_read_tokens or 0
                total_cache_write += s.cache_write_tokens or 0

                # By model
                model = s.model or "unknown"
                if model not in by_model:
                    by_model[model] = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "total_tokens": 0, "input_cost_usd": 0, "output_cost_usd": 0, "cache_read_cost_usd": 0, "cache_write_cost_usd": 0, "total_cost_usd": 0, "event_count": 0}
                by_model[model]["input_tokens"] += s.input_tokens or 0
                by_model[model]["output_tokens"] += s.output_tokens or 0
                by_model[model]["cache_read_tokens"] += s.cache_read_tokens or 0
                by_model[model]["cache_write_tokens"] += s.cache_write_tokens or 0
                by_model[model]["total_tokens"] += s.total_tokens or 0
                by_model[model]["input_cost_usd"] += s.input_cost or 0
                by_model[model]["output_cost_usd"] += s.output_cost or 0
                by_model[model]["cache_read_cost_usd"] += s.cache_read_cost or 0
                by_model[model]["cache_write_cost_usd"] += s.cache_write_cost or 0
                by_model[model]["total_cost_usd"] += s.total_cost or 0
                by_model[model]["event_count"] += s.total_events or 0

                # By agent
                agent = s.agent
                if agent not in by_agent:
                    by_agent[agent] = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "total_tokens": 0, "input_cost_usd": 0, "output_cost_usd": 0, "cache_read_cost_usd": 0, "cache_write_cost_usd": 0, "total_cost_usd": 0, "event_count": 0}
                by_agent[agent]["input_tokens"] += s.input_tokens or 0
                by_agent[agent]["output_tokens"] += s.output_tokens or 0
                by_agent[agent]["cache_read_tokens"] += s.cache_read_tokens or 0
                by_agent[agent]["cache_write_tokens"] += s.cache_write_tokens or 0
                by_agent[agent]["total_tokens"] += s.total_tokens or 0
                by_agent[agent]["input_cost_usd"] += s.input_cost or 0
                by_agent[agent]["output_cost_usd"] += s.output_cost or 0
                by_agent[agent]["cache_read_cost_usd"] += s.cache_read_cost or 0
                by_agent[agent]["cache_write_cost_usd"] += s.cache_write_cost or 0
                by_agent[agent]["total_cost_usd"] += s.total_cost or 0
                by_agent[agent]["event_count"] += s.total_events or 0

            return {
                "total_cost_usd": total_cost,
                "total_tokens": total_tokens,
                "total_input_tokens": total_input,
                "total_output_tokens": total_output,
                "total_cache_read_tokens": total_cache_read,
                "total_cache_write_tokens": total_cache_write,
                "by_model": [{"model": k, **v} for k, v in by_model.items()],
                "by_agent": [{"agent": k, **v} for k, v in by_agent.items()],
                "by_event_type": [{"event_type": k, **v} for k, v in by_event_type.items()],
            }

    def get_cost_trends(self, granularity: str = "day", **filters) -> list[dict]:
        """Get cost trends over time."""
        with self.db_manager.session() as session:
            if granularity == "hour":
                model = TrendSnapshotModel
                date_col = TrendSnapshotModel.bucket_start
            elif granularity == "day":
                model = TrendSnapshotDailyModel
                date_col = TrendSnapshotDailyModel.bucket_date
            elif granularity == "week":
                model = TrendSnapshotWeeklyModel
                date_col = TrendSnapshotWeeklyModel.bucket_week_start
            else:
                raise ValueError(f"Invalid granularity: {granularity}")

            query = select(
                date_col.label("timestamp"),
                func.sum(model.total_cost).label("cost_usd"),
                func.sum(model.total_tokens).label("tokens"),
                func.count(func.distinct(model.session_id)).label("session_count"),
            )

            if filters.get("agent"):
                query = query.where(model.session_id.in_(
                    select(SessionModel.session_id).where(SessionModel.agent == filters["agent"])
                ))
            if filters.get("model"):
                query = query.where(model.session_id.in_(
                    select(SessionModel.session_id).where(SessionModel.model == filters["model"])
                ))
            if filters.get("start_date"):
                query = query.where(date_col >= filters["start_date"])
            if filters.get("end_date"):
                query = query.where(date_col <= filters["end_date"])

            query = query.group_by(date_col).order_by(date_col)

            results = session.execute(query).all()
            return [
                {
                    "timestamp": r.timestamp,
                    "cost_usd": float(r.cost_usd or 0),
                    "tokens": r.tokens or 0,
                    "session_count": r.session_count or 0,
                }
                for r in results
            ]

    def get_trends(self, metric: str, granularity: str, **filters) -> list[dict]:
        """Get trend data for a specific metric."""
        with self.db_manager.session() as session:
            if granularity == "hour":
                model = TrendSnapshotModel
                date_col = TrendSnapshotModel.bucket_start
            elif granularity == "day":
                model = TrendSnapshotDailyModel
                date_col = TrendSnapshotDailyModel.bucket_date
            elif granularity == "week":
                model = TrendSnapshotWeeklyModel
                date_col = TrendSnapshotWeeklyModel.bucket_week_start
            else:
                raise ValueError(f"Invalid granularity: {granularity}")

            # Map metric to column
            metric_col = {
                "cost": model.total_cost,
                "tokens": model.total_tokens,
                "sessions": model.session_count if hasattr(model, 'session_count') else func.count(func.distinct(model.session_id)),
                "duration": func.avg(model.peak_tokens_per_min),
            }.get(metric, model.total_cost)

            query = select(
                date_col.label("timestamp"),
                func.sum(metric_col).label("value"),
            )

            if filters.get("agent"):
                query = query.where(model.session_id.in_(
                    select(SessionModel.session_id).where(SessionModel.agent == filters["agent"])
                ))
            if filters.get("model"):
                query = query.where(model.session_id.in_(
                    select(SessionModel.session_id).where(SessionModel.model == filters["model"])
                ))
            if filters.get("start_date"):
                query = query.where(date_col >= filters["start_date"])
            if filters.get("end_date"):
                query = query.where(date_col <= filters["end_date"])

            query = query.group_by(date_col).order_by(date_col)

            results = session.execute(query).all()
            return [
                {"timestamp": r.timestamp, "value": float(r.value or 0)}
                for r in results
            ]

    def get_grouped_trends(self, metric: str, granularity: str, group_by: str, **filters) -> dict:
        """Get grouped trend data (multiple series)."""
        with self.db_manager.session() as session:
            if granularity == "hour":
                model = TrendSnapshotModel
                date_col = TrendSnapshotModel.bucket_start
            elif granularity == "day":
                model = TrendSnapshotDailyModel
                date_col = TrendSnapshotDailyModel.bucket_date
            elif granularity == "week":
                model = TrendSnapshotWeeklyModel
                date_col = TrendSnapshotWeeklyModel.bucket_week_start
            else:
                raise ValueError(f"Invalid granularity: {granularity}")

            # Get distinct group values
            if group_by == "agent":
                group_col = SessionModel.agent
                group_table = SessionModel
            elif group_by == "model":
                group_col = SessionModel.model
                group_table = SessionModel
            elif group_by == "event_type":
                group_col = EventModel.event_type
                group_table = EventModel
            else:
                raise ValueError(f"Invalid group_by: {group_by}")

            # Get distinct values
            group_query = select(func.distinct(group_col)).where(group_col.is_not(None))
            if filters.get("agent") and group_by != "agent":
                group_query = group_query.where(SessionModel.agent == filters["agent"])
            if filters.get("model") and group_by != "model":
                group_query = group_query.where(SessionModel.model == filters["model"])

            group_values = [r[0] for r in session.execute(group_query).all() if r[0]]

            # Build trend for each group
            result = {}
            for group_val in group_values:
                group_filters = filters.copy()
                group_filters[group_by] = group_val
                result[group_val] = self.get_trends(metric, granularity, **group_filters)

            return result

    def get_session_events(self, session_id: str, limit: int = 100, offset: int = 0, event_type: str = None) -> list[EventModel]:
        """Get events for a session with pagination."""
        with self.db_manager.session() as session:
            query = select(EventModel).where(EventModel.session_id == session_id)
            if event_type:
                query = query.where(EventModel.event_type == event_type)
            query = query.order_by(EventModel.timestamp).limit(limit).offset(offset)
            return list(session.execute(query).scalars().all())

    def count_session_events(self, session_id: str, event_type: str = None) -> int:
        """Count events for a session."""
        with self.db_manager.session() as session:
            query = select(func.count(EventModel.id)).where(EventModel.session_id == session_id)
            if event_type:
                query = query.where(EventModel.event_type == event_type)
            return session.execute(query).scalar() or 0

    # Pattern methods
    def get_session_patterns(self, session_id: str, pattern_type: str = None, min_severity: str = None):
        """Get patterns for a session."""
        session_obj = self.get_session(session_id)
        if not session_obj or not session_obj.patterns_detected:
            return []

        patterns = session_obj.patterns_detected
        if pattern_type:
            patterns = [p for p in patterns if p.get("type") == pattern_type]
        if min_severity:
            severity_order = {"low": 0, "medium": 1, "high": 2, "critical": 3}
            min_level = severity_order.get(min_severity, 0)
            patterns = [p for p in patterns if severity_order.get(p.get("severity", "low"), 0) >= min_level]

        # Convert to objects with attributes
        class PatternObj:
            def __init__(self, data):
                self.pattern_type = data.get("type", "")
                self.severity = data.get("severity", "low")
                self.description = data.get("message", "")
                self.location = None
                self.metadata = data.get("details", {})
                self.detected_at = session_obj.started_at

        return [PatternObj(p) for p in patterns]

    def list_patterns(self, limit: int = 50, offset: int = 0, **filters) -> list:
        """List all patterns across sessions."""
        with self.db_manager.session() as session:
            query = select(SessionModel).where(SessionModel.patterns_detected.is_not(None))
            if filters.get("agent"):
                query = query.where(SessionModel.agent == filters["agent"])
            if filters.get("start_date"):
                query = query.where(SessionModel.started_at >= filters["start_date"])
            if filters.get("end_date"):
                query = query.where(SessionModel.started_at <= filters["end_date"])

            sessions = session.execute(query).scalars().all()

            all_patterns = []
            for s in sessions:
                if s.patterns_detected:
                    for p in s.patterns_detected:
                        if filters.get("pattern_type") and p.get("type") != filters["pattern_type"]:
                            continue
                        if filters.get("severity") and p.get("severity") != filters["severity"]:
                            continue
                        all_patterns.append({
                            "pattern_type": p.get("type", ""),
                            "severity": p.get("severity", "low"),
                            "description": p.get("message", ""),
                            "location": None,
                            "metadata": p.get("details", {}),
                            "detected_at": s.started_at,
                            "session_id": s.session_id,
                        })

            # Sort by detected_at descending
            all_patterns.sort(key=lambda x: x["detected_at"] or datetime.min, reverse=True)
            return all_patterns[offset:offset + limit]

    def count_patterns(self, **filters) -> int:
        """Count patterns across sessions."""
        with self.db_manager.session() as session:
            query = select(SessionModel).where(SessionModel.patterns_detected.is_not(None))
            if filters.get("agent"):
                query = query.where(SessionModel.agent == filters["agent"])
            if filters.get("start_date"):
                query = query.where(SessionModel.started_at >= filters["start_date"])
            if filters.get("end_date"):
                query = query.where(SessionModel.started_at <= filters["end_date"])

            sessions = session.execute(query).scalars().all()

            count = 0
            for s in sessions:
                if s.patterns_detected:
                    for p in s.patterns_detected:
                        if filters.get("pattern_type") and p.get("type") != filters["pattern_type"]:
                            continue
                        if filters.get("severity") and p.get("severity") != filters["severity"]:
                            continue
                        count += 1
            return count

    def get_pattern_statistics(self) -> dict:
        """Get aggregated pattern statistics."""
        with self.db_manager.session() as session:
            sessions = session.execute(
                select(SessionModel).where(SessionModel.patterns_detected.is_not(None))
            ).scalars().all()

            total = 0
            by_type = {}
            by_severity = {}
            by_agent = {}

            for s in sessions:
                if s.patterns_detected:
                    for p in s.patterns_detected:
                        total += 1
                        ptype = p.get("type", "unknown")
                        severity = p.get("severity", "low")
                        by_type[ptype] = by_type.get(ptype, 0) + 1
                        by_severity[severity] = by_severity.get(severity, 0) + 1
                        by_agent[s.agent] = by_agent.get(s.agent, 0) + 1

            return {
                "total_patterns": total,
                "by_type": by_type,
                "by_severity": by_severity,
                "by_agent": by_agent,
            }

    # Recommendation methods
    def get_session_recommendations(self, session_id: str, recommendation_type: str = None, min_priority: str = None):
        """Get recommendations for a session."""
        session_obj = self.get_session(session_id)
        if not session_obj or not session_obj.recommendations_generated:
            return []

        recommendations = session_obj.recommendations_generated
        if recommendation_type:
            recommendations = [r for r in recommendations if r.get("type") == recommendation_type]
        if min_priority:
            priority_order = {"low": 0, "medium": 1, "high": 2, "critical": 3}
            min_level = priority_order.get(min_priority, 0)
            recommendations = [r for r in recommendations if priority_order.get(r.get("priority", "low"), 0) >= min_level]

        class RecObj:
            def __init__(self, data):
                self.recommendation_type = data.get("type", "")
                self.priority = data.get("priority", "low")
                self.title = data.get("title", "")
                self.description = data.get("description", "")
                self.estimated_savings_usd = data.get("estimated_savings", {}).get("cost_usd")
                self.estimated_tokens_saved = data.get("estimated_savings", {}).get("tokens")
                self.action_items = data.get("action_items", [])
                self.metadata = {"agent_specific": data.get("agent_specific", False)}
                self.created_at = session_obj.started_at

        return [RecObj(r) for r in recommendations]

    def list_recommendations(self, limit: int = 50, offset: int = 0, **filters) -> list:
        """List all recommendations across sessions."""
        with self.db_manager.session() as session:
            query = select(SessionModel).where(SessionModel.recommendations_generated.is_not(None))
            if filters.get("agent"):
                query = query.where(SessionModel.agent == filters["agent"])
            if filters.get("start_date"):
                query = query.where(SessionModel.started_at >= filters["start_date"])
            if filters.get("end_date"):
                query = query.where(SessionModel.started_at <= filters["end_date"])

            sessions = session.execute(query).scalars().all()

            all_recs = []
            for s in sessions:
                if s.recommendations_generated:
                    for r in s.recommendations_generated:
                        if filters.get("recommendation_type") and r.get("type") != filters["recommendation_type"]:
                            continue
                        if filters.get("priority") and r.get("priority") != filters["priority"]:
                            continue
                        all_recs.append({
                            "recommendation_type": r.get("type", ""),
                            "priority": r.get("priority", "low"),
                            "title": r.get("title", ""),
                            "description": r.get("description", ""),
                            "estimated_savings_usd": r.get("estimated_savings", {}).get("cost_usd"),
                            "estimated_tokens_saved": r.get("estimated_savings", {}).get("tokens"),
                            "action_items": r.get("action_items", []),
                            "metadata": {"agent_specific": r.get("agent_specific", False)},
                            "created_at": s.started_at,
                            "session_id": s.session_id,
                        })

            all_recs.sort(key=lambda x: x["created_at"] or datetime.min, reverse=True)
            return all_recs[offset:offset + limit]

    def count_recommendations(self, **filters) -> int:
        """Count recommendations across sessions."""
        with self.db_manager.session() as session:
            query = select(SessionModel).where(SessionModel.recommendations_generated.is_not(None))
            if filters.get("agent"):
                query = query.where(SessionModel.agent == filters["agent"])
            if filters.get("start_date"):
                query = query.where(SessionModel.started_at >= filters["start_date"])
            if filters.get("end_date"):
                query = query.where(SessionModel.started_at <= filters["end_date"])

            sessions = session.execute(query).scalars().all()

            count = 0
            for s in sessions:
                if s.recommendations_generated:
                    for r in s.recommendations_generated:
                        if filters.get("recommendation_type") and r.get("type") != filters["recommendation_type"]:
                            continue
                        if filters.get("priority") and r.get("priority") != filters["priority"]:
                            continue
                        count += 1
            return count

    def get_recommendation_statistics(self) -> dict:
        """Get aggregated recommendation statistics."""
        with self.db_manager.session() as session:
            sessions = session.execute(
                select(SessionModel).where(SessionModel.recommendations_generated.is_not(None))
            ).scalars().all()

            total = 0
            by_type = {}
            by_priority = {}
            total_savings = 0.0
            total_tokens = 0

            for s in sessions:
                if s.recommendations_generated:
                    for r in s.recommendations_generated:
                        total += 1
                        rtype = r.get("type", "unknown")
                        priority = r.get("priority", "low")
                        by_type[rtype] = by_type.get(rtype, 0) + 1
                        by_priority[priority] = by_priority.get(priority, 0) + 1
                        if r.get("estimated_savings"):
                            total_savings += r["estimated_savings"].get("cost_usd", 0)
                            total_tokens += r["estimated_savings"].get("tokens", 0)

            return {
                "total_recommendations": total,
                "by_type": by_type,
                "by_priority": by_priority,
                "total_estimated_savings_usd": total_savings,
                "total_estimated_tokens_saved": total_tokens,
            }