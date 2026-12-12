# TokenScope

Analyze coding-agent session logs for token consumption, cost estimation, and optimization recommendations.

**Local-first • No API keys required • Extensible adapter architecture**

---

## Features

- **Multi-agent support**: Parse Claude Code, OpenAI Codex CLI, and Cursor session logs
- **Token analysis**: Actual, estimated, and attributed tokens (never mixed to prevent double-counting)
- **Cost calculation**: Model-aware pricing with cache read discounts
- **Pattern detection**: 7 patterns including token spikes, repeated reads, large outputs, context growth
- **Recommendations**: 8 optimization suggestions with agent-specific filtering
- **Rich terminal UI**: Tables, charts, and progress indicators
- **SQLite history**: Persistent storage with session comparison and trend analysis
- **Real-time monitoring**: Watchdog-based file watching with auto-analysis
- **Exports**: JSON, CSV, Markdown formats

---

## Installation

### pip (recommended)
```bash
pip install tokenscope
```

### Docker
```bash
docker run --rm -v ~/.claude:/data tokenscope/tokenscope analyze /data/sessions/session.jsonl
```

### Homebrew
```bash
brew install tokenscope/tap/tokenscope
```

### From source
```bash
git clone https://github.com/tokenscope/tokenscope
cd tokenscope
pip install -e .
```

---

## Quick Start

```bash
# Analyze a session file
tokenscope analyze session.jsonl

# Save to history database
tokenscope analyze session.jsonl --storage

# Compare two sessions
tokenscope compare compare session1.jsonl session2.jsonl --storage

# View historical trends
tokenscope compare trends --chart

# List saved sessions
tokenscope history list

# Real-time monitoring
tokenscope monitor watch
```

---

## Supported Agents

| Agent | Format | Auto-detect |
|-------|--------|-------------|
| **Claude Code** | JSONL | ✅ |
| **OpenAI Codex CLI** | JSONL | ✅ |
| **Cursor** | JSONL | ✅ |

Add custom agents via the parser adapter protocol.

---

## Configuration

Config precedence: defaults < `~/.config/tokenscope/config.yaml` < env vars < CLI flags

```yaml
# ~/.config/tokenscope/config.yaml
storage:
  enabled: true
  path: "~/.local/share/tokenscope/history.db"
  max_sessions: 1000

pricing:
  # Override model pricing (per 1M tokens)
  gpt-4o:
    input: 5.00
    output: 15.00
    cache_read: 0.50

thresholds:
  spike_std_dev: 2.0
  repeated_read_count: 3
  large_output_chars: 10000
```

Environment variables use dot notation: `TOKENSCOPE_STORAGE__ENABLED=true`

---

## Commands

| Command | Description |
|---------|-------------|
| `analyze` | Parse session, calculate tokens/costs, detect patterns, generate recommendations |
| `compare compare` | Side-by-side session diff |
| `compare trends` | Historical trends with ASCII chart |
| `history list` | List all saved sessions |
| `history show` | Show session details (events, patterns, recommendations, costs) |
| `history stats` | Aggregate statistics |
| `history export` | Export session from database |
| `export` | Export analysis results (JSON/CSV/Markdown) |
| `monitor watch` | Watch directories for new/modified sessions |
| `monitor tail` | Follow session file in real-time |
| `config show` | Display effective configuration |
| `config init` | Create default config file |

---

## Output Formats

```bash
# Terminal table (default)
tokenscope analyze session.jsonl

# JSON for scripting
tokenscope analyze session.jsonl --format json --output result.json

# CSV for spreadsheets
tokenscope analyze session.jsonl --format csv --output result.csv

# Markdown for reports
tokenscope analyze session.jsonl --format markdown --output result.md
```

---

## Architecture

```
tokenscope/
├── core/           # Normalized event schema, exceptions
├── config/         # Configuration management (Pydantic)
├── parsers/        # Adapter pattern: base + claude_code, codex, cursor
├── analysis/
│   ├── tokens/     # Token enrichment pipeline
│   ├── costs/      # Cost calculator + pricing registry
│   ├── patterns/   # 7 pattern detectors
│   ├── recommendations/  # 8 recommendation types
│   └── trends/     # Time-series trend analysis
├── storage/        # SQLAlchemy models, repository, database
├── reporting/      # Rich terminal output + exports
├── monitoring/     # Watchdog file watcher + auto-analysis
└── cli/            # Typer commands
```

---

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Lint
ruff check .
ruff format .

# Type check
mypy tokenscope

# Build package
python -m build
```

---

## License

MIT License - see [LICENSE](LICENSE) for details.

---

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make changes with tests
4. Run `pytest && ruff check . && mypy tokenscope`
5. Submit a PR

---

## Links

- **Issues**: https://github.com/tokenscope/tokenscope/issues
- **Discussions**: https://github.com/tokenscope/tokenscope/discussions
- **Changelog**: https://github.com/tokenscope/tokenscope/releases