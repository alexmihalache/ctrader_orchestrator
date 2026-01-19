# cTrader Minimal Backtest Harness (Greenfield Architecture)

This document describes a **greenfield** architecture for a **minimal, programmatic harness** that lets a human or AI agent:

- generate / edit **cTrader C# algos**
- compile them into runnable artifacts
- run backtests via **cTrader CLI (requires `.cbotset`)**
- parse results into a normalized store (DuckDB)
- iterate: analyze → change code/params → re-run

The design intentionally treats `.cbotset` as an **engine-specific requirement**, not a core concept of the platform.

---

## Objectives

- **Agent-friendly**: everything is scriptable (CLI-first, deterministic outputs).
- **Algo-agnostic at the platform level**: multiple strategies, multiple markets, multiple parameter sets.
- **Engine-specific at the adapter level**: cTrader requires `.cbotset`, so we materialize it only in the cTrader adapter.
- **Reproducible**: stable IDs/hashes for strategy/build/params/scenarios/jobs and clear artifact paths.
- **Composable loops**: single-day jobs, range jobs, daily switching, tournaments (many candidates over a window).

---

## Key concepts (platform-level)

### Strategy

The trading logic, as source code.

- **Fields**: `strategy_id`, source path, language (`C#`), engine target (`cTrader`), metadata.

### Build

A compiled artifact for a particular Strategy revision.

- **Fields**: `build_id`, `strategy_id`, build configuration, toolchain version, output artifact path(s).
- **Example**: `.algo.dll` (or equivalent cTrader plugin artifact).

### ParameterSet (engine-agnostic)

A typed JSON/dict of parameters for a strategy revision.

- **Fields**: `params_id`, `strategy_id`, `params_json`, schema/version.
- **Not** a `.cbotset`.

### Scenario

The market and simulation conditions for a run.

- **Fields**: `scenario_id`, `symbol`, `timeframe`, `start`, `end`, `commission`, `starting_balance`, slippage model (optional), broker/account (optional).
- **Examples**:
  - US500 / M1 / 2024-01-01 → 2024-06-30
  - GER40 / M5 / 2023-01-01 → 2023-12-31

### Job (atomic executable)

One backtest execution of a single Strategy Build + ParameterSet on a Scenario.

- **Fields**: `job_id`, `strategy_id`, `build_id`, `params_id`, `scenario_id`, runtime config, tags.
- **Output**: raw artifacts (reports/logs) + parsed normalized metrics in DuckDB.

### Experiment (collection of jobs)

A group of jobs intended to answer a research question.

- **Examples**:
  - Sweep 200 parameter sets for one strategy on US500 2024Q1.
  - Compare 3 strategies × 50 params each across US500/GER40.

### DecisionPolicy (optional)

Logic that decides which ParameterSet(s) to run **per day** or **per segment** (daily switching).

This is not required for MVP. When used, it simply **emits Jobs**.

---

## cTrader-specific concepts (adapter-level)

### cBotsetMaterializer (required)

Because cTrader CLI requires a `.cbotset`, the adapter must convert:

`ParameterSet (JSON)` → `.cbotset` (engine format)

Key rules:

- `.cbotset` is treated as a **cacheable artifact**, not a primary identifier.
- Cache key should be stable, e.g. hash of `(strategy_id, build_id, params_id)` or `(params_id)` if params schema is stable.
- The materializer must validate that the ParameterSet keys match the strategy’s expected parameters (or allow extra keys with warnings).

#### `.cbotset` format (observed in this repository)

`.cbotset` files are JSON with the following structure:

- Top-level keys:
  - `Chart`: optional metadata (`Symbol`, `Period`)
  - `Parameters`: mapping of parameter name → **string value**

The adapter should write values as strings for compatibility (e.g. `"True"`, `"0.5"`, `"300"`).

### cTraderRunner (required)

The adapter is responsible for calling the CLI:

