# Workflow Orchestration Integration

## Overview

This document describes the workflow orchestration tools that chain together multiple sequential CLI commands and how they were integrated into the main library.

Status:
- Implemented as `python run_cli.py workflow-run --manifest <jobs.jsonl> ...`
- Live monitoring implemented as `python run_cli.py monitor-workflow --manifest <jobs.jsonl> ...`

Note on paths: artifact paths referenced as `artifacts/...` in legacy scripts should be interpreted relative to the configured artifacts root (default `research/workspaces/research_1/artifacts/`), or replaced with `--artifacts-root`.

## Current Workflow Scripts

### 1. `research_log/tools/run_remaining_jobs.sh` (Bash)

**Purpose**: Run remaining backtests sequentially with full workflow chaining.

**Workflow Steps**:
1. Compute deterministic `job_id` from build/params/scenario
2. Check if job already completed (`.RUN.OK` marker exists)
3. If not completed:
   - Delete any partial artifacts
   - Run job (`run-job` CLI command)
   - Retry once on failure
4. Parse job results (`parse-job` CLI command)
5. Extract metrics (`report_metrics.py` script)

**Key Features**:
- Resume support (skips completed jobs)
- Error handling with retry logic
- Failure tracking to JSONL file
- Idempotent execution

**Pattern**:
```bash
for each (market, scenario, params):
  job_id = compute_job_id(build_id, params_id, scenario_id)
  if job_completed(job_id):
    skip
  else:
    cleanup(job_id)
    run_job(...)  # with retry
    parse_job(job_id)
    extract_metrics(job_id)
```

### 2. `run_sweep_sequential.py` (Python)

**Purpose**: Run parameter sweep sequentially, checking results after each run.

**Workflow Steps**:
1. Read parameter variations from JSONL
2. For each variation:
   - Register params (`params-add` CLI command)
   - Run job (`run-job` CLI command)
   - Extract `job_id` from output
   - Wait for files to be written
   - Check results from `report.json`
   - Display metrics
3. Aggregate and rank all results
4. Save summary to JSON

**Key Features**:
- Real-time result display
- Results ranking by ROI
- Error handling with continuation
- Job ID extraction from CLI output

**Pattern**:
```python
for each params in variations:
  params_id = register_params(params)
  job_id = run_job(strategy_id, build_id, params_id, scenario_id)
  results = check_results(job_id)
  display(results)
aggregate_and_rank(results)
```

### 3. `run_full_sweep_2024.py` (Python)

**Purpose**: Run full parameter sweep across multiple scenarios sequentially.

**Workflow Steps**:
1. Register all scenarios first (`scenario-add` CLI command)
2. Read parameter variations from JSONL
3. For each parameter variation:
   - Register params (`params-add` CLI command)
   - For each scenario:
     - Run job (`run-job` CLI command)
     - Extract `job_id`
     - Check results
     - Track progress
4. Aggregate all results
5. Generate top performers summary

**Key Features**:
- Pre-registers all scenarios
- Progress tracking (completed/total)
- Nested loops: params × scenarios
- Comprehensive result aggregation

**Pattern**:
```python
scenarios = register_all_scenarios(scenario_dir)
for each params in variations:
  params_id = register_params(params)
  for each scenario in scenarios:
    job_id = run_job(strategy_id, build_id, params_id, scenario_id)
    results = check_results(job_id)
    track_progress()
aggregate_results()
generate_summary()
```

## Integration Strategy

### Architecture

Create a new `workflow` module that provides programmatic workflow orchestration:

```
src/ctrader_orchestrator/
  workflow/
    __init__.py          # Public API exports
    runner.py            # Core workflow execution
    sweep.py             # Sweep-specific workflows
    resume.py            # Resume logic and job completion checking
```

### Design Principles

1. **Use Library Functions Directly**
   - Don't use `subprocess` to call CLI commands
   - Import and call library functions directly
   - Better error handling and type safety

2. **Resume Support**
   - Check job completion via `runs` table or `.RUN.OK` marker
   - Skip completed jobs automatically
   - Configurable resume behavior

3. **Error Handling**
   - Retry logic for transient failures
   - Continue-on-error option
   - Failure tracking and reporting

4. **Progress Tracking**
   - Real-time progress updates
   - Completion statistics
   - ETA calculations

### Implementation

#### `workflow/resume.py`

```python
def is_job_completed(store, paths: ArtifactPaths, job_id: str) -> bool:
    """Check if job is completed via DB or marker file."""
    # Check runs table
    con = store._connect()
    try:
        row = con.execute(
            "SELECT status FROM runs WHERE job_id = ?",
            [job_id]
        ).fetchone()
        if row and row[0] == 'ok':
            return True
    finally:
        con.close()
    
    # Check marker file
    marker = paths.job_raw_dir(job_id) / ".RUN.OK"
    return marker.exists()

def get_completed_jobs(store, job_ids: list[str]) -> set[str]:
    """Get set of completed job IDs."""
    # Implementation
```

#### `workflow/runner.py`

