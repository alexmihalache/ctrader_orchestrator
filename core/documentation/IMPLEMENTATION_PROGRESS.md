# Implementation progress checkpoints

This file tracks what has actually been implemented from `IMPLEMENTATION_PLAN.md`.

## Checkpoint A — Repo bootstrap (implemented)

- **Added packaging**: `pyproject.toml` with an installable CLI entrypoint (`ctrader-orchestrator`).
- **Added runtime pin**: `.python-version` (targeting Python 3.13).
- **Added docs**: `README.md`.
- **Added hygiene**: `.gitignore` ignores `artifacts/` and Python caches.

## Checkpoint B — Core primitives + deterministic IDs (implemented)

- **Deterministic hashing**: `src/ctrader_orchestrator/core/ids.py`
  - `canonical_json()` + stable `params_id/scenario_id/build_id/job_id`
- **Core models**: `src/ctrader_orchestrator/core/models.py`
  - `Strategy/Build/ParameterSet/Scenario/Job`
- **Artifact paths**: `src/ctrader_orchestrator/core/artifacts.py`
  - deterministic `<ARTIFACTS_ROOT>/builds`, `<ARTIFACTS_ROOT>/materialized_cbotsets`, `<ARTIFACTS_ROOT>/jobs`
- **Registry**: `src/ctrader_orchestrator/core/registry.py`
  - JSON-file registry under `<ARTIFACTS_ROOT>/registry/*` for strategies/builds/params/scenarios/jobs

## Checkpoint C — DuckDB store (implemented)

- **Schema**: `src/ctrader_orchestrator/store/schema.sql`
  - `runs`, `daily_metrics`, `trades` (job-keyed, no market-state coupling)
- **Writer**: `src/ctrader_orchestrator/store/duckdb_store.py`
  - schema creation + delete/insert “upserts” for `runs`, `daily_metrics`, and `trades`

## Checkpoint D — cTrader adapter (implemented)

- **`.cbotset` materializer**: `src/ctrader_orchestrator/adapters/ctrader/cbotset_materializer.py`
  - JSON `.cbotset` with stringified parameter values
- **Direct runner**: `src/ctrader_orchestrator/adapters/ctrader/direct_runner.py`
  - direct binary invocation, `--exit-on-stop`, report outputs, resume markers, macOS mem-guard
  - auth token passed via env var `CTRADER_CLI_AUTHTOKEN` (not written to disk/DB)
- **Report parser**: `src/ctrader_orchestrator/adapters/ctrader/report_parser.py`
  - extracts embedded JSON from `<script id="backtesting-report">`
- **Ingest**: `src/ctrader_orchestrator/adapters/ctrader/ingest.py`
  - normalizes trades + daily metrics into DuckDB

## Checkpoint E — CLI workflow (implemented, minimal)

Implemented in `src/ctrader_orchestrator/cli.py`:

- **Register**:
  - `strategy-add`
  - `params-add`
  - `scenario-add`
- **Build**:
- `build-dotnet` (thin build adapter: `dotnet build` then copy artifact into `<ARTIFACTS_ROOT>/builds/...`)
- **Run + ingest**:
  - `run-job` (materialize `.cbotset` → run → ingest)
  - `run-sweep` (many params from jsonl → parallel run → ingest)
  - `parse-job` (ingest only)
  - `inspect-job` (summarize DuckDB results + preview tick output file if present)

Credential resolution:
- Requires profiled env vars:
  - `CTRADER_<PROFILE>_CTID`
  - `CTRADER_<PROFILE>_ACCOUNT`
  - `CTRADER_<PROFILE>_AUTH_TOKEN`
- cTrader binary path from `CTRADER_BIN` (or `--ctrader-bin`)

## Checkpoint F — New strategy: `tsmom_v1` (implemented)

- Added **time-series momentum** cBot strategy under `research/shared/strategies/tsmom_v1/`:
  - ATR-based stop sizing + risk-per-trade position sizing
  - spread filter + optional trailing stop
  - parameter surface designed for per-market tuning (max 5 iterations, documented in `research_log/`)

## Not implemented yet (next)

- **Orchestrator**: richer scheduling (explicit queued/running states), timeouts across sweeps, and multi-scenario experiments.
- **Analysis**: broader comparative tooling beyond `analyze-rank` / `compare-jobs` (e.g. standardized scorecards and cross-run summaries).


