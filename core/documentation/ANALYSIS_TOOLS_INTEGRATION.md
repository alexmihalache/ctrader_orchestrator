# Analysis Tools Integration Plan

## Overview

This document reviews the analysis and progress tracking tools developed for research use cases and proposes how to integrate them into the main `ctrader_orchestrator` library.

Status (today):
- The core integrations exist in `src/ctrader_orchestrator/analysis/`, `src/ctrader_orchestrator/workflow/`, and `src/ctrader_orchestrator/tui/`, and are exposed via `python run_cli.py ...`.
- Artifact paths written as `artifacts/...` in older notes should be interpreted relative to the configured artifacts root (default `research/workspaces/research_1/artifacts/`) or replaced with `--artifacts-root`.

## Current Tools Analysis

### 1. Root Directory Analysis Scripts

#### `analyze_2025_results.py`
**Capabilities:**
- Analyzes out-of-sample test results
- Compares results to baseline (2024 vs 2025)
- Groups performance by configuration and market period
- Calculates statistics: mean, median, best, worst, std dev, positive ROI %
- Identifies top performing combinations
- Outputs summary JSON

**Data Sources:**
- Reads from JSON files in `research_log/results/`
- Expects results with: `roi`, `net_profit`, `scenario`, `config_name`, `params`

**Key Functions:**
- `parse_scenario_name()` - Extracts month/period from scenario names
- `analyze_2025_results()` - Main analysis with config/period breakdown

#### `analyze_market_conditions.py`
**Capabilities:**
- Deep analysis of market conditions and parameter performance relationships
- Creates period × parameter performance matrix
- Finds robust parameters (work well across multiple periods)
- Analyzes parameter interactions (e.g., BaseTicks × HorizonWeights)
- Generates recommendations for best configurations

**Data Sources:**
- Reads from JSON files in `research_log/results/`
- Expects results with: `roi`, `params`, `scenario`

**Key Functions:**
- `analyze_period_parameter_matrix()` - Matrix of period vs parameter performance
- `find_robust_parameters()` - Parameters that work across many periods
- `analyze_parameter_interactions()` - Parameter combination analysis

#### `analyze_sweep_results.py`
**Capabilities:**
- Comprehensive parameter sweep analysis
- Parameter performance analysis (which values correlate with better performance)
- Market period analysis (performance by month/half)
- Parameter × market condition interaction analysis
- Parameter correlation/combination analysis
- Top performing combinations identification

**Data Sources:**
- Reads from JSON files in `research_log/results/`
- Expects results with: `roi`, `params`, `scenario`, `net_profit`, `variation`

**Key Functions:**
- `analyze_parameter_performance()` - ROI by parameter value
- `analyze_market_periods()` - Performance by time period
- `analyze_parameter_market_interaction()` - Best params for best/worst periods
- `analyze_parameter_correlations()` - Parameter combination analysis
- `find_best_combinations()` - Top 20 performers

#### `monitor_sweep.py`
**Capabilities:**
- Real-time monitoring of parameter sweep progress
- Progress bar and completion statistics
- Time estimates (elapsed, remaining, avg time per job)
- Top 5 performers display
- Recent jobs display
- Log output preview

**Data Sources:**
- Scans `artifacts/jobs/` for completed jobs (checks for `report.json`)
- Reads results JSON file if available
- Monitors log file

**Key Functions:**
- `count_completed_jobs()` - Count jobs with reports
- `get_latest_results()` - Load results from JSON
- `get_recent_jobs()` - Get most recently completed jobs
- `estimate_remaining_time()` - Calculate ETA

### 2. Research Log Tools

#### `research_log/tools/portfolio_curve.py`
**Capabilities:**
- Builds portfolio equity curves from multiple job results
- Aggregates equity points across multiple markets/jobs
- Forward-fills equity between report points
- Outputs CSV and SVG chart
- Handles multiple job_ids (one per market)

**Data Sources:**
- Reads `artifacts/jobs/<job_id>/raw/report.json` for each job
- Extracts `equity.points` from report JSON

**Key Functions:**
- `_load_points()` - Load equity points from report.json
- `_all_timestamps()` - Collect all timestamps across jobs
- `_forward_fill()` - Forward-fill equity between points
- `_write_svg()` - Generate SVG chart

#### `research_log/tools/report_metrics.py`
**Capabilities:**
- Extracts key backtest metrics from `report.json`
- Provides structured JSON output of metrics
- Focuses on comparable metrics across markets

