# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

React + TypeScript + Vite + Tailwind CSS + Radix UI + Recharts + FastAPI (Python backend)

## Users

Primary: Individual developers and engineering teams using AI coding agents (Claude Code, Codex, Cursor, etc.) who need visibility into token consumption and costs.

Secondary: Engineering managers and team leads who need aggregate cost tracking and team-level analytics.

Situation: User runs coding agents locally, generates session logs, wants to understand token usage patterns, control costs, and optimize prompts/workflows.

Job: Analyze session logs → visualize token consumption → estimate costs → detect wasteful patterns → get actionable recommendations → export/share reports.

## Product Purpose

TokenScope is a local-first CLI application with a web dashboard that analyzes coding-agent session logs for token consumption, cost estimation, and optimization recommendations.

What it does:
- Parses session logs from multiple agents (Claude Code, Codex, Cursor, etc.) via adapter pattern
- Counts tokens from three sources (actual/estimated/attributed) without double-counting
- Calculates costs using configurable model pricing with cache-read discounts
- Detects 7 token-waste patterns (verbose output, repeated context, etc.)
- Generates 8 types of optimization recommendations with agent-specific ignore rules
- Provides rich terminal reports (JSON/CSV/Markdown) and web dashboard
- Optional SQLite history with trend analysis, session comparison, real-time monitoring

Why it exists: AI coding agents are expensive and opaque. Developers have no visibility into token burn rate, cost drivers, or optimization opportunities. TokenScope makes token economics transparent and actionable.

Success means: Developer runs `tokenscope analyze` or opens dashboard → immediately sees token breakdown, cost, and top 3 actionable recommendations → reduces token waste by 20%+ in first week.

## Positioning

The only local-first, multi-agent token analyzer with three-source token accounting (actual/estimated/attributed) that prevents double-counting, works offline with zero API keys, and provides both CLI and web dashboard from a single codebase. Competitors are either cloud-only, single-agent, or mix token sources.

## Operating Context

Workflows:
1. **Ad-hoc analysis**: `tokenscope analyze session.jsonl` → terminal report
2. **Continuous monitoring**: `tokenscope monitor watch ./logs` → real-time updates
3. **Historical review**: `tokenscope history list` / web dashboard → trends, comparisons
4. **Team sharing**: Export JSON/CSV/Markdown → share in PRs, Notion, Slack
5. **CI/CD integration**: `tokenscope analyze --format json` → pipeline gate on cost threshold

Environments: Local development machine, CI runners, containers. No cloud dependency.

Tools: Terminal (primary), web browser (dashboard), editor (config), git (session logs often in repo).

Rituals: Post-session review, weekly cost retrospective, pre-merge cost check.

## Capabilities and Constraints

Confirmed functionality:
- Parser adapters for Claude Code, Codex, Cursor (extensible registry)
- Three token sources: ACTUAL (from logs), ESTIMATED (tiktoken), ATTRIBUTED (provider API) — mutually exclusive, highest fidelity wins
- Cost calculation with pricing registry (OpenAI, Anthropic, Google, etc.), cache-read discounts
- 7 pattern detectors: verbose output, repeated context, large context, unnecessary tools, redundant calls, idle sessions, model mismatch
- 8 recommendation types with agent-specific ignore rules
- Rich terminal UI: tables, sparklines, progress, colored output
- Export: JSON, CSV, Markdown
- SQLite storage (opt-in): sessions, events, costs, trends, daily/weekly rollups
- Session comparison, trend analysis, pattern stats, recommendation stats
- Real-time file monitoring via watchdog
- Alembic migrations, retention policies
- FastAPI REST API (16 endpoints) + WebSocket for real-time updates
- React SPA dashboard: Dashboard, Sessions, Session Detail, Trends, Patterns, Recommendations, Settings
- Distribution: PyPI, Docker, Homebrew, GitHub Actions CI/CD

Technical constraints:
- Python 3.11+, no external API keys required
- Fully local-first (no telemetry, no cloud)
- Config precedence: defaults < config file < env vars < CLI overrides (dot-notation)
- Pydantic for all schemas, SQLAlchemy ORM with WAL mode
- Dynamic version from `tokenscope/__init__.py`

Terminology:
- **Session**: One coding agent run (has events, tokens, cost)
- **Event**: Single message/tool call in a session
- **TokenSource**: ACTUAL | ESTIMATED | ATTRIBUTED
- **Pattern**: Detected token-waste signature
- **Recommendation**: Actionable optimization with effort/impact scores

## Brand Commitments

Name: TokenScope (camel case, no space)
Voice: Technical, precise, developer-first, no marketing fluff
Identity: Local-first, privacy-respecting, transparent, actionable
No logo yet — uses text mark "TokenScope" with monospace accent

## Evidence on Hand

Real implementation:
- 74 passing tests (backend)
- Working CLI with all commands
- Working web dashboard (7 pages, 15+ components)
- Demo database with sample session data
- Dockerfile, Homebrew formula template, GitHub Actions workflows

Absences (must not fabricate):
- No user testimonials, case studies, or benchmarks
- No team/organization features yet (Phase 4D)
- No hosted/SaaS offering

## Product Principles

1. **Local-first, always** — No data leaves the machine unless user explicitly exports it. Zero telemetry.
2. **Three sources, never mixed** — Actual > Estimated > Attributed fidelity hierarchy prevents double-counting. This is the core technical differentiator.
3. **Actionable over exhaustive** — 3 high-impact recommendations beat 20 low-signal ones. Every pattern maps to a specific fix.
4. **CLI and web parity** — Same analysis engine, same data, two interfaces. Terminal for speed, dashboard for exploration.
5. **Extensible by default** — Adapter pattern for parsers, plugin-ready for pricing, patterns, recommendations. New agents = new adapter, not rewrite.

## Accessibility & Inclusion

WCAG 2.1 AA for web dashboard (semantic HTML, focus management, color contrast, keyboard navigation). Terminal output respects NO_COLOR, supports --no-color flag. No product-specific requirements beyond standard.