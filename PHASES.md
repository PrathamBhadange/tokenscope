# TokenScope - Phase Overview

## Phase Summary

| Phase | Status | Description |
|-------|--------|-------------|
| **Phase 1** | ✅ **Complete** | Project scaffold, core schema, config, parser adapters |
| **Phase 2** | ✅ **Complete** | Token pipeline, cost calculation, pattern detection, recommendations, reporting |
| **Phase 3** | ✅ **Complete** | SQLite storage, session comparison, trend analysis, history management, monitoring |
| **Phase 4A** | ✅ **Complete** | Hardening: Alembic migrations, retention policy, daily/weekly rollups, auto-analysis |
| **Phase 4B** | ✅ **Complete** | Distribution: PyPI, Docker, Homebrew, CI/CD |
| **Phase 4C** | ✅ **Complete** | Web Dashboard: FastAPI + React |
| **Phase 4D** | ⏳ **Planned** | Team/Enterprise: PostgreSQL, multi-user, workspaces |
| **Phase 4E** | ⏳ **Planned** | Extensibility: Plugin system, custom analyzers |
| **Phase 4F** | ⏳ **Planned** | Intelligence: Anomaly detection, forecasting |

---

## Phase 1 - Foundation ✅ COMPLETE

**Goal**: Core architecture and parser adapters

### Deliverables
- [x] Project structure with `pyproject.toml`, `src/tokenscope/`
- [x] Normalized event schema (`core/events.py`) - single source of truth
- [x] Three token sources: `ACTUAL`, `ESTIMATED`, `ATTRIBUTED` (never mixed)
- [x] Config system with precedence: defaults < file < env < CLI
- [x] Parser adapter protocol + registry with auto-detection
- [x] **3 working parsers**: Claude Code, OpenAI Codex CLI, Cursor
- [x] Token estimation utilities (tiktoken + char fallback)
- [x] Basic CLI: `analyze`, `config`, `report` commands
- [x] 39 passing tests

### Key Files
```
tokenscope/core/events.py           # NormalizedEvent, TokenBreakdown, TokenSource
tokenscope/config/schema.py         # Pydantic config models
tokenscope/config/manager.py        # ConfigManager with precedence
tokenscope/parsers/registry.py      # ParserRegistry
tokenscope/parsers/claude_code/     # Claude Code JSONL parser
tokenscope/parsers/codex/           # Codex CLI parser
tokenscope/parsers/cursor/          # Cursor parser
tokenscope/utils/tokenizers.py      # tiktoken wrapper
```

---

## Phase 2 - Analysis Engine ✅ COMPLETE

**Goal**: Token counting, cost calculation, pattern detection, recommendations

### Deliverables
- [x] Token enrichment pipeline (`analysis/tokens/pipeline.py`)
- [x] Cost calculator with pricing registry (`analysis/costs/calculator.py`)
- [x] 7 pattern types detected (`analysis/patterns/detector.py`):
  - Token spike
  - Repeated file read
  - Large tool output
  - Context growth
  - High token velocity
  - Cache miss storm
  - Idle cost
- [x] 8 recommendation types (`analysis/recommendations/engine.py`):
  - Compact context
  - Ignore file
  - Reduce tool output
  - Use cache
  - Batch operations
  - Smaller model
  - Remove duplicate reads
  - Truncate history
- [x] Rich terminal reporting with exports (JSON/CSV/Markdown)
- [x] Agent-specific recommendation filtering

### Key Files
```
tokenscope/analysis/tokens/pipeline.py      # TokenPipeline, enrich_session_tokens
tokenscope/analysis/costs/calculator.py     # CostCalculator, pricing registry
tokenscope/analysis/patterns/detector.py    # PatternDetector, 7 pattern types
tokenscope/analysis/recommendations/engine.py # RecommendationEngine, 8 types
tokenscope/reporting/generator.py           # ReportGenerator, exports
```

---

## Phase 3 - Persistence & History ✅ COMPLETE

**Goal**: SQLite storage, session comparison, trends, history management, monitoring

### Deliverables
- [x] **4 SQLAlchemy models** (`storage/models.py`):
  - `SessionModel` - session metadata, aggregated metrics
  - `EventModel` - individual normalized events
  - `CostBreakdownModel` - costs by model/event_type/agent
  - `TrendSnapshotModel` - hourly time-series snapshots