**Data Sources:**
- Reads `artifacts/jobs/<job_id>/raw/report.json`

**Output Fields:**
- `job_id`, `symbol`, `period`, `start`, `startingCapital`
- `netProfit`, `roi`, `endingEquity`, `endingBalance`
- `maxEquityDrawdownPercent`, `maxEquityDrawdownAbsolute`
- `totalTrades`, `profitFactor`, `swaps`, `commissions`

### 3. Workflow Orchestration Scripts

#### `research_log/tools/run_remaining_jobs.sh`
**Capabilities:**
- Chains sequential tasks: job_id computation → cleanup → run-job → parse-job → extract metrics
- Resume support (skips jobs with `.RUN.OK` marker)
- Error handling with retry logic (retries once on failure)
- Failure tracking to JSONL file
- Runs multiple parameter sets across multiple scenarios sequentially
- Idempotent: can be re-run safely

**Workflow Pattern:**
1. Compute deterministic `job_id` from build/params/scenario
2. Check if job already completed (`.RUN.OK` exists)
3. If not completed: delete partial artifacts, run job, retry on failure
4. Parse job results into database
5. Extract metrics to JSON file

**Key Functions:**
- `job_id_for()` - Compute job_id using library function
- `run_one()` - Execute full workflow for one job

#### `run_sweep_sequential.py`
**Capabilities:**
- Sequential parameter sweep orchestration
- Chains: params-add → run-job → check results → aggregate
- Real-time result display after each job
- Results ranking and summary
- Saves results to JSON file

**Workflow Pattern:**
1. Read parameter variations from JSONL
2. For each variation:
   - Register params (params-add)
   - Run job (run-job)
   - Extract job_id from output
   - Check results from report.json
   - Display metrics
3. Aggregate and rank all results
4. Save summary to JSON

**Key Features:**
- Extracts job_id from CLI output (handles JSON and plain text)
- Waits for files to be written
- Error handling with continuation
- Results sorting by ROI

#### `run_full_sweep_2024.py`
**Capabilities:**
- Full sweep across multiple scenarios
- Chains: scenario-add → params-add → run-job → check results
- Progress tracking (completed/total jobs)
- Top performers summary
- Aggregates results across all scenarios

**Workflow Pattern:**
1. Register all scenarios first (scenario-add)
2. Read parameter variations from JSONL
3. For each parameter variation:
   - Register params (params-add)
   - For each scenario:
     - Run job (run-job)
     - Extract job_id
     - Check results
     - Track progress
4. Aggregate all results
5. Generate top performers summary

**Key Features:**
- Pre-registers all scenarios
- Progress counter (completed/total)
- Nested loops: params × scenarios
- Comprehensive result aggregation

## Integration Strategy

### Architecture Overview

The tools should be integrated into a new `analysis` module within the main library:

```
src/ctrader_orchestrator/
  analysis/
    __init__.py
    metrics.py          # report_metrics.py → extract metrics from reports
    portfolio.py        # portfolio_curve.py → portfolio aggregation
    sweep_analysis.py   # analyze_sweep_results.py → parameter analysis
    market_analysis.py  # analyze_market_conditions.py → market/period analysis
    comparison.py       # analyze_2025_results.py → comparison analysis
    monitor.py          # monitor_sweep.py → progress monitoring
    query.py            # Database query helpers
  workflow/
    __init__.py
    runner.py           # run_remaining_jobs.sh, run_sweep_sequential.py → workflow orchestration
    sweep.py            # run_full_sweep_2024.py → multi-scenario sweep
    resume.py           # Resume logic and job completion checking
```

### Key Design Principles

1. **Use Library's Data Access Patterns**
   - Replace JSON file reads with DuckDB queries via `DuckDbStore`
   - Use `JsonFileRegistry` to resolve job metadata (strategy, params, scenario)
   - Access report.json via `ArtifactPaths` for raw report data

2. **Generalize Beyond Specific Strategies**
   - Remove hardcoded parameter names (BaseTicks, HorizonWeights, etc.)
   - Make parameter extraction configurable or metadata-driven
   - Support any strategy's parameter structure