- Provide `--algo` (strategy build artifact path)
- Provide `.cbotset` path
- Provide scenario settings (symbol, timeframe, start/end, balance, commission, auth, etc.)
- Write outputs to a deterministic artifact directory

#### Avoiding UI popups (critical)

To avoid the cTrader UI “opening up” per run, the runner should:

- call the **binary directly** (e.g. `.../cTrader.Mac backtest ...`), not `open -a cTrader`
- use `--exit-on-stop`
- write reports directly via `--report` and `--report-json`

#### Auth token handling best practice

Prefer passing auth token via environment variable:

- `CTRADER_CLI_AUTHTOKEN=<token>` plus `--environment-variables`

This keeps secrets out of process listings and avoids writing them into configs/artifacts/DB.

### cTraderReportParser (required)

Parse the resulting report(s) into normalized tables:

- Daily / range metrics
- Trades (optional but recommended)
- Equity curve (optional but recommended)

#### `report.html` parsing best practice

cTrader embeds JSON inside:

- `<script id="backtesting-report"> ... </script>`

Parsing that JSON blob is sufficient for a complete run ingest.

---

## System architecture (modules)

### Core (engine-agnostic)

These components never mention `.cbotset`:

- **Registry**
  - stores Strategy metadata (and optionally schemas)
  - stores Build metadata (artifact paths, toolchain versions)
  - stores ParameterSet JSON blobs (typed, versioned)
  - stores Scenario definitions
- **Orchestrator**
  - expands “experiment specs” into Jobs
  - schedules execution (parallelism, retries, timeouts)
  - persists run metadata + status
- **Store**
  - DuckDB schema + writers
  - idempotent upserts by `(job_id, date)` and `(job_id, trade_id)` etc.
- **Analysis**
  - compute summary metrics and comparisons
  - gate runs via acceptance criteria

### Adapters (cTrader-specific)

