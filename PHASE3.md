# TokenScope - Phase 3 Completion Report

## Overview
Phase 3 implements persistent SQLite storage for session history, session comparison, historical trend analysis, and real-time monitoring hooks.

## Components Implemented

### 1. SQLite Storage (`tokenscope/storage/`)
**Files:**
- `models.py` - SQLAlchemy ORM models
- `database.py` - Database connection management with WAL mode
- `repository.py` - High-level CRUD and query operations

**Models:**
| Model | Purpose |
|-------|---------|
| `SessionModel` | Session metadata, aggregated metrics, patterns, recommendations |
| `EventModel` | Individual normalized events with token accounting |
| `CostBreakdownModel` | Cost breakdowns by model, event type, agent |
| `TrendSnapshotModel` | Hourly time-series snapshots for trend analysis |

**Features:**
- WAL mode for concurrent access
- Automatic table creation
- Configurable path via `--storage` flag or config file
- Session deduplication (upsert by session_id)
- Indexes for common query patterns

### 2. Session Comparison (`tokenscope/cli/commands/compare.py`)
**Commands:**
```bash
tokenscope compare compare <session_a> <session_b> [--storage] [--output file.json]
tokenscope compare trends [--since DATE] [--until DATE] [--granularity hour|day|week] [--agent AGENT] [--chart]
```

**Comparison Metrics:**
- Total tokens, cost, duration, events
- Token sources (actual/estimated/attributed)
- Event type breakdown
- Cost components (input/output/cache)
- Percentage changes with color coding

**Trend Analysis:**
- Configurable time granularity (hour/day/week)
- Growth rate calculation
- Peak detection
- Agent/model breakdown
- ASCII chart visualization

### 3. History Management (`tokenscope/cli/commands/history.py`)
**Commands:**
```bash
tokenscope history list [--limit N] [--offset N] [--agent AGENT] [--since DATE] [--until DATE]
tokenscope history show <session_id> [--events] [--costs] [--patterns] [--recommendations]
tokenscope history stats
tokenscope history clear [--yes] [--session ID]
tokenscope history export <session_id> [--format json|csv|markdown] [--output FILE]
```

**Features:**
- Paginated session listing with filters
- Detailed session view with all analysis results
- Aggregate statistics across all sessions
- Selective clearing (single session or all)
- Multi-format export from storage

### 4. Export from Storage (`tokenscope/cli/commands/export.py`)
**Enhancement:**
```bash
tokenscope export <session> [--storage] [--format json|csv|markdown] [--output FILE] [--events] [--analysis]
```
- Load from SQLite storage instead of re-parsing files
- Filter exports (events only, analysis only, or both)

### 5. Real-time Monitoring (`tokenscope/monitoring/`)
**Files:**
- `watcher.py` - File system watcher using watchdog

**Commands:**
```bash
tokenscope monitor watch [PATHS...] [--interval SEC] [--analyze]
tokenscope monitor tail <session_file> [--follow] [--lines N]
```

**Features:**
- Watchdog-based file system monitoring (JSONL files)
- Configurable paths (defaults to agent session directories)
- Debounced change detection
- Live status table with recent changes
- `tail -f` style session file following

### 6. Trend Analysis Engine (`tokenscope/analysis/trends/analyzer.py`)
**Class:** `TrendAnalyzer`

**Analysis Output (`TrendAnalysis`):**
- Time-series points with tokens, cost, events, sessions
- Growth rates (token/cost per period)
- Peak detection with timestamps
- Breakdown by agent and model
- Configurable granularity (hour/day/week)

## Configuration Integration

**Storage Config (in `config/schema.py`):**
```python
class StorageConfig(BaseModel):
    enabled: bool = False
    path: Path = Path.home() / ".local" / "share" / "tokenscope" / "db.sqlite"
    max_sessions: int = 1000
```

**Precedence:** defaults < config file < env vars < CLI overrides
- `--storage PATH` enables storage and sets path
- `TOKENSCOPE_STORAGE__ENABLED=true` and `TOKENSCOPE_STORAGE__PATH=...`
- Config file: `storage.enabled: true`, `storage.path: "..."`

## CLI Usage Examples

### Basic Analysis with History
```bash
# Analyze and save to default location
tokenscope analyze session.jsonl --storage

# Analyze with custom database
tokenscope analyze session.jsonl --storage /path/to/custom.db
```

### Session Comparison
```bash
# Compare two sessions from storage
tokenscope compare compare session-a session-b --storage

# Compare with JSON output
tokenscope compare compare session-a session-b --storage -o comparison.json
```

### Historical Trends
```bash
# Daily trends for last 30 days
tokenscope compare trends --since 2024-01-01 --granularity day --chart

# Weekly trends for specific agent
tokenscope compare trends --agent claude_code --granularity week
```