3. **CLI Integration**
   - Add new subcommands to `cli.py`:
     - `analyze metrics --job-id <id>` - Extract metrics from report
     - `analyze portfolio --job-ids <ids> --out-csv <path> --out-svg <path>` - Portfolio curve
     - `analyze sweep --strategy-id <id> --scenario-id <id> [--params-filter ...]` - Sweep analysis
     - `analyze market --strategy-id <id> --scenario-pattern <pattern>` - Market analysis
   - `analyze compare --baseline-query <sql> --test-query <sql>` - Comparison
   - `monitor sweep --strategy-id <id> --scenario-id <id>` - Progress monitoring
   - `workflow run --strategy-id <id> --build-id <id> --params-jsonl <path> --scenarios-jsonl <path> [--sequential] [--resume]` - Workflow orchestration
   - `workflow sweep --strategy-id <id> --build-id <id> --params-jsonl <path> --scenario-dir <path> [--sequential] [--resume]` - Multi-scenario sweep

4. **Database-First Approach**
   - Primary data source: DuckDB (`runs`, `daily_metrics`, `trades`)
   - Fallback to report.json for metrics not yet in DB (e.g., equity curves)
   - Query helpers in `analysis/query.py` for common patterns

5. **Output Formats**
   - JSON for programmatic use
   - Human-readable text tables for CLI
   - CSV/SVG for portfolio curves
   - Optional: HTML reports

### Implementation Plan

#### Phase 1: Core Query Infrastructure

**File: `src/ctrader_orchestrator/analysis/query.py`**
- Helper functions to query job results from DuckDB
- Join `runs` with `daily_metrics` and `trades`
- Resolve job metadata via registry
- Extract parameters from registry

**Key Functions:**
```python
def get_job_results(store, job_ids: list[str]) -> list[dict]
def get_job_metrics(store, registry, job_id: str) -> dict
def get_sweep_results(store, registry, strategy_id: str, scenario_id: str) -> list[dict]
def get_period_stats(store, registry, scenario_pattern: str) -> dict
```

#### Phase 2: Metrics Extraction

**File: `src/ctrader_orchestrator/analysis/metrics.py`**
- Port `report_metrics.py` functionality
- Use `ArtifactPaths` to locate report.json
- Return structured dict of metrics
- Support both DB and report.json sources

#### Phase 3: Portfolio Analysis

**File: `src/ctrader_orchestrator/analysis/portfolio.py`**
- Port `portfolio_curve.py` functionality
- Use `ArtifactPaths` for report.json access
- Support CSV and SVG output
- Add CLI command integration

#### Phase 4: Sweep Analysis

**File: `src/ctrader_orchestrator/analysis/sweep_analysis.py`**
- Port `analyze_sweep_results.py` functionality
- Query from DuckDB instead of JSON files
- Generalize parameter extraction (read from registry)
- Support filtering by strategy/scenario/params

**Key Functions:**
```python
def analyze_parameter_performance(store, registry, job_ids: list[str]) -> dict
def analyze_market_periods(store, registry, job_ids: list[str]) -> dict
def analyze_parameter_interactions(store, registry, job_ids: list[str]) -> dict
def find_best_combinations(store, registry, job_ids: list[str], top_n: int) -> list[dict]
```

#### Phase 5: Market Analysis

**File: `src/ctrader_orchestrator/analysis/market_analysis.py`**
- Port `analyze_market_conditions.py` functionality
- Use scenario metadata to extract period information
- Generalize parameter analysis
- Support period pattern matching

#### Phase 6: Comparison Analysis

**File: `src/ctrader_orchestrator/analysis/comparison.py`**
- Port `analyze_2025_results.py` functionality
- Support arbitrary baseline/test comparisons
- Use SQL queries or job_id lists for grouping
- Output comparison statistics

#### Phase 7: Progress Monitoring

**File: `src/ctrader_orchestrator/analysis/monitor.py`**
- Port `monitor_sweep.py` functionality
- Query job completion from `runs` table
- Use `ArtifactPaths` to check for report.json
- Real-time progress updates

#### Phase 8: Workflow Orchestration

**File: `src/ctrader_orchestrator/workflow/runner.py`**
- Port `run_remaining_jobs.sh` and `run_sweep_sequential.py` functionality
- Sequential job execution with chaining
- Resume support (check `.RUN.OK` or query `runs` table)
- Error handling with retry logic
- Result aggregation and metrics extraction
- Use library CLI functions directly (no subprocess calls)