- [x] Database manager with WAL mode (`storage/database.py`)
- [x] Repository with CRUD + queries (`storage/repository.py`)
- [x] **CLI Commands**:
  - `compare compare <a> <b>` - side-by-side session diff
  - `compare trends` - historical trends with ASCII chart
  - `history list/show/stats/clear/export` - session management
  - `export export <id> --storage` - export from DB
  - `monitor watch` - watchdog-based file monitoring
  - `monitor tail` - tail -f style session following
- [x] Trend analyzer with growth rates, peaks, agent/model breakdown

### Key Files
```
tokenscope/storage/models.py              # 4 ORM models
tokenscope/storage/database.py            # DatabaseManager, WAL mode
tokenscope/storage/repository.py          # SessionRepository
tokenscope/cli/commands/compare.py        # Compare + trends commands
tokenscope/cli/commands/history.py        # History management
tokenscope/cli/commands/export.py         # Export from storage
tokenscope/cli/commands/monitor.py        # Real-time monitoring
tokenscope/analysis/trends/analyzer.py    # TrendAnalyzer
tokenscope/monitoring/watcher.py          # SessionWatcher, auto-analysis
```

---

## Phase 4A - Hardening ✅ COMPLETE

**Goal**: Production readiness - migrations, retention, rollups, auto-analysis

### Deliverables
- [x] **Alembic migrations** (`migrations/`):
  - `3e0a3d6b0914_initial.py` - 4 core tables + indexes
  - `a72e5825c098_add_daily_weekly_trend_rollups.py` - daily/weekly tables
- [x] **Retention policy enforcement**:
  - Reads `storage.max_sessions` from config (default: 1000)
  - Deletes oldest sessions on `save_session()` when limit exceeded
- [x] **Daily/Weekly trend rollups**:
  - `TrendSnapshotDailyModel` - daily buckets (midnight boundary)
  - `TrendSnapshotWeeklyModel` - weekly buckets (Monday start)
  - Auto-created alongside hourly snapshots
- [x] **Auto-analysis on file change**:
  - `SessionFileHandler.on_created()` calls `on_modified()`
  - Debounced (default 1s) for both created/modified events
  - Uses correct pipeline: `enrich_session_tokens()`, `CostCalculator`, `registry.parse_file()`
- [x] **Database isolation for tests**:
  - `create_database_manager()` for per-test DBs
  - `reset_database_manager()` for cleanup
  - All CLI commands use config's storage path
- [x] **74 tests passing** (added 35 new tests)

### Key Files
```
migrations/versions/3e0a3d6b0914_initial.py
migrations/versions/a72e5825c098_add_daily_weekly_trend_rollups.py
tokenscope/storage/models.py              # + Daily/Weekly models
tokenscope/storage/repository.py          # + _enforce_retention(), daily/weekly rollups
tokenscope/storage/database.py            # + create_database_manager()
tokenscope/monitoring/watcher.py          # Fixed SessionFileHandler, correct imports
tests/test_storage.py                     # 15 storage tests
tests/test_compare.py                     # 14 compare/history/export tests
tests/test_monitor.py                     # 9 monitor tests
```

---

## Phase 4B - Distribution ⏳ PLANNED

**Goal**: Make TokenScope installable and distributable

### Tasks
- [ ] **PyPI Publishing**:
  - Update `pyproject.toml` with metadata, entry points
  - `python -m build` → `twine upload dist/*`
  - Version bump automation
- [ ] **Docker Image**:
  - `Dockerfile` with minimal base (python:3.11-slim)
  - Multi-stage build for small image
  - Publish to GHCR/Docker Hub
- [ ] **Homebrew Formula**:
  - Formula template in `Formula/tokenscope.rb`
  - Submit to homebrew-core or custom tap
- [ ] **GitHub Actions CI/CD**:
  - `.github/workflows/test.yml` - run tests on PR/push
  - `.github/workflows/release.yml` - build + publish on tag
  - Matrix: Python 3.11, 3.12, 3.13
- [ ] **Binary Releases** (optional):
  - PyInstaller for standalone executables
  - GitHub Releases with assets

### Estimated Effort: 1 week

---

## Phase 4C - Web Dashboard ⏳ PLANNED