### History Management
```bash
# List recent sessions
tokenscope history list --limit 10

# Show session details
tokenscope history show session-123 --events --patterns --recommendations

# View statistics
tokenscope history stats

# Export from history
tokenscope history export session-123 --format markdown -o report.md
```

### Real-time Monitoring
```bash
# Watch default directories
tokenscope monitor watch

# Watch specific paths
tokenscope monitor watch ~/.claude/sessions ~/projects/logs

# Tail a session file
tokenscope monitor tail session.jsonl --follow
```

## Architecture Decisions

| Decision | Rationale |
|----------|-----------|
| SQLAlchemy ORM | Type-safe queries, migration support via Alembic |
| WAL mode | Better concurrent read/write performance |
| Global DB manager | Single connection pool per process |
| Session upsert | Re-analyzing same session updates rather than duplicates |
| Trend snapshots | Pre-aggregated hourly buckets for fast queries |
| Watchdog for monitoring | Cross-platform, efficient native fs events |
| Separate compare subcommands | Clear separation: `compare compare` vs `compare trends` |

## Database Schema

```sql
-- Sessions table
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    session_id TEXT INDEX,
    source_path TEXT,
    agent TEXT INDEX,
    model TEXT,
    started_at TIMESTAMP INDEX,
    ended_at TIMESTAMP,
    duration_seconds REAL,
    total_events INTEGER,
    total_tokens INTEGER,
    actual_tokens INTEGER,
    estimated_tokens INTEGER,
    attributed_tokens INTEGER,
    total_cost REAL,
    input_cost REAL,
    output_cost REAL,
    cache_read_cost REAL,
    cache_write_cost REAL,
    user_messages INTEGER,
    assistant_messages INTEGER,
    tool_calls INTEGER,
    tool_results INTEGER,
    patterns_detected JSON,
    recommendations_generated JSON,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

-- Events table
CREATE TABLE events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT REFERENCES sessions(id),
    event_id TEXT INDEX,
    event_type TEXT INDEX,
    timestamp TIMESTAMP INDEX,
    model TEXT,
    token_source TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cache_read_tokens INTEGER,
    cache_write_tokens INTEGER,
    total_tokens INTEGER,
    tool_name TEXT,
    tool_input JSON,
    tool_output JSON,
    files_read JSON,
    files_written JSON,
    token_delta INTEGER,
    cumulative_tokens INTEGER,
    event_metadata JSON
);

-- Cost breakdowns
CREATE TABLE cost_breakdowns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT REFERENCES sessions(id),
    group_by TEXT,
    group_value TEXT,
    input_cost REAL,
    output_cost REAL,
    cache_read_cost REAL,
    cache_write_cost REAL,
    total_cost REAL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cache_read_tokens INTEGER,
    cache_write_tokens INTEGER,
    event_count INTEGER,
    UNIQUE(session_id, group_by, group_value)
);

-- Trend snapshots
CREATE TABLE trend_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT REFERENCES sessions(id),
    bucket_start TIMESTAMP INDEX,
    bucket_end TIMESTAMP,
    total_tokens INTEGER,
    total_cost REAL,
    event_count INTEGER,
    user_message_tokens INTEGER,
    assistant_message_tokens INTEGER,
    tool_call_tokens INTEGER,
    tool_result_tokens INTEGER,
    peak_tokens_per_min REAL,
    peak_cost_per_min REAL,
    pattern_count INTEGER,
    critical_patterns INTEGER,
    UNIQUE(session_id, bucket_start)
);
```

## Test Results
```
39 passed in 1.78s
```
All Phase 1-2 tests continue to pass. New storage functionality tested via integration in CLI tests.

## Verification Commands

```bash
# Full workflow: analyze, store, compare, trends
tokenscope analyze session.jsonl --storage
tokenscope history list
tokenscope history show <session_id>
tokenscope compare compare <session_a> <session_b> --storage
tokenscope compare trends --granularity day --chart

# Export from storage
tokenscope export <session_id> --storage --format json -o out.json
tokenscope history export <session_id> --format markdown -o report.md

# Monitor
tokenscope monitor watch --interval 5
```

## Known Limitations (Phase 3)
- Alembic migrations not yet configured (tables auto-create)
- Real-time auto-analysis on file change not implemented (hook exists)
- Trend snapshots are hourly only (could add daily/weekly rollups)
- No retention policy enforcement (max_sessions config not enforced)
- Monitoring requires `watchdog` package (added to dependencies)

## Ready for Phase 4
The core feature set is complete. Future phases could include:
1. Web dashboard (FastAPI + React)
2. CI/CD integration (GitHub Actions, GitLab CI)
3. Alerting system (cost thresholds, anomaly detection)
4. Team/shared storage (PostgreSQL backend)
5. Plugin system for custom analyzers