**Key Functions:**
```python
def run_workflow(
    strategy_id: str,
    build_id: str,
    params_list: list[dict],
    scenarios_list: list[str],
    resume: bool = True,
    continue_on_error: bool = True
) -> dict

def execute_job_workflow(
    strategy_id: str,
    build_id: str,
    params_id: str,
    scenario_id: str,
    resume: bool = True
) -> tuple[str, int, Optional[str]]  # (job_id, exit_code, error)
```

**File: `src/ctrader_orchestrator/workflow/sweep.py`**
- Port `run_full_sweep_2024.py` functionality
- Multi-scenario sweep orchestration
- Progress tracking
- Summary generation
- Use `workflow/runner.py` for job execution

**File: `src/ctrader_orchestrator/workflow/resume.py`**
- Resume logic and job completion checking
- Check if job is completed (`.RUN.OK` or `runs.status = 'ok'`)
- Skip completed jobs in workflows
- Query helpers for job status

### Data Flow

```
┌─────────────────┐
│  DuckDB Store   │ ← Primary source for aggregated results
│  (runs, daily,  │
│   trades)       │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Analysis       │ ← Query helpers, aggregation
│  Query Module   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Analysis       │ ← Specific analysis functions
│  Modules        │   (sweep, market, portfolio)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  CLI Commands   │ ← User-facing interface
│  (cli.py)       │
└─────────────────┘

Fallback path for raw report data:
┌─────────────────┐
│  ArtifactPaths  │ → report.json → Analysis modules
│  (raw reports)  │
└─────────────────┘
```

### Migration Path

1. **Keep existing scripts** during transition (mark as deprecated)
2. **Implement new library modules** with same functionality
3. **Add CLI commands** that wrap the new modules
4. **Update documentation** with new usage patterns
5. **Remove old scripts** once migration is complete

### Benefits of Integration

1. **Consistency**: All analysis uses same data access patterns
2. **Reusability**: Analysis functions can be imported and composed
3. **Maintainability**: Single source of truth for analysis logic
4. **Extensibility**: Easy to add new analysis types
5. **Performance**: Database queries are more efficient than JSON file scanning
6. **Generalization**: Works with any strategy, not just specific ones

### Example Usage (Post-Integration)

```bash
# Extract metrics for a job
ctrader-orchestrator analyze metrics --job-id abc123

# Generate portfolio curve from multiple jobs
ctrader-orchestrator analyze portfolio \
  --job-ids abc123,def456,ghi789 \
  --out-csv portfolio.csv \
  --out-svg portfolio.svg

# Analyze parameter sweep results
ctrader-orchestrator analyze sweep \
  --strategy-id <removed_strategy>_composite_v1 \
  --scenario-id scenario_jan_01_2024 \
  --output-format json

# Monitor sweep progress
ctrader-orchestrator monitor sweep \
  --strategy-id <removed_strategy>_composite_v1 \
  --scenario-id scenario_jan_01_2024

# Compare two result sets
ctrader-orchestrator analyze compare \
  --baseline-query "SELECT * FROM runs WHERE scenario_id LIKE '%2024%'" \
  --test-query "SELECT * FROM runs WHERE scenario_id LIKE '%2025%'"

# Run workflow (sequential jobs with resume support)
ctrader-orchestrator workflow run \
  --strategy-id <removed_strategy>_composite_v1 \
  --build-id abc123 \
  --params-jsonl params.jsonl \
  --scenarios-jsonl scenarios.jsonl \
  --sequential \
  --resume \
  --continue-on-error

# Run multi-scenario sweep
ctrader-orchestrator workflow sweep \
  --strategy-id <removed_strategy>_composite_v1 \
  --build-id abc123 \
  --params-jsonl params.jsonl \
  --scenario-dir scenarios/ \
  --sequential \
  --resume
```

### Open Questions

1. **Parameter Extraction**: How to generalize parameter name extraction? Options:
   - Read from `params_json` in registry (most flexible)
   - Plugin-provided parameter metadata
   - Configuration file mapping

2. **Period Parsing**: How to extract period info from scenario names? Options:
   - Standardize scenario naming convention
   - Store period metadata in scenario `metadata_json`
   - Pattern matching with configurable regex

3. **Report.json Access**: Should we store equity curves in DB? Options:
   - Add `equity_points` table to schema
   - Keep report.json as source of truth for equity
   - Hybrid: store summary, read details from report.json

4. **Output Formats**: What formats should be supported?
   - JSON (always)
   - Human-readable tables (CLI default)
   - CSV (for portfolio curves)
   - SVG (for charts)
   - HTML reports (future enhancement)
