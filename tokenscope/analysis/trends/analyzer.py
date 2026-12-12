"""Historical trend analysis for token usage and costs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional

from tokenscope.storage.repository import SessionRepository


@dataclass
class TrendPoint:
    """Single trend data point."""
    timestamp: datetime
    total_tokens: int
    total_cost: float
    event_count: int
    session_count: int
    avg_tokens_per_session: float
    avg_cost_per_session: float


@dataclass
class TrendAnalysis:
    """Complete trend analysis result."""
    period_start: datetime
    period_end: datetime
    granularity: str  # hour, day, week
    points: list[TrendPoint]

    # Summary stats
    total_sessions: int
    total_tokens: int
    total_cost: float
    avg_tokens_per_session: float
    avg_cost_per_session: float

    # Growth rates
    token_growth_rate: float  # % change per period
    cost_growth_rate: float

    # Peaks
    peak_tokens: int
    peak_cost: float
    peak_timestamp: Optional[datetime]

    # By agent/model breakdown
    by_agent: dict[str, dict[str, float]]
    by_model: dict[str, dict[str, float]]


class TrendAnalyzer:
    """Analyze historical trends from stored sessions."""

    def __init__(self, repository: Optional[SessionRepository] = None):
        self.repository = repository or SessionRepository()

    def analyze(
        self,
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
        granularity: str = "day",
        agent: Optional[str] = None,
    ) -> TrendAnalysis:
        """Analyze trends over a time period."""
        # Get all sessions in range
        sessions = self.repository.list_sessions(
            limit=10000,  # Large limit to get all
            agent=agent,
            since=since,
            until=until,
        )

        if not sessions:
            return self._empty_analysis(since, until, granularity)

        # Determine period bounds
        period_start = min(s.started_at for s in sessions)
        period_end = max(s.ended_at or s.started_at for s in sessions)

        # Group by time bucket
        buckets = self._group_by_bucket(sessions, granularity, period_start, period_end)

        # Build trend points
        points = []
        for bucket_start, bucket_sessions in sorted(buckets.items()):
            bucket_end = bucket_start + self._bucket_delta(granularity)
            total_tokens = sum(s.total_tokens for s in bucket_sessions)
            total_cost = sum(s.total_cost for s in bucket_sessions)
            event_count = sum(s.total_events for s in bucket_sessions)
            session_count = len(bucket_sessions)

            points.append(TrendPoint(
                timestamp=bucket_start,
                total_tokens=total_tokens,
                total_cost=total_cost,
                event_count=event_count,
                session_count=session_count,
                avg_tokens_per_session=total_tokens / session_count if session_count else 0,
                avg_cost_per_session=total_cost / session_count if session_count else 0,
            ))

        # Calculate growth rates
        token_growth = self._calculate_growth_rate(
            [p.total_tokens for p in points]
        )
        cost_growth = self._calculate_growth_rate(
            [p.total_cost for p in points]
        )

        # Find peaks
        peak_point = max(points, key=lambda p: p.total_tokens) if points else None
        peak_cost_point = max(points, key=lambda p: p.total_cost) if points else None

        # Agent/model breakdown
        by_agent = self._analyze_by_agent(sessions)
        by_model = self._analyze_by_model(sessions)

        total_tokens = sum(s.total_tokens for s in sessions)
        total_cost = sum(s.total_cost for s in sessions)

        return TrendAnalysis(
            period_start=period_start,
            period_end=period_end,
            granularity=granularity,
            points=points,
            total_sessions=len(sessions),
            total_tokens=total_tokens,
            total_cost=total_cost,
            avg_tokens_per_session=total_tokens / len(sessions),
            avg_cost_per_session=total_cost / len(sessions),
            token_growth_rate=token_growth,
            cost_growth_rate=cost_growth,
            peak_tokens=peak_point.total_tokens if peak_point else 0,
            peak_cost=peak_cost_point.total_cost if peak_cost_point else 0.0,
            peak_timestamp=peak_point.timestamp if peak_point else None,
            by_agent=by_agent,
            by_model=by_model,
        )

    def compare_sessions(
        self,
        session_a_id: str,
        session_b_id: str,
    ) -> dict[str, Any]:
        """Compare two sessions in detail."""
        session_a = self.repository.get_session(session_a_id)
        session_b = self.repository.get_session(session_b_id)

        if not session_a or not session_b:
            raise ValueError("One or both sessions not found")

        # Get events for detailed comparison
        events_a = self.repository.get_session_events(session_a_id)
        events_b = self.repository.get_session_events(session_b_id)

        # Get cost breakdowns
        costs_a = self.repository.get_session_cost_breakdowns(session_a_id)
        costs_b = self.repository.get_session_cost_breakdowns(session_b_id)

        return {
            "session_a": self._session_to_dict(session_a, events_a, costs_a),
            "session_b": self._session_to_dict(session_b, events_b, costs_b),
            "diff": self._compute_diff(session_a, session_b, events_a, events_b, costs_a, costs_b),
        }

    def _session_to_dict(
        self, session: Any, events: list[Any], costs: list[Any]
    ) -> dict[str, Any]:
        """Convert session to dictionary."""
        return {
            "id": session.session_id,
            "agent": session.agent,
            "model": session.model,
            "started_at": session.started_at.isoformat() if session.started_at else None,
            "ended_at": session.ended_at.isoformat() if session.ended_at else None,
            "duration_seconds": session.duration_seconds,
            "total_events": session.total_events,
            "total_tokens": session.total_tokens,
            "actual_tokens": session.actual_tokens,
            "estimated_tokens": session.estimated_tokens,
            "attributed_tokens": session.attributed_tokens,
            "total_cost": session.total_cost,
            "input_cost": session.input_cost,
            "output_cost": session.output_cost,
            "cache_read_cost": session.cache_read_cost,
            "cache_write_cost": session.cache_write_cost,
            "event_types": {
                "user_messages": session.user_messages,
                "assistant_messages": session.assistant_messages,
                "tool_calls": session.tool_calls,
                "tool_results": session.tool_results,
            },
            "patterns": session.patterns_detected or [],
            "recommendations": session.recommendations_generated or [],
            "cost_breakdowns": [
                {
                    "group_by": c.group_by,
                    "group_value": c.group_value,
                    "total_cost": c.total_cost,
                    "input_tokens": c.input_tokens,
                    "output_tokens": c.output_tokens,
                    "event_count": c.event_count,
                }
                for c in costs
            ],
        }

    def _compute_diff(
        self,
        session_a: Any,
        session_b: Any,
        events_a: list[Any],
        events_b: list[Any],
        costs_a: list[Any],
        costs_b: list[Any],
    ) -> dict[str, Any]:
        """Compute differences between two sessions."""
        def pct_change(a: float, b: float) -> Optional[float]:
            if a == 0:
                return None
            return ((b - a) / a) * 100

        return {
            "tokens": {
                "a": session_a.total_tokens,
                "b": session_b.total_tokens,
                "diff": session_b.total_tokens - session_a.total_tokens,
                "pct_change": pct_change(session_a.total_tokens, session_b.total_tokens),
            },
            "cost": {
                "a": session_a.total_cost,
                "b": session_b.total_cost,
                "diff": session_b.total_cost - session_a.total_cost,
                "pct_change": pct_change(session_a.total_cost, session_b.total_cost),
            },
            "duration": {
                "a": session_a.duration_seconds or 0,
                "b": session_b.duration_seconds or 0,
                "diff": (session_b.duration_seconds or 0) - (session_a.duration_seconds or 0),
            },
            "events": {
                "a": session_a.total_events,
                "b": session_b.total_events,
                "diff": session_b.total_events - session_a.total_events,
            },
            "token_sources": {
                "actual": {
                    "a": session_a.actual_tokens,
                    "b": session_b.actual_tokens,
                    "diff": session_b.actual_tokens - session_a.actual_tokens,
                },
                "estimated": {
                    "a": session_a.estimated_tokens,
                    "b": session_b.estimated_tokens,
                    "diff": session_b.estimated_tokens - session_a.estimated_tokens,
                },
                "attributed": {
                    "a": session_a.attributed_tokens,
                    "b": session_b.attributed_tokens,
                    "diff": session_b.attributed_tokens - session_a.attributed_tokens,
                },
            },
            "event_types": {
                "user_messages": session_b.user_messages - session_a.user_messages,
                "assistant_messages": session_b.assistant_messages - session_a.assistant_messages,
                "tool_calls": session_b.tool_calls - session_a.tool_calls,
                "tool_results": session_b.tool_results - session_a.tool_results,
            },
            "cost_components": {
                "input": session_b.input_cost - session_a.input_cost,
                "output": session_b.output_cost - session_a.output_cost,
                "cache_read": session_b.cache_read_cost - session_a.cache_read_cost,
                "cache_write": session_b.cache_write_cost - session_a.cache_write_cost,
            },
        }

    def _group_by_bucket(
        self,
        sessions: list[Any],
        granularity: str,
        period_start: datetime,
        period_end: datetime,
    ) -> dict[datetime, list[Any]]:
        """Group sessions into time buckets."""
        delta = self._bucket_delta(granularity)
        buckets: dict[datetime, list[Any]] = {}

        # Initialize all buckets in range
        current = period_start.replace(minute=0, second=0, microsecond=0)
        if granularity == "day":
            current = current.replace(hour=0)
        elif granularity == "week":
            current = current - timedelta(days=current.weekday())
            current = current.replace(hour=0, minute=0, second=0, microsecond=0)

        while current <= period_end:
            buckets[current] = []
            current += delta

        # Assign sessions to buckets
        for session in sessions:
            bucket_start = self._get_bucket_start(session.started_at, granularity)
            if bucket_start in buckets:
                buckets[bucket_start].append(session)

        # Remove empty buckets
        return {k: v for k, v in buckets.items() if v}

    def _bucket_delta(self, granularity: str) -> timedelta:
        """Get timedelta for bucket granularity."""
        if granularity == "hour":
            return timedelta(hours=1)
        elif granularity == "day":
            return timedelta(days=1)
        elif granularity == "week":
            return timedelta(weeks=1)
        else:
            return timedelta(days=1)

    def _get_bucket_start(self, dt: datetime, granularity: str) -> datetime:
        """Get bucket start timestamp for a datetime."""
        if granularity == "hour":
            return dt.replace(minute=0, second=0, microsecond=0)
        elif granularity == "day":
            return dt.replace(hour=0, minute=0, second=0, microsecond=0)
        elif granularity == "week":
            start = dt - timedelta(days=dt.weekday())
            return start.replace(hour=0, minute=0, second=0, microsecond=0)
        return dt.replace(hour=0, minute=0, second=0, microsecond=0)

    def _calculate_growth_rate(self, values: list[float]) -> float:
        """Calculate average growth rate per period."""
        if len(values) < 2:
            return 0.0

        rates = []
        for i in range(1, len(values)):
            if values[i - 1] > 0:
                rates.append((values[i] - values[i - 1]) / values[i - 1] * 100)

        return sum(rates) / len(rates) if rates else 0.0

    def _analyze_by_agent(self, sessions: list[Any]) -> dict[str, dict[str, float]]:
        """Analyze metrics grouped by agent."""
        result: dict[str, dict[str, float]] = {}
        for session in sessions:
            agent = session.agent
            if agent not in result:
                result[agent] = {"sessions": 0, "tokens": 0, "cost": 0.0, "events": 0}
            result[agent]["sessions"] += 1
            result[agent]["tokens"] += session.total_tokens
            result[agent]["cost"] += session.total_cost
            result[agent]["events"] += session.total_events

        # Add averages
        for agent, data in result.items():
            data["avg_tokens"] = data["tokens"] / data["sessions"]
            data["avg_cost"] = data["cost"] / data["sessions"]

        return result

    def _analyze_by_model(self, sessions: list[Any]) -> dict[str, dict[str, float]]:
        """Analyze metrics grouped by model."""
        result: dict[str, dict[str, float]] = {}
        for session in sessions:
            model = session.model or "unknown"
            if model not in result:
                result[model] = {"sessions": 0, "tokens": 0, "cost": 0.0, "events": 0}
            result[model]["sessions"] += 1
            result[model]["tokens"] += session.total_tokens
            result[model]["cost"] += session.total_cost
            result[model]["events"] += session.total_events

        for model, data in result.items():
            data["avg_tokens"] = data["tokens"] / data["sessions"]
            data["avg_cost"] = data["cost"] / data["sessions"]

        return result

    def _empty_analysis(
        self, since: Optional[datetime], until: Optional[datetime], granularity: str
    ) -> TrendAnalysis:
        """Return empty analysis."""
        now = datetime.now()
        return TrendAnalysis(
            period_start=since or now,
            period_end=until or now,
            granularity=granularity,
            points=[],
            total_sessions=0,
            total_tokens=0,
            total_cost=0.0,
            avg_tokens_per_session=0.0,
            avg_cost_per_session=0.0,
            token_growth_rate=0.0,
            cost_growth_rate=0.0,
            peak_tokens=0,
            peak_cost=0.0,
            peak_timestamp=None,
            by_agent={},
            by_model={},
        )