- **BuildAdapter** (C#)
  - compile strategy source → build artifacts
  - output build_id + artifact paths
- **ParameterMaterializer**
  - ParameterSet JSON → `.cbotset`
- **ExecutionEngine**
  - run cTrader CLI for each Job
- **Parser**
  - parse cTrader report outputs → normalized results rows

---

## Execution flow (single job)

- **Resolve inputs**
  - select `strategy_id`
  - select `build_id` (or build it)
  - select `params_id`
  - select `scenario_id`

- **Materialize `.cbotset` (adapter)**
  - `params.json` → `.cbotset` in cache directory
  - example output:
    - `artifacts/materialized_cbotsets/<strategy_id>/<build_id>/<params_id>.cbotset`

- **Execute cTrader CLI (adapter)**
  - artifact directory:
    - `artifacts/jobs/<job_id>/raw/`

- **Parse artifacts (adapter)**
  - scan `artifacts/jobs/<job_id>/raw/**/report*.html`
  - parse to normalized rows

- **Persist results (store)**
  - insert/update `runs`, `daily_metrics`, `trades`, `equity` tables in DuckDB

- **Analyze (optional)**
  - compute summary metrics
  - compare against baseline jobs
  - decide next step

---

## Workflows supported

### A) Edit C# → add params → test single day

- build strategy
- create 1 ParameterSet
- create 1 Scenario for a single day (`start=end`)
- run 1 Job
- parse + analyze

### B) Sweep many params across a range

- build once
- generate N ParameterSets
- run N Jobs for the same Scenario
- rank by objective metrics

### C) Daily switching (policy decisions)

Two common modes:

- **Per-day tournament**: each day, run K candidates, pick a winner (for research, not “realistic execution”).
- **Single-candidate per day**: choose one candidate daily (bandit/heuristic), run one job per day.

Implementation note:

- the platform just schedules jobs:
  - day \(d\) → `scenario(start=d,end=d)` for each chosen candidate

### D) Multi-strategy comparison

- multiple `strategy_id`s
- each has its own build(s) and parameter pools
- run comparable scenarios; store supports grouping by `strategy_id`

### E) Multi-market evaluation

- same strategy/build/params
- vary `Scenario.symbol` and/or `Scenario.timeframe`
- optionally allow market-specific ParameterSets (separate pools per market)

---

## Storage (DuckDB) – minimal schema (greenfield suggestion)

Minimum tables:

- **runs**
  - `job_id`, `strategy_id`, `build_id`, `params_id`, `scenario_id`
  - `status`, `started_at`, `ended_at`, `exit_code`, `error`
  - `engine_id`, `parser_id`, `toolchain_versions`, `config_hash`
- **daily_metrics**
  - `job_id`, `date`
  - `net_pnl`, `gross_pnl`, `commissions`, `n_trades`, `max_dd_intraday`
- **trades** (optional but valuable)
  - `job_id`, `trade_id`, `open_time`, `close_time`, `direction`, `size`, `pnl`, etc.
- **equity** (optional)
  - `job_id`, `timestamp/date`, `equity`

This is intentionally similar to your current `forward_testing/db/schema.sql`, but keyed by `job_id` rather than `policy_id/run_id/cbotset_id`.

---

## Artifact layout (deterministic)

- `artifacts/`
  - `builds/<strategy_id>/<build_id>/...`
  - `materialized_cbotsets/<strategy_id>/<build_id>/<params_id>.cbotset`
  - `jobs/<job_id>/`
    - `raw/` (engine outputs)
    - `parsed/` (optional cached parse JSON)
    - `meta.json` (job metadata, resolved paths, hashes)

---

## CLI surface (minimal, agent-friendly)

The CLI should expose atomic, composable commands (agent can call them directly):

- `strategy build --strategy <id> --source <path> --engine ctrader`
- `params add --strategy <id> --file params.json`
- `params grid --strategy <id> --out params.jsonl` (optional)
- `scenario add --file scenario.json`
- `run job --strategy <id> --build <build_id> --params <params_id> --scenario <scenario_id>`
- `run sweep --strategy ... --params-jsonl ... --scenario ... --parallel N`
- `run daily-switch --strategy ... --policy ... --candidate-pool ...`
- `parse job --job-id <job_id>`
- `analyze compare --job-ids a,b,c`

The cTrader adapter can still accept credentials via environment variables; avoid storing secrets in DuckDB/artifacts.

---

## Environment variables (cTrader CLI contract)

Your current working configs already rely on env var expansion (config loader expands `$VAR` / `${VAR}`).

These are the **effective env vars** used for cTrader CLI execution in this repository’s configs:

- **`CTRADER_BIN`**: absolute path to the cTrader CLI binary (or wrapper) invoked by the harness.
- **`ALGO`**: absolute path to the strategy artifact (the thing passed to `--algo`).
- **`CBOT_ROOT`**: absolute path to the folder containing `.cbotset` files.

- **`CTRADER_CTID`**: cTrader CTID (credential / identifier).
- **`CTRADER_ACCOUNT`**: account identifier.
- **`CTRADER_AUTH_TOKEN`**: auth token (**secret**; must not be written to disk/DB).

- **`CTRADER_SYMBOL`**: default symbol to backtest.
- **`CTRADER_PERIOD`**: default timeframe/period (e.g. `m1`, `m5`).

### How the greenfield architecture uses these safely

- **Secrets stay in env only**
  - `CTRADER_AUTH_TOKEN` (and any future credentials) are **never persisted** to DuckDB or artifact metadata.

- **Everything else can be set per job**
  - `symbol` and `period` should primarily come from the **Scenario** (job input).
  - Env vars can provide defaults, but a job should override them explicitly when doing multi-market runs.

### Multi-account / multi-profile support (required for your use cases)

To support running different accounts/brokers in the same machine/agent session, standardize on profiles:

- **Profiled env var convention**
  - `CTRADER_<PROFILE>_CTID`
  - `CTRADER_<PROFILE>_ACCOUNT`
  - `CTRADER_<PROFILE>_AUTH_TOKEN`
  - optional: `CTRADER_<PROFILE>_SYMBOL`, `CTRADER_<PROFILE>_PERIOD`

Then each Scenario (or Job) specifies `profile=LIVE1|DEMO1|...` and the adapter resolves credentials from that profile.

This keeps the platform generic while meeting the operational reality that cTrader auth is environment-bound.

---

## Reproducibility and safety

- **Hashes**:
  - `build_id`: hash of source revision + build config + toolchain version
  - `params_id`: hash of canonical JSON
  - `scenario_id`: hash of canonical scenario JSON
  - `job_id`: hash of `(build_id, params_id, scenario_id)`
- **Idempotency**:
  - re-running a job with the same `job_id` should either:
    - reuse artifacts if present (resume), or
    - create a new `attempt_id` under the same job (explicit)
- **No secret leakage**:
  - auth tokens only via env vars; never written to `meta.json` or DB

---

## Relation to the existing repo (for intuition only)

The existing `optimisation_pipeline/forward_testing/` demonstrates these working pieces:

- runner wrapper: `common/ctrader_runner.py`
- parser: `common/result_parser.py` + `common/ctrader_report_parser.py`
- DuckDB schema: `db/schema.sql`

In the greenfield design, those become adapter and storage components keyed by **job_id** and **strategy/build/params/scenario** rather than `policy_id` and `cbotset_id`.

---

## Use case verification (your outlined scenarios)

### 1) AI designs a C# cTrader algo → backtest via CLI → collect results

- **Strategy**: source lives under `strategies/<strategy_id>/`
- **BuildAdapter** compiles it (captures toolchain version) → **Build**
- **Scenario** defines symbol/period/date range
- **Job** executes cTrader CLI (using env vars for credentials) and writes artifacts
- **Parser + Store** ingest into DuckDB for analysis

This is the “single job” flow described above, and it works without any “policy” complexity.

### 2) AI tweaks code, adds new params → needs multiple `.cbotset` files

- Params live as **ParameterSet JSON** (engine-agnostic).
- The **cBotsetMaterializer** maps each ParameterSet → a cached `.cbotset` file (engine-required).
- Sweeps/tournaments just become “many Jobs” over a shared Scenario.

So you can create 1, 10, or 10,000 `.cbotset` files without changing platform concepts.

### 3) Single-day backtests and longer periods

- Single day: Scenario where `start=end=day`.
- Longer period: Scenario where `start..end` spans multiple days.

Both are identical at the harness level (same Job schema), only the Scenario changes.

### 4) Daily decisions: choose which ParameterSet to run each day

This is exactly what **DecisionPolicy emits Jobs** means:

- For each day \(d\), generate a Job with Scenario `start=end=d` and the chosen `params_id`.
- Optionally: generate multiple Jobs per day (tournament) and compare results.

No additional platform primitives are required.

### 5) Multiple C# algos tested together (multiple strategies + their params)

- Each algo is a different `strategy_id` (and `build_id`).
- You can schedule Jobs across strategies against the same Scenario(s).
- Results remain comparable because storage is keyed by `job_id` and includes `(strategy_id, build_id)`.

### 6) Multiple markets with market-optimized params

- Markets are modeled as different **Scenarios** (different `symbol`, maybe different `period`, commission, etc.).
- Market-optimized parameter pools are just different sets of **ParameterSets** (tagged `market=US500`, `market=GER40`).
- The runner does **not** rely on `CTRADER_SYMBOL`/`CTRADER_PERIOD` env vars; it should pass scenario values explicitly.

### 7) Credentials and environment correctness across all of the above

- Use env vars for credentials only (token/ctid/account), resolved per profile.
- Do not store tokens in configs, artifacts, or DuckDB.
- For multi-market runs, keep symbol/period in Scenario (not env), so one agent process can run jobs across markets safely.
