# Plugin pattern: clean core + strategy-specific extensions

This repo’s intended architecture (from `IMPLEMENTATION_PLAN.md`) is **core harness** + **engine adapter** + **strategy-specific code**.

We’ve implemented the core harness and a cTrader adapter, and we’ve started introducing strategy-specific behavior (e.g. tick-file preview).
This document standardizes how strategy-specific functionality is implemented **without polluting the core**.

---

## Goals

- **Clean boundaries**:
  - Core: scheduling, artifacts, `.cbotset`, cTrader runner, report parsing, generic DuckDB schema.
  - Plugins: strategy-specific params validation, extra artifacts, extra parsing, extra tables, extra analysis.
- **Standard lifecycle hooks** so every strategy-specific addition follows the same shape.
- **Namespacing** for extra tables/fields to avoid collisions.
- **No hidden coupling**: plugin code must not require core changes beyond stable interfaces.

---

## Core vs plugin responsibilities

### Core (non-business logic)

Core owns:

- ID generation + registry (Strategy/Build/ParameterSet/Scenario/Job)
- Artifact layout and deterministic paths
- `.cbotset` materialization (engine requirement)
- cTrader execution (direct binary invocation, retries, resume)
- Base report ingestion (DuckDB tables: `runs`, `daily_metrics`, `trades`)
- Generic CLI (run jobs/sweeps, parse, inspect, query)

Core must **not**:

- assume the meaning of params beyond “stringifiable map”
- assume strategy-specific output files beyond engine outputs (`report.html/json`)
- embed domain concepts (market regimes, age buckets, feature engineering)

### Plugin (strategy-specific / business logic)

Plugins may:

- validate/normalize params for a specific strategy
- generate extra artifacts (e.g. strategy-specific config files)
- parse extra outputs (e.g. tick logs, custom CSVs, custom JSON)
- write to **plugin-specific DuckDB tables** (namespaced)
- provide inspectors and analysis views

Plugins must **not**:

- handle cTrader binary invocation
- write secrets to disk/DB
- modify core tables’ semantics (they can *augment* via `context_json` or plugin tables)

---

## Standard plugin interface (implemented)

Each plugin is identified by `plugin_id` (string), and is optionally attached to a Strategy via registry metadata.

Lifecycle hooks (all optional; see `src/ctrader_orchestrator/plugins/api.py`):

- **`validate_params(params_json) -> list[str]`**
  - Return list of validation errors (empty = ok).
- **`prepare_params(ctx, params_json) -> dict[str, Any] | None`**
  - Return job-specific parameter overlays (e.g. output paths/filenames).
  - These overlays are applied at runtime and persisted per job as `resolved_params.json` in the job raw dir (no secrets).
- **`ingest(job_ctx, store) -> None`**
  - Parse extra outputs and write plugin-specific tables.
- **`migrations() -> list[str]`**
  - DDL statements for plugin tables (DuckDB).
- **`inspect(job_ctx) -> dict`**
  - Provide human/agent-friendly summaries for `inspect-job`.
- **`rank_jobs(store, job_ids) -> list[dict[str, Any]] | None`**
  - Optional strategy-specific ranking for a set of jobs.

---

## Discovery + attachment

Decision: keep discovery simple and explicit.

- **Strategy registry attaches plugin**:
  - `Strategy.metadata_json["plugin_id"] = "tickcapture"`
- **Plugin registry** maps `plugin_id -> plugin implementation`

This avoids “magic” imports and makes it easy for an agent to reason about which code runs.

---

## Data model + storage pattern

### Base tables (core)

- `runs(job_id, ...)`
- `daily_metrics(job_id, date, ..., context_json)`
- `trades(job_id, trade_id, ..., context_json)`

### Plugin tables (namespaced)

Rule: plugin tables are prefixed with `plugin__<plugin_id>__...`

Example for tickcapture:

- `plugin__tickcapture__ticks(job_id, ts, bid, ask, spread, raw_line)`

Why:

- predictable discovery
- avoids collisions across plugins
- keeps core tables stable

---

## Where code lives

- Core: `src/ctrader_orchestrator/**` (excluding `plugins/` and `inspectors/`)
- Plugins: `src/ctrader_orchestrator/plugins/**`
  - This keeps everything installable, testable, and importable.

Optional: per-strategy repo-local code could live under `strategies/<strategy_id>/plugin.py`, but that makes packaging harder.

---

## What we already have (and how it fits)

- `inspectors/*` is an example of “plugin-like” extensibility.
- Next step is to promote that into a full plugin system with:
  - explicit `plugin_id`
  - job lifecycle hooks
  - plugin migrations + plugin ingest

---

## Acceptance criteria for this pattern

- Adding a new strategy-specific behavior requires:
  - adding a new plugin module (no core edits beyond registering it)
  - optional: setting `metadata_json.plugin_id` for that Strategy
- Core remains stable: no new ad-hoc `if strategy_id == ...` branches in core.
- Plugin tables are namespaced and optional; core works without plugins.