**Goal**: Visual interface for teams and stakeholders

### Components
| Component | Tech | Effort |
|-----------|------|--------|
| REST API | FastAPI | 3 days |
| Auth (optional) | JWT/OAuth | 2 days |
| React Dashboard | Vite + React + Recharts | 5 days |
| Real-time Updates | WebSocket/SSE | 2 days |
| Session Viewer | Timeline + event detail | 3 days |
| Cost Trends & Alerts UI | Charts + notifications | 3 days |

### Features
- Session list with filters (date, agent, model)
- Session detail: token timeline, cost breakdown, patterns, recommendations
- Historical trends: daily/weekly charts with growth rates
- Alert configuration: cost thresholds, anomaly notifications
- Team workspace overview (prep for Phase 4D)

### Estimated Effort: 2-3 weeks

---

## Phase 4D - Team & Enterprise ⏳ PLANNED

**Goal**: Multi-user, shared infrastructure

### Tasks
- [ ] **PostgreSQL Backend**: Swap SQLAlchemy dialect, connection pooling
- [ ] **Multi-user Sessions**: User ownership, shared/private sessions
- [ ] **Team Workspaces**: Named workspaces, invite members
- [ ] **Shared Pricing Config**: Team-level model pricing overrides
- [ ] **Audit Logging**: Session access, config changes, exports
- [ ] **Role-based Access**: Admin, analyst, viewer roles

### Estimated Effort: 2-3 weeks

---

## Phase 4E - Extensibility ⏳ PLANNED

**Goal**: Plugin system for custom analysis

### Tasks
- [ ] **Plugin Entry Points**: `tokenscope.analyzers`, `tokenscope.exporters`
- [ ] **Custom Pattern Detectors**: Register new `PatternType` + detector class
- [ ] **Custom Recommendation Engines**: Register new `RecommendationType` + generator
- [ ] **Export Format Plugins**: Custom output formats (HTML, PDF, etc.)
- [ ] **Webhook Notifications**: POST to URL on threshold breach
- [ ] **Plugin SDK**: Documentation, examples, validation

### Estimated Effort: 1-2 weeks

---

## Phase 4F - Intelligence ⏳ PLANNED

**Goal**: Advanced analytics and forecasting

### Features
- [ ] **Anomaly Detection**: Statistical (z-score, IQR) + ML (Isolation Forest)
- [ ] **Cost Forecasting**: Time-series prediction (Prophet, ARIMA)
- [ ] **Optimization Impact Simulation**: "What if" scenarios for recommendations
- [ ] **Cross-Session Pattern Mining**: Frequent sequences, correlated events
- [ ] **Natural Language Queries**: "Show me sessions with >$10 cost last week"

### Estimated Effort: Ongoing

---

## Dependency Graph

```
Phase 1 ──► Phase 2 ──► Phase 3 ──► Phase 4A ──► Phase 4B
                                                        │
                                                        ├──► Phase 4C ──► Phase 4D
                                                        │
                                                        ├──► Phase 4E
                                                        │
                                                        └──► Phase 4F
```

---

## Current Status (2026-12-09)

| Category | Status |
|----------|--------|
| **Core CLI** | ✅ Production-ready |
| **Parser Coverage** | ✅ 3 agents (Claude Code, Codex, Cursor) |
| **Analysis Depth** | ✅ Tokens, costs, patterns, recommendations |
| **Persistence** | ✅ SQLite + Alembic migrations |
| **History/Comparison** | ✅ Full CRUD + trends |
| **Monitoring** | ✅ Watchdog + auto-analysis |
| **Tests** | ✅ 74 passing |
| **Distribution** | ⏳ Not started |
| **Web UI** | ⏳ Not started |
| **Multi-user** | ⏳ Not started |

---

## Next Recommended Steps

1. **Immediate** (this week): Phase 4B - Distribution (PyPI + Docker + CI)
2. **Short-term** (2-3 weeks): Phase 4C - Web Dashboard for team visibility
3. **Medium-term** (2-3 weeks): Phase 4D - PostgreSQL + multi-user
4. **Long-term**: Phase 4E/4F - Extensibility + Intelligence

The CLI is fully functional for local-first, single-user token analysis. Distribution (4B) will make it easily installable. Dashboard (4C) enables team adoption.