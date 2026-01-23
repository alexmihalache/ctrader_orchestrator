# Analysis Tools Summary & Recommendations

## Executive Summary

The codebase contains **6 analysis and progress tracking tools** developed for research use cases. These tools provide valuable capabilities for:
- Parameter sweep analysis
- Market condition analysis
- Portfolio performance tracking
- Progress monitoring
- Results comparison

**Status**: The core pieces are now integrated into the main library:

- `ctrader_orchestrator.analysis` (metrics, portfolio helpers, report.json loader)
- CLI commands:
  - `python run_cli.py report-metrics --job-id <job_id>`
  - `python run_cli.py portfolio-curve --job-ids "<...>" --out-csv ... --out-svg ...`
  - `python run_cli.py analyze-rank --job-ids "<...>"`
  - the TUI/monitoring commands described in `CLI_GRAPHICAL_INTERFACES.md`

The remaining content below is kept as an inventory/reference for legacy scripts and future enhancements.

## Tools Inventory

### Root Directory Analysis Scripts (4 tools)

1. **`analyze_2025_results.py`** (208 lines)
   - Out-of-sample result analysis
   - Baseline comparison (2024 vs 2025)
   - Configuration and period grouping
   - Top performers identification

2. **`analyze_market_conditions.py`** (281 lines)
   - Period × parameter performance matrix
   - Robust parameter identification
   - Parameter interaction analysis
   - Market timing insights

3. **`analyze_sweep_results.py`** (330 lines)
   - Comprehensive parameter sweep analysis
   - Parameter value performance correlation
   - Market period analysis
   - Parameter combination analysis

4. **`monitor_sweep.py`** (160 lines)
   - Real-time sweep progress monitoring
   - Completion statistics and ETA
   - Top performers display
   - Recent jobs tracking

### Research Log Tools (2 tools)

5. **`research_log/tools/portfolio_curve.py`** (152 lines)
   - Multi-job portfolio equity curve generation
   - CSV and SVG output
   - Forward-filling between equity points

6. **`research_log/tools/report_metrics.py`** (53 lines)
   - Key metrics extraction from report.json
   - Structured JSON output
   - Cross-market comparable metrics

### Workflow Orchestration Scripts (3 tools)

7. **`research_log/tools/run_remaining_jobs.sh`** (155 lines)
   - Chains sequential tasks: job_id computation → cleanup → run-job → parse-job → extract metrics
   - Resume support (skips completed jobs)
   - Error handling with retry logic
   - Failure tracking to JSONL
   - Runs multiple parameter sets across multiple scenarios

8. **`run_sweep_sequential.py`** (166 lines)
   - Sequential parameter sweep orchestration
   - Chains: params-add → run-job → check results → aggregate
   - Real-time result display after each job
   - Results ranking and summary
   - Saves results to JSON file

9. **`run_full_sweep_2024.py`** (201 lines)
   - Full sweep across multiple scenarios
   - Chains: scenario-add → params-add → run-job → check results
   - Progress tracking (completed/total jobs)
   - Top performers summary
   - Aggregates results across all scenarios

**Total**: ~1,706 lines of analysis and orchestration code

## Key Capabilities

### 1. Parameter Analysis
- Identify best parameter values
- Analyze parameter interactions
- Find robust parameters (work across conditions)
- Parameter combination optimization

### 2. Market Analysis
- Performance by time period (month/half)
- Market condition × parameter relationships
- Best/worst period identification
- Market timing insights

### 3. Portfolio Analysis
- Multi-market portfolio aggregation
- Equity curve generation
- Performance visualization (SVG charts)

### 4. Progress Tracking
- Real-time sweep monitoring
- Completion statistics
- Time estimates
- Top performers tracking

### 5. Comparison Analysis
- Baseline vs test comparisons
- Statistical comparisons (mean, median, std dev)
- Performance breakdowns by dimension

### 6. Workflow Orchestration
- Chain multiple CLI commands sequentially
- Resume support (skip completed jobs)
- Error handling and retry logic
- Progress tracking across multiple jobs
- Result aggregation and summarization

## Current Limitations

1. **Strategy-Specific**: Hardcoded for `<removed_strategy>_composite_v1` parameters
2. **File-Based**: Reads from JSON files instead of database
3. **Standalone**: Not integrated with main library
4. **Inconsistent**: Different data access patterns
5. **Not Reusable**: Can't be imported or composed

## Integration Benefits

### For Users
- **Consistent Interface**: All analysis via CLI commands
- **Better Performance**: Database queries vs file scanning
- **Composable**: Mix and match analysis functions
- **Generalized**: Works with any strategy

### For Developers
- **Maintainable**: Single source of truth
- **Testable**: Modular functions
- **Extensible**: Easy to add new analysis types
- **Documented**: Part of main library docs

## Recommended Integration Structure

```
src/ctrader_orchestrator/
  analysis/
    __init__.py           # Public API exports
    query.py              # Database query helpers
    metrics.py            # Metrics extraction (report_metrics.py)
    portfolio.py          # Portfolio curves (portfolio_curve.py)
    sweep_analysis.py      # Parameter sweep analysis (analyze_sweep_results.py)
    market_analysis.py     # Market conditions (analyze_market_conditions.py)
    comparison.py          # Result comparison (analyze_2025_results.py)
    monitor.py             # Progress monitoring (monitor_sweep.py)
  workflow/
    __init__.py            # Public API exports
    runner.py              # Workflow orchestration (run_remaining_jobs.sh, run_sweep_sequential.py)
    sweep.py               # Sweep workflow helpers (run_full_sweep_2024.py)
    resume.py              # Resume logic and job completion checking
```

