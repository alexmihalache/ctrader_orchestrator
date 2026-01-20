# cTrader Orchestrator — Library Documentation

This is the main “how to use it” document for the repo:
- **Get started**
- **Examples** (tickcapture + trading SMA crossover)
- **API reference** (Python modules + CLI)

Related architecture docs:
- `core/documentation/CTRADER_ORCHESTRATOR_LIBRARY_GUIDE.md` (terminology, boundaries, folder structure)
- `core/documentation/ARTIFACTS_AND_DATAFLOW.md` (artifact layout, canonical paths, cleanup)
- `core/documentation/ARCHITECTURE_PLUGINS.md` (plugin model and boundaries)

---

## Cookbook (copy/paste workflows)

These recipes minimize manual ID-copying and show the “happy path” end-to-end.

### Artifacts root (important)

All generated outputs live under an **artifacts root** directory.

- **Default**: `research/workspaces/research_1/artifacts/`
- **Override**: pass `--artifacts-root <path>` to `run_cli.py` commands

For shell workflows, it helps to set:

```bash
ARTIFACTS_ROOT="<repo_root>/research/workspaces/research_1/artifacts"
```

### Find the latest build_id for a strategy

This prints all build ids known to the registry (you can pick the newest by timestamp in the JSON):

```bash
ls -1 "$ARTIFACTS_ROOT/registry/builds"
```

If you want a quick “most recent by file mtime”:

```bash
ls -1t "$ARTIFACTS_ROOT/registry/builds" | head -n 5
```

### Find params_id / scenario_id quickly

```bash
ls -1t "$ARTIFACTS_ROOT/registry/params" | head -n 10
ls -1t "$ARTIFACTS_ROOT/registry/scenarios" | head -n 10
```

### Run a job using known IDs

```bash
python run_cli.py run-job \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id <strategy_id> \
  --build-id <build_id> \
  --params-id <params_id> \
  --scenario-id <scenario_id> \
  --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac \
  --algo "$ARTIFACTS_ROOT/builds/<strategy_id>/<build_id>/<artifact>.algo"
```

### Inspect a job and then query results

```bash
python run_cli.py inspect-job --job-id <job_id>
python run_cli.py sql --query "select * from runs where job_id='<job_id>'"
python run_cli.py sql --query "select count(*) as n, sum(pnl) as pnl_sum from trades where job_id='<job_id>'"
```

### Backfill ingestion for an old job

Useful if you installed DuckDB after running jobs, or you added a new plugin ingest later.

```bash
python run_cli.py parse-job --job-id <job_id>
```

### Extract cTrader `report.json` metrics for a job (core)

This is useful for:
- ranking/debugging when `trades` are empty (open positions at end of backtest)
- quick per-job summaries for automation

```bash
python run_cli.py report-metrics --job-id <job_id>
```

Optionally write the JSON to disk:

```bash
python run_cli.py report-metrics --job-id <job_id> --out /tmp/<job_id>.metrics.json
```

### Build a portfolio equity curve from multiple jobs (core)

This aggregates `<ARTIFACTS_ROOT>/jobs/<job_id>/raw/report.json` equity points across job ids, using a
forward-filled step function between report points (important when runs end with open positions).

```bash
python run_cli.py portfolio-curve \
  --job-ids "<job_id_1>,<job_id_2>,<job_id_3>" \
  --out-csv /tmp/portfolio.csv \
  --out-svg /tmp/portfolio.svg
```

### Clean up clutter safely

```bash
python run_cli.py clean --prune-incomplete-jobs --clean-strategy-build-dirs
```

If you want to also remove dangling references:

```bash
python run_cli.py clean --prune-orphan-job-registry
```

### Run a sequential manifest-driven workflow (core)

This replaces the research pattern in `research_log/tools/run_remaining_jobs.sh`:
- deterministic job ids
- resume completed jobs
- cleanup + retry failed/incomplete jobs
- write `failures.jsonl`
- optionally emit per-job `report-metrics` JSON files

Manifest format: `jobs.jsonl` (one JSON object per line):

```json
{"label":"NAS100_SB iter2","strategy_id":"tsmom_v1","build_id":"...","scenario_id":"...","params_id":"..."}
```

