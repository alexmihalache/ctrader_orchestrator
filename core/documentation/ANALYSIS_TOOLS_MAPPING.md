# Analysis Tools Mapping Reference

Quick reference for mapping existing tools to proposed library modules.

## Tool → Module Mapping

| Existing Tool | Proposed Module | Primary Function | Data Source |
|-------------|----------------|-----------------|-------------|
| `analyze_2025_results.py` | `analysis/comparison.py` | Compare result sets, baseline vs test | DuckDB + Registry |
| `analyze_market_conditions.py` | `analysis/market_analysis.py` | Period × parameter analysis, robust params | DuckDB + Registry |
| `analyze_sweep_results.py` | `analysis/sweep_analysis.py` | Parameter sweep analysis, correlations | DuckDB + Registry |
| `monitor_sweep.py` | `analysis/monitor.py` | Real-time progress monitoring | DuckDB + ArtifactPaths |
| `research_log/tools/portfolio_curve.py` | `analysis/portfolio.py` | Portfolio equity curve generation | ArtifactPaths (report.json) |
| `research_log/tools/report_metrics.py` | `analysis/metrics.py` | Extract metrics from report.json | ArtifactPaths (report.json) |
| `research_log/tools/run_remaining_jobs.sh` | `workflow/runner.py` | Sequential job workflow orchestration | Registry + Store + ArtifactPaths |
| `run_sweep_sequential.py` | `workflow/runner.py` | Sequential sweep workflow | Registry + Store + ArtifactPaths |
| `run_full_sweep_2024.py` | `workflow/sweep.py` | Multi-scenario sweep orchestration | Registry + Store + ArtifactPaths |

## Function Mapping

### analyze_2025_results.py → analysis/comparison.py

| Old Function | New Function | Notes |
|-------------|--------------|-------|
| `parse_scenario_name()` | `_parse_scenario_metadata()` | Use scenario.metadata_json instead |
| `analyze_2025_results()` | `compare_result_sets()` | Generalize beyond 2024/2025 |
| - | `group_by_config()` | Extract from analyze_2025_results() |
| - | `group_by_period()` | Extract from analyze_2025_results() |
| - | `calculate_statistics()` | Extract common stats calculation |

### analyze_market_conditions.py → analysis/market_analysis.py

| Old Function | New Function | Notes |
|-------------|--------------|-------|
| `analyze_period_parameter_matrix()` | `analyze_period_parameter_matrix()` | Query from DB instead of JSON |
| `find_robust_parameters()` | `find_robust_parameters()` | Generalize parameter extraction |
| `analyze_parameter_interactions()` | `analyze_parameter_interactions()` | Use registry params_json |
| `parse_scenario_name()` | `_extract_period_from_scenario()` | Use scenario.metadata_json |

### analyze_sweep_results.py → analysis/sweep_analysis.py

| Old Function | New Function | Notes |
|-------------|--------------|-------|
| `analyze_parameter_performance()` | `analyze_parameter_performance()` | Query from DB |
| `analyze_market_periods()` | `analyze_market_periods()` | Use scenario metadata |
| `analyze_parameter_market_interaction()` | `analyze_parameter_market_interaction()` | Generalize params |
| `analyze_parameter_correlations()` | `analyze_parameter_correlations()` | Query from DB |
| `find_best_combinations()` | `find_best_combinations()` | Use registry for params |
| `parse_scenario_name()` | `_extract_period_from_scenario()` | Use scenario.metadata_json |

### monitor_sweep.py → analysis/monitor.py

| Old Function | New Function | Notes |
|-------------|--------------|-------|
| `count_completed_jobs()` | `count_completed_jobs()` | Query `runs` table |
| `get_latest_results()` | `get_latest_results()` | Query from DB |
| `get_recent_jobs()` | `get_recent_jobs()` | Query `runs` table |
| `estimate_remaining_time()` | `estimate_remaining_time()` | Use run timestamps |

### portfolio_curve.py → analysis/portfolio.py

| Old Function | New Function | Notes |
|-------------|--------------|-------|
| `_load_points()` | `load_equity_points()` | Use ArtifactPaths |
| `_all_timestamps()` | `collect_all_timestamps()` | Keep logic same |
| `_forward_fill()` | `forward_fill_equity()` | Keep logic same |
| `_write_svg()` | `write_svg_chart()` | Keep logic same |
| `main()` | `generate_portfolio_curve()` | CLI wrapper in cli.py |

### report_metrics.py → analysis/metrics.py

| Old Function | New Function | Notes |
|-------------|--------------|-------|
| `main()` | `extract_metrics()` | Use ArtifactPaths |
| - | `get_metrics_from_db()` | New: query from DB if available |
| - | `get_metrics_from_report()` | New: fallback to report.json |

## Data Source Changes