## Proposed CLI Commands

```bash
# Metrics extraction
ctrader-orchestrator analyze metrics --job-id <id>

# Portfolio analysis
ctrader-orchestrator analyze portfolio \
  --job-ids <ids> \
  --out-csv <path> \
  --out-svg <path>

# Parameter sweep analysis
ctrader-orchestrator analyze sweep \
  --strategy-id <id> \
  --scenario-id <id> \
  --format json|table

# Market condition analysis
ctrader-orchestrator analyze market \
  --strategy-id <id> \
  --scenario-pattern <pattern>

# Result comparison
ctrader-orchestrator analyze compare \
  --baseline-query <sql> \
  --test-query <sql>

# Progress monitoring
ctrader-orchestrator monitor sweep \
  --strategy-id <id> \
  --scenario-id <id>

# Workflow orchestration
ctrader-orchestrator workflow run \
  --strategy-id <id> \
  --build-id <id> \
  --params-jsonl <path> \
  --scenarios-jsonl <path> \
  --sequential \
  --resume \
  --continue-on-error

ctrader-orchestrator workflow sweep \
  --strategy-id <id> \
  --build-id <id> \
  --params-jsonl <path> \
  --scenario-dir <path> \
  --sequential \
  --resume
```

## Implementation Priority

### Phase 1: Foundation (High Priority)
1. **Query Infrastructure** (`analysis/query.py`)
   - Database query helpers
   - Job result aggregation
   - Registry integration

2. **Metrics Extraction** (`analysis/metrics.py`)
   - Port `report_metrics.py`
   - Use `ArtifactPaths` for report.json access
   - CLI command integration

### Phase 2: Core Analysis (High Priority)
3. **Portfolio Analysis** (`analysis/portfolio.py`)
   - Port `portfolio_curve.py`
   - Multi-job aggregation
   - CSV/SVG output

4. **Sweep Analysis** (`analysis/sweep_analysis.py`)
   - Port `analyze_sweep_results.py`
   - Generalize parameter extraction
   - Database-first queries

### Phase 3: Advanced Analysis (Medium Priority)
5. **Market Analysis** (`analysis/market_analysis.py`)
   - Port `analyze_market_conditions.py`
   - Period extraction from scenarios
   - Parameter × period matrix

6. **Comparison Analysis** (`analysis/comparison.py`)
   - Port `analyze_2025_results.py`
   - Flexible baseline/test grouping
   - Statistical comparisons

### Phase 4: Monitoring (Low Priority)
7. **Progress Monitoring** (`analysis/monitor.py`)
   - Port `monitor_sweep.py`
   - Real-time updates
   - Database-based progress tracking

### Phase 5: Workflow Orchestration (Medium Priority)
8. **Workflow Runner** (`workflow/runner.py`)
   - Port `run_remaining_jobs.sh` and `run_sweep_sequential.py`
   - Sequential job execution with chaining
   - Resume support and error handling
   - Result aggregation

9. **Sweep Workflow** (`workflow/sweep.py`)
   - Port `run_full_sweep_2024.py`
   - Multi-scenario sweep orchestration
   - Progress tracking
   - Summary generation

## Migration Strategy

1. **Keep existing scripts** (mark as deprecated)
2. **Implement new modules** incrementally
3. **Add CLI commands** as modules are ready
4. **Update documentation** with examples
5. **Remove old scripts** after migration complete

## Design Decisions Needed

### 1. Parameter Extraction
**Question**: How to generalize parameter name extraction?

**Options**:
- **A**: Read from `params_json` in registry (most flexible)
- **B**: Plugin-provided parameter metadata
- **C**: Configuration file mapping

**Recommendation**: Option A - Read from `params_json`. This is most flexible and requires no additional configuration.

### 2. Period Parsing
**Question**: How to extract period info from scenario names?

**Options**:
- **A**: Standardize scenario naming convention
- **B**: Store period metadata in scenario `metadata_json`
- **C**: Pattern matching with configurable regex

**Recommendation**: Option B - Store in `metadata_json`. This is most robust and doesn't rely on naming conventions.

### 3. Equity Curve Storage
**Question**: Should we store equity curves in DB?

**Options**:
- **A**: Add `equity_points` table to schema
- **B**: Keep report.json as source of truth
- **C**: Hybrid (summary in DB, details from report.json)

**Recommendation**: Option C - Hybrid approach. Store summary metrics in DB, read detailed equity points from report.json when needed. This balances performance and storage.

## Next Steps

1. **Review this document** with team
2. **Decide on design questions** (parameter extraction, period parsing, equity storage)
3. **Create implementation tickets** for each phase
4. **Start with Phase 1** (query infrastructure + metrics)
5. **Iterate and refine** based on usage

## Estimated Effort

- **Phase 1**: 2-3 days (query infrastructure + metrics)
- **Phase 2**: 3-4 days (portfolio + sweep analysis)
- **Phase 3**: 2-3 days (market + comparison)
- **Phase 4**: 1-2 days (monitoring)
- **Phase 5**: 2-3 days (workflow orchestration)

**Total**: ~10-15 days of development time