Run it:

```bash
python run_cli.py workflow-run \
  --manifest /path/to/jobs.jsonl \
  --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac \
  --resume \
  --continue-on-error \
  --metrics-dir /tmp/metrics_out
```

### Monitors (ANSI by default; optional Rich with extras)

To enable Rich UI in `--ui auto|rich`:

```bash
pip install -e ".[tui]"
```

Monitor a single job:

```bash
python run_cli.py monitor-job --job-id <job_id> --ui auto
```

Monitor a workflow manifest:

```bash
python run_cli.py monitor-workflow --manifest /path/to/jobs.jsonl --ui auto
```

Monitor an expected sweep set (derived from params.jsonl):

```bash
python run_cli.py monitor-sweep \
  --build-id <build_id> \
  --scenario-id <scenario_id> \
  --params-jsonl research/shared/examples/sma_crossover_sweep.jsonl \
  --ui auto
```

### Rich-enhanced (optional) research helpers

These commands support `--ui auto|ansi|rich` and have an ANSI fallback.

Render a SQL query as a table:

```bash
python run_cli.py view-sql --query "select status, count(*) as n from runs group by status" --ui auto
```

Dashboard:

```bash
python run_cli.py dashboard --since-hours 24 --ui auto
```

Compare jobs:

```bash
python run_cli.py compare-jobs --job-ids "<job1>,<job2>,<job3>" --ui auto
```

Explore a sweep slice (build+scenario):

```bash
python run_cli.py explore-sweep --build-id <build_id> --scenario-id <scenario_id> --ui auto
```

Artifacts breakdown:

```bash
python run_cli.py analyze-artifacts --ui auto
```

---

## Plugin design & best practices

This repo supports **strategy-specific extensions** via plugins without polluting core harness logic.
The full model is described in `ARCHITECTURE_PLUGINS.md`; this section is the practical checklist.

### When to create a plugin

Create a plugin when you need any of the following:
- **Param validation** beyond “is it JSON?” (e.g. FastPeriod < SlowPeriod)
- **Extra ingestion** beyond core `runs/daily_metrics/trades` (e.g. tick logs, custom CSVs)
- **Strategy-specific ranking** logic for sweeps (`rank_jobs`)
- **Strategy-specific inspection** summaries (for `inspect-job`)
- **Job-specific wiring** of run-only parameters (output paths, filenames) via `prepare_params`

### Where plugin code lives

- `src/ctrader_orchestrator/plugins/<plugin>.py`
- Registered explicitly in `src/ctrader_orchestrator/plugins/registry.py`

### How plugins attach to strategies

Attach a plugin per strategy:

```bash
python run_cli.py strategy-add --strategy-id <id> --source-dir <dir> --plugin-id <plugin_id>
```

This stores `plugin_id` in `Strategy.metadata_json["plugin_id"]` and core will call plugin hooks automatically.

### Plugin table naming convention

All plugin tables are namespaced:

- `plugin__<plugin_id>__<thing>`

Example:
- `plugin__tickcapture__ticks`

### Migrations

Plugins declare their DDL in `migrations()`. The runner:
- hashes SQL content to produce a stable migration_id
- tracks applied migrations in `plugin_migrations`
- applies migrations idempotently before ingest

### What belongs in core vs plugin

- **Core**:
  - `.cbotset` materialization, cTrader execution, report parsing, base schema
  - must not embed strategy-specific outputs or business meaning
- **Plugins**:
  - strategy-specific outputs, extra tables, extra analysis
  - must not call cTrader binary or manage secrets

### Plugin-owned artifacts (outputs)

If a strategy produces additional outputs beyond the engine reports (logs, CSVs, tick files, etc.),
plugins should write them under:

- `<ARTIFACTS_ROOT>/plugins/<plugin_id>/...`

For tickcapture, the harness uses:
- `<ARTIFACTS_ROOT>/plugins/tickcapture/outputs/<strategy_id>/...`

### `prepare_params` (job-specific params overlays)

