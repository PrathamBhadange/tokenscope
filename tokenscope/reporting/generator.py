"""Rich terminal reporting with tables, charts, and exports."""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.tree import Tree

from tokenscope.analysis.costs.calculator import CostBreakdown, CostCalculator
from tokenscope.analysis.patterns.detector import Pattern, PatternType
from tokenscope.analysis.recommendations.engine import Recommendation, RecommendationType
from tokenscope.analysis.tokens.pipeline import enrich_session_tokens
from tokenscope.config.manager import ConfigManager
from tokenscope.core.events import NormalizedEvent, EventType, TokenSource


class ReportGenerator:
    """Generates rich terminal reports and exports."""

    def __init__(self, config: ConfigManager, console: Console | None = None):
        self.config = config
        self.console = console or Console()
        self.cost_calculator = CostCalculator(config)
        self.report_config = config.config.report

    def generate(
        self,
        events: list[NormalizedEvent],
        patterns: list[Pattern],
        recommendations: list[Recommendation],
        session_id: str = "unknown",
    ) -> None:
        """Generate full report based on config sections."""
        sections = self.report_config.sections

        if "summary" in sections:
            self._print_summary(events, session_id)

        if "tokens" in sections:
            self._print_token_breakdown(events)

        if "costs" in sections:
            self._print_cost_breakdown(events)

        if "patterns" in sections:
            self._print_patterns(patterns)

        if "recommendations" in sections:
            self._print_recommendations(recommendations)

    def _print_summary(self, events: list[NormalizedEvent], session_id: str) -> None:
        """Print session summary."""
        total_events = len(events)
        event_types: dict[str, int] = {}
        agents: dict[str, int] = {}

        for e in events:
            event_types[e.event_type.value] = event_types.get(e.event_type.value, 0) + 1
            agents[e.agent] = agents.get(e.agent, 0) + 1

        total_tokens = sum(e.get_token_delta() for e in events)
        actual_tokens = sum(e.tokens_actual.total_tokens if e.tokens_actual else 0 for e in events)
        estimated_tokens = sum(e.tokens_estimated.total_tokens if e.tokens_estimated else 0 for e in events)

        table = Table(title=f"Session Summary: {session_id}", show_header=True, header_style="bold cyan")
        table.add_column("Metric", style="white")
        table.add_column("Value", style="green")

        table.add_row("Total Events", str(total_events))
        table.add_row("Total Tokens", f"{total_tokens:,}")
        table.add_row("  Actual", f"{actual_tokens:,}")
        table.add_row("  Estimated", f"{estimated_tokens:,}")
        table.add_row("Agents", ", ".join(f"{k} ({v})" for k, v in agents.items()))
        table.add_row("Event Types", ", ".join(f"{k} ({v})" for k, v in event_types.items()))

        if events:
            from datetime import timezone
            t0 = events[0].timestamp
            t1 = events[-1].timestamp
            if t0.tzinfo != t1.tzinfo:
                if t0.tzinfo is None:
                    t0 = t0.replace(tzinfo=timezone.utc)
                if t1.tzinfo is None:
                    t1 = t1.replace(tzinfo=timezone.utc)
            duration = (t1 - t0).total_seconds() / 60
            table.add_row("Duration", f"{duration:.1f} min")
            if duration > 0:
                table.add_row("Velocity", f"{total_tokens/duration:.0f} tokens/min")

        self.console.print(table)
        self.console.print()

    def _print_token_breakdown(self, events: list[NormalizedEvent]) -> None:
        """Print token breakdown by source and event type."""
        # By source
        source_tokens: dict[str, int] = {"actual": 0, "estimated": 0, "attributed": 0}
        for e in events:
            tokens = e.get_best_tokens()
            source_tokens[tokens.source.value] += tokens.total_tokens

        table = Table(title="Token Breakdown by Source", show_header=True)
        table.add_column("Source", style="cyan")
        table.add_column("Tokens", justify="right", style="green")
        table.add_column("Percentage", justify="right", style="yellow")

        total = sum(source_tokens.values())
        for source, count in source_tokens.items():
            pct = (count / total * 100) if total > 0 else 0
            table.add_row(source.capitalize(), f"{count:,}", f"{pct:.1f}%")

        table.add_row("Total", f"{total:,}", "100%")
        self.console.print(table)
        self.console.print()

        # By event type
        type_tokens: dict[str, int] = {}
        for e in events:
            tokens = e.get_best_tokens()
            if tokens.total_tokens > 0:
                type_tokens[e.event_type.value] = type_tokens.get(e.event_type.value, 0) + tokens.total_tokens

        if type_tokens:
            table = Table(title="Tokens by Event Type", show_header=True)
            table.add_column("Event Type", style="cyan")
            table.add_column("Tokens", justify="right", style="green")
            table.add_column("Percentage", justify="right", style="yellow")

            for etype, count in sorted(type_tokens.items(), key=lambda x: -x[1]):
                pct = (count / total * 100) if total > 0 else 0
                table.add_row(etype.replace("_", " ").title(), f"{count:,}", f"{pct:.1f}%")

            self.console.print(table)
            self.console.print()

    def _print_cost_breakdown(self, events: list[NormalizedEvent]) -> None:
        """Print cost breakdown."""
        total_cost = self.cost_calculator.calculate_session(events)

        table = Table(title="Cost Breakdown", show_header=True)
        table.add_column("Component", style="cyan")
        table.add_column("Cost (USD)", justify="right", style="green")

        table.add_row("Input", f"${total_cost.input_cost:.6f}")
        table.add_row("Output", f"${total_cost.output_cost:.6f}")
        table.add_row("Cache Read", f"${total_cost.cache_read_cost:.6f}")
        table.add_row("Cache Write", f"${total_cost.cache_write_cost:.6f}")
        table.add_row("[bold]Total[/bold]", f"[bold]${total_cost.total_cost:.6f}[/bold]")
        table.add_row("Billable (excl. cache write)", f"${total_cost.billable_cost:.6f}")

        self.console.print(table)
        self.console.print()

        # By model
        by_model = self.cost_calculator.calculate_by_model(events)
        if len(by_model) > 1:
            table = Table(title="Cost by Model", show_header=True)
            table.add_column("Model", style="cyan")
            table.add_column("Cost (USD)", justify="right", style="green")
            table.add_column("Percentage", justify="right", style="yellow")

            for model, cost in sorted(by_model.items(), key=lambda x: -x[1].total_cost):
                pct = (cost.total_cost / total_cost.total_cost * 100) if total_cost.total_cost > 0 else 0
                table.add_row(model, f"${cost.total_cost:.6f}", f"{pct:.1f}%")

            self.console.print(table)
            self.console.print()

    def _print_patterns(self, patterns: list[Pattern]) -> None:
        """Print detected patterns."""
        if not patterns:
            self.console.print(Panel("No patterns detected", title="Patterns", border_style="green"))
            self.console.print()
            return

        # Group by severity
        by_severity: dict[str, list[Pattern]] = {}
        for p in patterns:
            by_severity.setdefault(p.severity, []).append(p)

        severity_order = ["critical", "high", "medium", "low"]
        severity_colors = {"critical": "red", "high": "orange3", "medium": "yellow", "low": "blue"}

        for severity in severity_order:
            if severity not in by_severity:
                continue

            table = Table(title=f"Patterns ({severity.upper()})", show_header=True)
            table.add_column("Type", style="cyan")
            table.add_column("Message", style="white")
            table.add_column("Events", justify="right", style="dim")
            table.add_column("Files", justify="right", style="dim")

            for p in by_severity[severity]:
                table.add_row(
                    p.type.value.replace("_", " ").title(),
                    p.message,
                    str(len(p.event_ids)),
                    str(len(p.file_paths)),
                )

            self.console.print(table)
            self.console.print()

    def _print_recommendations(self, recommendations: list[Recommendation]) -> None:
        """Print recommendations."""
        if not recommendations:
            self.console.print(Panel("No recommendations", title="Recommendations", border_style="green"))
            self.console.print()
            return

        priority_colors = {"critical": "red", "high": "orange3", "medium": "yellow", "low": "blue"}

        for rec in recommendations:
            color = priority_colors.get(rec.priority, "white")
            title = f"[{rec.priority.upper()}] {rec.title}"

            content = Text()
            content.append(f"{rec.description}\n\n", style="white")
            content.append("Action Items:\n", style="bold")
            for item in rec.action_items:
                content.append(f"  • {item}\n", style="white")

            if rec.estimated_savings:
                content.append("\nEstimated Savings:\n", style="bold")
                for k, v in rec.estimated_savings.items():
                    content.append(f"  • {k}: {v}\n", style="green")

            if rec.agent_specific:
                content.append("\nAgent-Specific:\n", style="bold")
                for agent, items in rec.agent_specific.items():
                    content.append(f"  {agent}:\n", style="cyan")
                    for item in items:
                        content.append(f"    • {item}\n", style="white")

            panel = Panel(content, title=title, border_style=color, expand=False)
            self.console.print(panel)
            self.console.print()

    def export_json(
        self,
        events: list[NormalizedEvent],
        patterns: list[Pattern],
        recommendations: list[Recommendation],
        output_path: Path,
    ) -> None:
        """Export report as JSON."""
        data = {
            "session": {
                "event_count": len(events),
                "total_tokens": sum(e.get_token_delta() for e in events),
                "total_cost": self.cost_calculator.calculate_session(events).to_dict(),
            },
            "events": [
                {
                    "event_id": e.event_id,
                    "type": e.event_type.value,
                    "agent": e.agent,
                    "timestamp": e.timestamp.isoformat(),
                    "tokens": e.get_best_tokens().model_dump(),
                    "token_delta": e.get_token_delta(),
                    "cumulative_tokens": e.cumulative_tokens,
                }
                for e in events
            ],
            "patterns": [p.to_dict() for p in patterns],
            "recommendations": [r.to_dict() for r in recommendations],
            "generated_at": datetime.now().isoformat(),
        }

        with open(output_path, "w") as f:
            json.dump(data, f, indent=2, default=str)

        self.console.print(f"[green]Exported JSON to {output_path}[/green]")

    def export_csv(
        self,
        events: list[NormalizedEvent],
        output_path: Path,
    ) -> None:
        """Export event data as CSV."""
        fieldnames = [
            "event_id", "session_id", "agent", "event_type", "timestamp",
            "model", "token_source", "input_tokens", "output_tokens",
            "cache_read_tokens", "cache_write_tokens", "total_tokens",
            "token_delta", "cumulative_tokens", "tool_name",
        ]

        with open(output_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()

            for e in events:
                tokens = e.get_best_tokens()
                row = {
                    "event_id": e.event_id,
                    "session_id": e.session_id,
                    "agent": e.agent,
                    "event_type": e.event_type.value,
                    "timestamp": e.timestamp.isoformat(),
                    "model": e.model or "",
                    "token_source": tokens.source.value,
                    "input_tokens": tokens.input_tokens,
                    "output_tokens": tokens.output_tokens,
                    "cache_read_tokens": tokens.cache_read_tokens,
                    "cache_write_tokens": tokens.cache_write_tokens,
                    "total_tokens": tokens.total_tokens,
                    "token_delta": e.get_token_delta(),
                    "cumulative_tokens": e.cumulative_tokens or 0,
                    "tool_name": e.tool_call.name if e.tool_call else "",
                }
                writer.writerow(row)

        self.console.print(f"[green]Exported CSV to {output_path}[/green]")

    def export_markdown(
        self,
        events: list[NormalizedEvent],
        patterns: list[Pattern],
        recommendations: list[Recommendation],
        output_path: Path,
    ) -> None:
        """Export report as Markdown."""
        total_cost = self.cost_calculator.calculate_session(events)
        total_tokens = sum(e.get_token_delta() for e in events)

        lines = [
            "# TokenScope Analysis Report",
            f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"**Events:** {len(events)}",
            f"**Total Tokens:** {total_tokens:,}",
            f"**Total Cost:** ${total_cost.total_cost:.6f}",
            "",
            "## Token Breakdown",
            "| Source | Tokens | % |",
            "|--------|--------|---|",
        ]

        source_tokens: dict[str, int] = {"actual": 0, "estimated": 0, "attributed": 0}
        for e in events:
            tokens = e.get_best_tokens()
            source_tokens[tokens.source.value] += tokens.total_tokens

        for source, count in source_tokens.items():
            pct = (count / total_tokens * 100) if total_tokens > 0 else 0
            lines.append(f"| {source.capitalize()} | {count:,} | {pct:.1f}% |")

        lines.extend(["", "## Cost Breakdown", "| Component | Cost |", "|-----------|------|"])
        lines.append(f"| Input | ${total_cost.input_cost:.6f} |")
        lines.append(f"| Output | ${total_cost.output_cost:.6f} |")
        lines.append(f"| Cache Read | ${total_cost.cache_read_cost:.6f} |")
        lines.append(f"| Cache Write | ${total_cost.cache_write_cost:.6f} |")
        lines.append(f"| **Total** | **${total_cost.total_cost:.6f}** |")

        lines.extend(["", "## Patterns"])
        for p in patterns:
            lines.append(f"### {p.type.value.replace('_', ' ').title()} ({p.severity.upper()})")
            lines.append(f"{p.message}")
            if p.file_paths:
                lines.append(f"Files: {', '.join(p.file_paths)}")
            lines.append("")

        lines.extend(["", "## Recommendations"])
        for r in recommendations:
            lines.append(f"### [{r.priority.upper()}] {r.title}")
            lines.append(f"{r.description}")
            lines.append("")
            lines.append("**Action Items:**")
            for item in r.action_items:
                lines.append(f"- {item}")
            lines.append("")

        with open(output_path, "w") as f:
            f.write("\n".join(lines))

        self.console.print(f"[green]Exported Markdown to {output_path}[/green]")


def generate_report(
    events: list[NormalizedEvent],
    patterns: list[Pattern],
    recommendations: list[Recommendation],
    config: ConfigManager,
    session_id: str = "unknown",
) -> None:
    """Convenience function to generate report."""
    generator = ReportGenerator(config)
    generator.generate(events, patterns, recommendations, session_id)