# TokenScope - Phase 2 Completion Report

## Overview
Phase 2 implements the full analysis pipeline: token counting, cost calculation, pattern detection, recommendations, and rich terminal reporting with exports.

## Components Implemented

### 1. Token Counting Pipeline (`tokenscope/analysis/tokens/`)
**File:** `pipeline.py` - `TokenPipeline` class

**Features:**
- **Preserves actual tokens** from parsers (highest fidelity)
- **Estimates missing tokens** using tiktoken for events without actual usage data
- **Attributes tokens to files** based on tool call file reads/writes (proportional split)
- **Computes running totals** and per-event deltas for timeline analysis

**Key Methods:**
```python
def process(events: list[NormalizedEvent]) -> list[NormalizedEvent]:
    # 1. Preserve actual tokens (from parsers)
    # 2. Estimate missing tokens (tiktoken + char fallback)
    # 3. Attribute tokens to files (proportional distribution)
    # 4. Compute cumulative totals and deltas
```

**Token Source Priority (never mixed):**
1. `TokenSource.ACTUAL` - Reported by agent (usage field)
2. `TokenSource.ESTIMATED` - tiktoken estimation
3. `TokenSource.ATTRIBUTED` - Proportional split across files

### 2. Cost Calculation (`tokenscope/analysis/costs/`)
**File:** `calculator.py` - `CostCalculator` class

**Features:**
- Model-specific pricing from config (11 built-in models + custom)
- Cache read discounts (50-90% off input cost)
- Cache write cost tracking
- Grouping by model, event type, agent

**Key Methods:**
```python
def calculate(tokens: TokenBreakdown) -> CostBreakdown
def calculate_session(events: list[NormalizedEvent]) -> CostBreakdown
def calculate_by_model(events) -> dict[str, CostBreakdown]
def calculate_by_event_type(events) -> dict[str, CostBreakdown]
def calculate_by_agent(events) -> dict[str, CostBreakdown]
```

**CostBreakdown Fields:**
- `input_cost`, `output_cost`, `cache_read_cost`, `cache_write_cost`
- `total_cost`, `billable_cost` (excludes cache writes)
- Currency: USD

### 3. Pattern Detection (`tokenscope/analysis/patterns/`)
**File:** `detector.py` - `PatternDetector` class

**Detected Patterns:**
| Pattern | Type | Trigger |
|---------|------|---------|
| Token Spike | `TOKEN_SPIKE` | Event tokens > mean + N*stddev (configurable) |
| Repeated File Read | `REPEATED_FILE_READ` | File read ≥ 3 times (configurable) |
| Large Tool Output | `LARGE_TOOL_OUTPUT` | Tool output ≥ 5000 tokens (configurable) |
| Context Growth | `CONTEXT_GROWTH` | Cumulative tokens ≥ 80% of context window |
| High Token Velocity | `HIGH_TOKEN_VELOCITY` | ≥ 10000 tokens/min (configurable) |
| Cache Miss Storm | `CACHE_MISS_STORM` | High input tokens, zero cache reads |
| Idle Cost | `IDLE_COST` | > 10 events with zero token delta |

**Configuration (via `AnalysisThresholds`):**
```python
spike_std_dev: 2.0
spike_min_tokens: 1000
repeated_read_count: 3
large_output_tokens: 5000
context_growth_percent: 80.0
context_velocity_tokens_per_min: 10000
```

**Pattern Severity:** `critical`, `high`, `medium`, `low`

### 4. Recommendation Engine (`tokenscope/analysis/recommendations/`)
**File:** `engine.py` - `RecommendationEngine` class

**Recommendation Types:**
| Type | Trigger | Priority |
|------|---------|----------|
| `COMPACT_CONTEXT` | Context growth | High |
| `IGNORE_FILE` | Repeated file reads | Medium |
| `REDUCE_TOOL_OUTPUT` | Large tool outputs | Medium |
| `USE_CACHE` | Cache miss storm | High |
| `BATCH_OPERATIONS` | High token velocity | Medium |
| `SMALLER_MODEL` | High usage with expensive model | Low |
| `REMOVE_DUPLICATE_READS` | Repeated reads | Medium |
| `TRUNCATE_HISTORY` | Token spikes | Medium |

**Agent-Specific Ignore Patterns:**
```python
"claude_code": [f"Add '{file}' to .claudeignore"]
"codex": [f"Add '{file}' to .codexignore"]
"cursor": [f"Add '{file}' to .cursorignore"]
```

### 5. Rich Terminal Reporting (`tokenscope/reporting/`)
**File:** `generator.py` - `ReportGenerator` class

**Report Sections (configurable):**
- `summary` - Session overview, event counts, token totals, duration
- `tokens` - Breakdown by source (actual/estimated/attributed) and event type
- `costs` - Cost breakdown, by model, by event type, by agent
- `patterns` - Detected patterns grouped by severity with colored tables
- `recommendations` - Prioritized recommendations with action items