Plugins can provide job-specific param overrides at runtime:
- this **does not** create a new `params_id`
- it is persisted per-job to `<ARTIFACTS_ROOT>/jobs/<job_id>/raw/resolved_params.json`
- ingestion/inspection should prefer `resolved_params.json` so artifacts are correctly linked to a job

## Get started

### Prerequisites

- **macOS** with cTrader installed (for actual backtests)
  - Typical binary: `/Applications/cTrader.app/Contents/MacOS/cTrader.Mac`
- **.NET SDK** (for building cBots): `dotnet` should be available
- **Python** + venv

### Install

```bash
cd <repo_root>
python3 -m venv .venv
source .venv/bin/activate
pip install -e core
```

### `.env` (credentials only)

Create a `.env` file in the repo root with:

```env
# Profiled (recommended; scenario.json defaults to profile=DEFAULT):
CTRADER_DEFAULT_AUTH_TOKEN=...
CTRADER_DEFAULT_ACCOUNT=...
CTRADER_DEFAULT_CTID=...

# Legacy/unprofiled fallback also supported:
# CTRADER_AUTH_TOKEN=...
# CTRADER_ACCOUNT=...
# CTRADER_CTID=...
```

No strategy/run-specific fields belong in `.env`.

### CLI help

```bash
python run_cli.py --help
```

---

## Examples

### Example A — Tick capture strategy (strategy-specific outputs + plugin ingest)

This example demonstrates:
- running a strategy that produces **non-standard outputs** (tick log file)
- using a **strategy plugin** to ingest those outputs into a namespaced DuckDB table

1) Register strategy (with plugin):

```bash
REPO_ROOT="<repo_root>"
python run_cli.py strategy-add \
  --strategy-id tickcapture_v0 \
  --source-dir "$REPO_ROOT/research/shared/strategies/tickcapture_v0/tickcapture_v0" \
  --plugin-id tickcapture
```

2) Build it:

```bash
python run_cli.py build-dotnet \
  --strategy-id tickcapture_v0 \
  --csproj "$REPO_ROOT/research/shared/strategies/tickcapture_v0/tickcapture_v0/tickcapture_v0.csproj" \
  --configuration Release \
  --tfm net6.0 \
  --output-name tickcapture_v0.algo
```

3) Add params + scenario (explicit symbol/period):

```bash
python run_cli.py params-add --strategy-id tickcapture_v0 --file research/shared/examples/tickcapture_params_run2.json
python run_cli.py scenario-add --file research/shared/examples/tickcapture_scenario_run3.json
```

4) Run a short backtest:

```bash
ARTIFACTS_ROOT="<repo_root>/research/workspaces/<workspace>/artifacts"
python run_cli.py run-job \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id tickcapture_v0 \
  --build-id <build_id> \
  --params-id <params_id> \
  --scenario-id <scenario_id> \
  --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac \
  --algo "$ARTIFACTS_ROOT/builds/tickcapture_v0/<build_id>/tickcapture_v0.algo"
```

5) Inspect:

```bash
python run_cli.py inspect-job --job-id <job_id>
```

6) Query plugin table (tickcapture plugin):

```bash
python run_cli.py sql --query "select count(*) as n from plugin__tickcapture__ticks where job_id='<job_id>'"
```

---

### Example B — Trading strategy (SMA crossover, core trades ingestion)

This example demonstrates:
- designing a basic trading strategy
- running backtests
- querying trades and comparing runs

1) Register strategy (optional plugin):

```bash
python run_cli.py strategy-add \
  --strategy-id sma_crossover_v1 \
  --source-dir "$REPO_ROOT/research/shared/strategies/sma_crossover_v1/sma_crossover_v1" \
  --plugin-id sma_crossover
```

2) Build:

```bash
python run_cli.py build-dotnet \
  --strategy-id sma_crossover_v1 \
  --csproj "$REPO_ROOT/research/shared/strategies/sma_crossover_v1/sma_crossover_v1/sma_crossover_v1.csproj" \
  --configuration Release \
  --tfm net6.0 \
  --output-name sma_crossover_v1.algo
```

3) Add params + scenario:

```bash
python run_cli.py params-add --strategy-id sma_crossover_v1 --file research/shared/examples/sma_crossover_params_v2.json
python run_cli.py scenario-add --file research/shared/examples/sma_crossover_scenario_v1.json
```

