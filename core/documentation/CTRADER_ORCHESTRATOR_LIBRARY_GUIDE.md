# cTrader Orchestrator — Library Guide (core vs plugins)

This document explains:

- what is **core harness** vs **cTrader adapter** vs **strategy plugin** logic
- folder structure
- terminology: adapters, inspectors, plugins

See also:

- `core/documentation/ARTIFACTS_AND_DATAFLOW.md` for the artifact directory audit and how IDs map to paths.

---

## Terminology

### Core harness

Core harness = the generic orchestration layer that knows nothing about *any specific strategy*.

Core responsibilities:

- IDs (`strategy_id/build_id/params_id/scenario_id/job_id`)
- artifact layout (under the configured artifacts root; default `research/workspaces/research_1/artifacts/`)
- registry (store/retrieve Strategy/Build/Params/Scenario/Job metadata)
- CLI and scheduling
- generic DuckDB schema (`runs`, `daily_metrics`, `trades`)

Core must not:

- assume strategy-specific outputs (custom logs, custom CSVs, etc.)
- embed trading/domain logic (regimes, state/age buckets, business KPIs)

### Adapter (engine adapter)

Adapter = engine-specific integration that translates the core concepts into engine-required artifacts and calls the engine.

For cTrader:

- materialize `.cbotset` (engine-required)
- run the cTrader binary (direct, headless-friendly)
- parse cTrader reports (`report.html` embedded JSON)

Adapters should not contain strategy-specific logic; they are engine-specific only.

### Plugin (strategy plugin)

Plugin = strategy-specific extension point that can:

- validate params (beyond “is it JSON?”)
- ingest extra outputs (tick logs, custom files) into namespaced DuckDB tables
- provide strategy-specific inspection summaries
- provide job-specific param wiring via `prepare_params` (e.g. output paths/filenames)

Plugins must not:

- invoke the cTrader binary
- write secrets to disk/DB
- change semantics of core tables

### Inspector (plugin helper)

Inspector = a small, output-specific helper that produces human/agent-friendly summaries (e.g. preview a tick log file).

Inspectors are intentionally lightweight and optional.
They are used *by plugins* for strategy-specific inspection summaries, and are not part of the core run/parse/store pipeline.

---

## Folder structure (what lives where)

### Core harness (code)

- `src/ctrader_orchestrator/core/`
  - `ids.py`: deterministic hashing for IDs
  - `models.py`: Strategy/Build/ParameterSet/Scenario/Job dataclasses
  - `artifacts.py`: deterministic artifact paths
  - `registry.py`: JSON-file registry under `<ARTIFACTS_ROOT>/registry/*`
  - `env.py`: `.env` loader (legacy harness compatible)

### cTrader adapter

- `src/ctrader_orchestrator/adapters/ctrader/`
  - `cbotset_materializer.py`: ParameterSet JSON → `.cbotset`
  - `direct_runner.py`: invoke cTrader binary, capture reports/logs
  - `report_parser.py`: extract JSON from `report.html`
  - `ingest.py`: core ingestion into `daily_metrics` and `trades`

### Store (DuckDB)

- `src/ctrader_orchestrator/store/`
  - `schema.sql`: core tables
  - `duckdb_store.py`: store wrapper + NullStore fallback

### CLI (core)

- `src/ctrader_orchestrator/cli.py`
  - commands: register/build/run/parse/inspect/sql

### Plugins (strategy-specific)

- `src/ctrader_orchestrator/plugins/`
  - `api.py`: plugin interface (`StrategyPlugin`, `PluginContext`)
  - `runner.py`: idempotent plugin migrations + standardized ingest
  - `registry.py`: explicit import list (built-in plugins)
  - `tickcapture.py`: example plugin that ingests tick logs

### Plugin-owned artifacts (runtime outputs)

- `<ARTIFACTS_ROOT>/plugins/<plugin_id>/...`
  - strategy-specific outputs beyond engine reports (optional)

### Inspectors (output-specific helpers used by plugins)

- `src/ctrader_orchestrator/inspectors/`
  - `tick_file.py`: preview a tick log file (helper used by plugins)

---

## Plugin table naming convention

All plugin tables must be namespaced:

- `plugin__<plugin_id>__<thing>`

Example:

- `plugin__tickcapture__ticks`

Why:

- avoids collisions
- keeps core schema stable
- makes discovery predictable

---

## How plugin attachment works

Plugins are attached per strategy:

- `strategy-add --plugin-id <plugin_id>`
- stored as `Strategy.metadata_json["plugin_id"]`

At runtime:

- core reads `plugin_id`
- core calls plugin hooks (`validate_params`, `ingest`, `inspect`) via the plugin runner

No core code should special-case `strategy_id`.

---

## Current status

- Core harness + cTrader adapter are functional.
- Plugin system supports:
  - param validation (`params-add`, `run-sweep`)
  - migrations + ingest (`run-job`, `parse-job`, `run-sweep`)
  - plugin inspection (`inspect-job`)