```python
def execute_job_workflow(
    registry: JsonFileRegistry,
    store: DuckDbStore,
    paths: ArtifactPaths,
    strategy_id: str,
    build_id: str,
    params_id: str,
    scenario_id: str,
    ctrader_bin: Path,
    resume: bool = True,
    retries: int = 1,
) -> tuple[str, int, Optional[str]]:
    """
    Execute full workflow for one job:
    1. Check if completed (if resume=True)
    2. Run job
    3. Parse job
    4. Return (job_id, exit_code, error)
    """
    from ctrader_orchestrator.cli import cmd_run_job, cmd_parse_job
    from ctrader_orchestrator.workflow.resume import is_job_completed
    
    job_id = compute_job_id(build_id, params_id, scenario_id)
    
    if resume and is_job_completed(store, paths, job_id):
        # Already completed, just parse if needed
        cmd_parse_job(...)
        return job_id, 0, None
    
    # Run job with retry logic
    exit_code = 0
    error = None
    for attempt in range(retries + 1):
        exit_code = cmd_run_job(...)
        if exit_code == 0:
            break
        error = f"Job failed (attempt {attempt + 1}/{retries + 1})"
    
    if exit_code == 0:
        cmd_parse_job(...)
    
    return job_id, exit_code, error

def run_workflow(
    registry: JsonFileRegistry,
    store: DuckDbStore,
    paths: ArtifactPaths,
    strategy_id: str,
    build_id: str,
    params_list: list[dict],
    scenarios_list: list[str],
    ctrader_bin: Path,
    resume: bool = True,
    continue_on_error: bool = True,
    retries: int = 1,
) -> dict:
    """
    Run workflow for multiple params × scenarios.
    Returns summary with job_ids, failures, etc.
    """
    # Implementation
```

#### `workflow/sweep.py`

```python
def run_sweep_workflow(
    registry: JsonFileRegistry,
    store: DuckDbStore,
    paths: ArtifactPaths,
    strategy_id: str,
    build_id: str,
    params_jsonl: Path,
    scenario_dir: Path,
    ctrader_bin: Path,
    resume: bool = True,
    continue_on_error: bool = True,
) -> dict:
    """
    Run full sweep workflow:
    1. Register all scenarios
    2. Read params from JSONL
    3. Run params × scenarios
    4. Aggregate results
    """
    # Implementation
```

### CLI Integration

Add new subcommands to `cli.py`:

```python
def cmd_workflow_run(args: argparse.Namespace) -> None:
    """Run workflow for params × scenarios."""
    # Implementation

def cmd_workflow_sweep(args: argparse.Namespace) -> None:
    """Run full sweep workflow."""
    # Implementation
```

**CLI Usage**:
```bash
# Run workflow
ctrader-orchestrator workflow run \
  --strategy-id <removed_strategy>_composite_v1 \
  --build-id abc123 \
  --params-jsonl params.jsonl \
  --scenarios-jsonl scenarios.jsonl \
  --ctrader-bin /path/to/ctrader \
  --resume \
  --continue-on-error \
  --retries 1

# Run sweep
ctrader-orchestrator workflow sweep \
  --strategy-id <removed_strategy>_composite_v1 \
  --build-id abc123 \
  --params-jsonl params.jsonl \
  --scenario-dir scenarios/ \
  --ctrader-bin /path/to/ctrader \
  --resume \
  --continue-on-error
```

## Benefits of Integration

1. **No Subprocess Calls**: Direct function calls are faster and more reliable
2. **Better Error Handling**: Proper exception handling instead of exit codes
3. **Type Safety**: Python types instead of string parsing
4. **Testability**: Can unit test workflow logic
5. **Reusability**: Workflow functions can be imported and composed
6. **Consistency**: Uses same patterns as rest of library

## Migration Path

1. **Keep existing scripts** during transition (mark as deprecated)
2. **Implement workflow modules** with same functionality
3. **Add CLI commands** that use workflow modules
4. **Update documentation** with new usage patterns
5. **Remove old scripts** once migration complete

## Example: Porting `run_remaining_jobs.sh`

**Before (Bash)**:
```bash
run_one() {
  local market="$1"
  local scenario_id="$2"
  local params_id="$3"
  
  jid="$(job_id_for "$BUILD_ID" "$params_id" "$scenario_id")"
  
  if [[ -f "$REPO_ROOT/artifacts/jobs/$jid/raw/.RUN.OK" ]]; then
    echo "SKIP run-job: already has .RUN.OK"
  else
    rm -rf "$REPO_ROOT/artifacts/jobs/$jid"
    "$PY" "$REPO_ROOT/run_cli.py" run-job ...
    "$PY" "$REPO_ROOT/run_cli.py" parse-job --job-id "$jid"
    "$PY" "$REPO_ROOT/research_log/tools/report_metrics.py" ...
  fi
}
```

**After (Python Library)**:
```python
def run_one(
    registry: JsonFileRegistry,
    store: DuckDbStore,
    paths: ArtifactPaths,
    market: str,
    scenario_id: str,
    params_id: str,
    build_id: str,
    ctrader_bin: Path,
) -> dict:
    from ctrader_orchestrator.workflow.runner import execute_job_workflow
    from ctrader_orchestrator.analysis.metrics import extract_metrics
    
    job_id, exit_code, error = execute_job_workflow(
        registry, store, paths,
        strategy_id, build_id, params_id, scenario_id,
        ctrader_bin, resume=True, retries=1
    )
    
    if exit_code == 0:
        metrics = extract_metrics(paths, job_id)
        return {"market": market, "job_id": job_id, "metrics": metrics}
    else:
        return {"market": market, "job_id": job_id, "error": error}
```

## Open Questions

1. **Job ID Extraction**: Should workflows return job_id directly instead of parsing CLI output?
   - **Answer**: Yes, use library functions that return job_id directly

2. **Metrics Extraction**: Should metrics be extracted automatically or as separate step?
   - **Answer**: Make it optional via flag, default to extracting

3. **Progress Reporting**: How should progress be reported?
   - **Answer**: JSON lines to stdout for programmatic use, human-readable for CLI

4. **Failure Tracking**: Should failures be tracked in DB or just JSONL?
   - **Answer**: Both - DB for queryability, JSONL for easy inspection