**Export Formats:**
| Format | Method | Output |
|--------|--------|--------|
| `table` | Rich tables | Terminal (default) |
| `json` | `export_json()` | Structured data with all details |
| `csv` | `export_csv()` | Event-level data for analysis |
| `markdown` | `export_markdown()` | Human-readable report |

**CLI Usage:**
```bash
tokenscope analyze session.jsonl                    # Table output
tokenscope analyze session.jsonl -o report.json -f json
tokenscope analyze session.jsonl -o report.csv -f csv
tokenscope analyze session.jsonl -o report.md -f markdown
tokenscope analyze session.jsonl --no-report        # Parse only
```

## Configuration Integration

All analysis thresholds and report options are configurable via:
- Config file (`~/.config/tokenscope.yaml`)
- Environment variables (`TOKENSCOPE_*`)
- CLI overrides (`--format`, `--output`, etc.)

```yaml
thresholds:
  spike_std_dev: 2.0
  spike_min_tokens: 1000
  repeated_read_count: 3
  large_output_tokens: 5000
  context_growth_percent: 80.0
  context_velocity_tokens_per_min: 10000

report:
  format: "table"
  sections: ["summary", "tokens", "costs", "patterns", "recommendations"]
  show_charts: true
  max_file_paths: 20
  color: true
```

## Test Results
```
39 passed in 1.69s
```
- All Phase 1 tests pass (config, events, tokenizers, parsers, CLI)
- New functionality covered by integration tests in CLI test suite

## Verification Commands

```bash
# Basic analysis with rich terminal output
tokenscope analyze path/to/session.jsonl

# Export to different formats
tokenscope analyze session.jsonl -o out.json -f json
tokenscope analyze session.jsonl -o out.csv -f csv
tokenscope analyze session.jsonl -o out.md -f markdown

# With patterns and recommendations (auto-detected)
tokenscope analyze session.jsonl

# Parse only (no analysis)
tokenscope analyze session.jsonl --no-report
```

## Example Output

### Session Summary
```
┏━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Metric       ┃ Value                                                ┃
┡━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ Total Events │ 12                                                   │
│ Total Tokens │ 12,639                                               │
│   Actual     │ 0                                                    │
│   Estimated  │ 12,639                                               │
│ Duration     │ 0.1 min                                              │
│ Velocity     │ 108,334 tokens/min                                   │
└──────────────┴──────────────────────────────────────────────────────┘
```

### Patterns Detected
```
                               Patterns (HIGH)
┏━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Type                ┃ Message                                      ┃
┡━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ High Token Velocity ┃ High token velocity: 108334 tokens/min       │
└─────────────────────┴──────────────────────────────────────────────┘

                               Patterns (MEDIUM)
┏━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Type               ┃ Message                                      ┃
┡━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ Repeated File Read ┃ File read 5 times: /home/user/large_file.py │
└────────────────────┴──────────────────────────────────────────────┘
```

### Recommendations
```
╭──────────── [MEDIUM] Add /home/user/large_file.py to ignore list ────────────╮
│ File read 5 times. Consider adding to agent's ignore patterns to prevent     │
│ re-reading.                                                                  │
│                                                                              │
│ Action Items:                                                                │
│   • Add /home/user/large_file.py to ignore patterns                          │
│   • Cache file content locally if static                                     │
│                                                                              │
│ Agent-Specific:                                                              │
│   claude_code:                                                               │
│     • Add '/home/user/large_file.py' to .claudeignore                        │
│   codex:                                                                     │
│     • Add '/home/user/large_file.py' to .codexignore                         │
│   cursor:                                                                    │
│     • Add '/home/user/large_file.py' to .cursorignore                        │
╰──────────────────────────────────────────────────────────────────────────────╯
```

## Architecture Decisions

| Decision | Rationale |
|----------|-----------|
| Separate token sources (actual/estimated/attributed) | Transparency, no double-counting |
| Pipeline stages (actual → estimated → attributed) | Clear separation of concerns |
| Cost calculation per-event then aggregated | Accurate per-model pricing |
| Pattern thresholds configurable | Adapt to different project sizes |
| Agent-specific ignore patterns | Respect each tool's config format |
| Rich tables for terminal output | Readable, no external deps |
| Multiple export formats | Integration with other tools |

## Known Limitations (Phase 2)
- SQLite storage not yet implemented (Phase 3)
- Session comparison (`compare` command) not yet implemented
- Historical trend analysis not yet implemented
- Real-time monitoring not yet implemented

## Ready for Phase 3
The analysis pipeline is complete and functional. Phase 3 will add:
1. SQLite storage for session history
2. Session comparison command
3. Historical trend analysis
4. Real-time monitoring hooks