### Before (Current Tools)

```python
# Read from JSON files
with open(RESULTS_FILE) as f:
    results = json.load(f)

# Scan filesystem
report_path = REPO_ROOT / "artifacts" / "jobs" / job_id / "raw" / "report.json"
```

### After (Integrated Modules)

```python
# Query from database
from ctrader_orchestrator.analysis.query import get_job_results
results = get_job_results(store, job_ids)

# Use ArtifactPaths
from ctrader_orchestrator.core.artifacts import ArtifactPaths
paths = ArtifactPaths(root=artifacts_root)
report_path = paths.job_raw_dir(job_id) / "report.json"
```

## CLI Command Mapping

| Old Usage | New CLI Command |
|----------|----------------|
| `python analyze_2025_results.py` | `ctrader-orchestrator analyze compare --baseline-query "..." --test-query "..."` |
| `python analyze_market_conditions.py` | `ctrader-orchestrator analyze market --strategy-id <id> --scenario-pattern <pattern>` |
| `python analyze_sweep_results.py` | `ctrader-orchestrator analyze sweep --strategy-id <id> --scenario-id <id>` |
| `python monitor_sweep.py` | `ctrader-orchestrator monitor sweep --strategy-id <id> --scenario-id <id>` |
| `python research_log/tools/portfolio_curve.py --repo-root ... --job-ids ...` | `ctrader-orchestrator analyze portfolio --job-ids <ids> --out-csv <path> --out-svg <path>` |
| `python research_log/tools/report_metrics.py --repo-root ... --job-id ...` | `ctrader-orchestrator analyze metrics --job-id <id>` |
| `bash research_log/tools/run_remaining_jobs.sh` | `ctrader-orchestrator workflow run --strategy-id <id> --build-id <id> --params-jsonl <path> --scenarios-jsonl <path> --resume` |
| `python run_sweep_sequential.py` | `ctrader-orchestrator workflow run --strategy-id <id> --build-id <id> --params-jsonl <path> --scenarios-jsonl <path> --sequential --resume` |
| `python run_full_sweep_2024.py` | `ctrader-orchestrator workflow sweep --strategy-id <id> --build-id <id> --params-jsonl <path> --scenario-dir <path> --resume` |

## Key Refactoring Patterns

### 1. Replace JSON File Reads with DB Queries

**Before:**
```python
with open(RESULTS_FILE) as f:
    results = json.load(f)
valid_results = [r for r in results if 'roi' in r]
```

**After:**
```python
from ctrader_orchestrator.analysis.query import get_sweep_results
results = get_sweep_results(store, registry, strategy_id, scenario_id)
# Results already filtered and structured
```

### 2. Replace Hardcoded Parameter Names

**Before:**
```python
params['BaseTicks']
params['HorizonWeights']
params['EntryThreshold']
```

**After:**
```python
params = registry.get_params(job.params_id).params_json
# Works with any parameter structure
param_value = params.get('BaseTicks')  # or iterate over all params
```

### 3. Replace Scenario Name Parsing

**Before:**
```python
match = re.search(r'scenario_(\w+)_(\d+)_2024', scenario_name)
month = month_map.get(month_name.lower(), 0)
```

**After:**
```python
scenario = registry.get_scenario(job.scenario_id)
period = scenario.metadata_json.get('period')  # e.g., {'month': 1, 'half': 1}
```

### 4. Replace Filesystem Scanning

**Before:**
```python
completed = len(list(JOBS_DIR.glob("*/raw/report.json")))
```

**After:**
```python
con = store._connect()
completed = con.execute(
    "SELECT COUNT(*) FROM runs WHERE status = 'ok'"
).fetchone()[0]
```

## Migration Checklist

### Analysis Tools
- [ ] Create `analysis/query.py` with database query helpers
- [ ] Port `report_metrics.py` → `analysis/metrics.py`
- [ ] Port `portfolio_curve.py` → `analysis/portfolio.py`
- [ ] Port `analyze_sweep_results.py` → `analysis/sweep_analysis.py`
- [ ] Port `analyze_market_conditions.py` → `analysis/market_analysis.py`
- [ ] Port `analyze_2025_results.py` → `analysis/comparison.py`
- [ ] Port `monitor_sweep.py` → `analysis/monitor.py`

### Workflow Tools
- [ ] Create `workflow/resume.py` with resume logic
- [ ] Port `run_remaining_jobs.sh` → `workflow/runner.py`
- [ ] Port `run_sweep_sequential.py` → `workflow/runner.py`
- [ ] Port `run_full_sweep_2024.py` → `workflow/sweep.py`

### Integration
- [ ] Add CLI commands to `cli.py`
- [ ] Update documentation with examples
- [ ] Mark old scripts as deprecated
- [ ] Remove old scripts after migration verified