4) Run:

```bash
ARTIFACTS_ROOT="<repo_root>/research/workspaces/<workspace>/artifacts"
python run_cli.py run-job \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id sma_crossover_v1 \
  --build-id <build_id> \
  --params-id <params_id> \
  --scenario-id <scenario_id> \
  --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac \
  --algo "$ARTIFACTS_ROOT/builds/sma_crossover_v1/<build_id>/sma_crossover_v1.algo"
```

5) Query trades:

```bash
python run_cli.py sql --query "select count(*) as n_trades, sum(pnl) as pnl_sum from trades where job_id='<job_id>'"
python run_cli.py sql --query "select open_time, close_time, direction, pnl from trades where job_id='<job_id>' order by close_time limit 20"
```

---

### Example C — Parameter sweep + ranking

1) Run sweep:

```bash
python run_cli.py run-sweep \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id sma_crossover_v1 \
  --build-id <build_id> \
  --scenario-id <scenario_id> \
  --params-jsonl research/shared/examples/sma_crossover_sweep.jsonl \
  --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac \
  --algo "$ARTIFACTS_ROOT/builds/sma_crossover_v1/<build_id>/sma_crossover_v1.algo" \
  --parallel 2 \
  --resume \
  --continue-on-error \
  --emit-job-ids
```

2) Rank:

```bash
python run_cli.py analyze-rank --job-ids "<job1>,<job2>,<job3>" --plugin-id sma_crossover
```

---

## API reference (Python modules)

This is a concise reference to the library surface. Anything not listed here is internal and may change.

### Core

- `ctrader_orchestrator.core.ids`
  - `canonical_json(value) -> str`
  - `params_id(params_json) -> str`
  - `scenario_id(scenario_json) -> str`
  - `build_id(build_fingerprint) -> str`
  - `job_id(build_id, params_id, scenario_id) -> str`

- `ctrader_orchestrator.core.models`
  - `Strategy`, `Build`, `ParameterSet`, `Scenario`, `Job`

- `ctrader_orchestrator.core.registry`
  - `JsonFileRegistry` for registry persistence in `<ARTIFACTS_ROOT>/registry/*`

- `ctrader_orchestrator.core.env`
  - `load_env_file(path, override=False)`

### Store (DuckDB)

- `ctrader_orchestrator.store.duckdb_store`
  - `DuckDbStore`: schema creation + writes
  - `make_store(...)`: returns `DuckDbStore` or `NullStore`

### cTrader adapter

- `ctrader_orchestrator.adapters.ctrader.direct_runner`
  - `CTraderJob`
  - `run_job(job, ...) -> int`

- `ctrader_orchestrator.adapters.ctrader.report_parser`
  - `parse_ctrader_report_html(report_path) -> dict | None`

- `ctrader_orchestrator.adapters.ctrader.ingest`
  - `ingest_job_reports(store, job_id, job_raw_dir)`

### Plugins

- `ctrader_orchestrator.plugins.api`
  - `PluginContext`
  - `StrategyPlugin` protocol
  - `get_plugin(plugin_id)`

- `ctrader_orchestrator.plugins.runner`
  - `apply_migrations(store, plugin)`
  - `validate_params(plugin, params_json)`
  - `run_ingest(store, plugin, ctx)`

### Inspector helpers (plugin-internal helpers)

- `ctrader_orchestrator.inspectors.tick_file`
  - `preview_tick_file(symbol, params_json, max_lines=10)`

---

## CLI reference (commands)

All commands are implemented in `ctrader_orchestrator.cli`.

- `strategy-add`
- `build-dotnet`
- `params-add`
- `scenario-add`
- `run-job`
- `run-sweep`
- `parse-job`
- `inspect-job`
- `sql`
- `report-metrics`
- `portfolio-curve`
- `analyze-rank`
- `workflow-run`
- `monitor-job`
- `monitor-workflow`
- `monitor-sweep`
- `view-sql`
- `dashboard`
- `compare-jobs`
- `explore-sweep`
- `analyze-artifacts`
- `clean`

Use `--help` on each command for flags.


