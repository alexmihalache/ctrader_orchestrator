# cTrader Orchestrator — Implementation Plan

This plan implements the **greenfield minimal, agent-friendly cTrader backtest harness** described in:

- `core/documentation/CTRADER_MINIMAL_HARNESS_ARCHITECTURE.md`
- `core/documentation/GREENFIELD_TRANSFER__CTRADER_HARNESS_CONTEXT_AND_CODE.md`

The guiding constraints from the docs:

- **Everything is scriptable / CLI-first** (agent-friendly, deterministic outputs).
- `.cbotset` is **adapter-only** (materialized artifact), not a core platform concept.
- **Direct cTrader binary execution** (not `open -a`) + `--exit-on-stop` to avoid UI popups.
- **Secrets never persisted** (auth tokens stay in env only).
- Results normalized into **DuckDB** keyed by **job_id**.

---

## Scope

- **In-scope (MVP)**:
  - Strategy registry (source code tracking), build outputs, parameter sets, scenarios, jobs.
  - cTrader adapter:
    - `.cbotset` materialization from JSON ParameterSets (string values).
    - Backtest runner (direct binary call, concurrency control, resume markers).
    - Report parsing (HTML with embedded JSON: `<script id="backtesting-report">`).
  - DuckDB storage with idempotent-ish upserts keyed by `job_id`.
  - Minimal CLI surface to compose: build, params add/grid, scenario add, run job/sweep, parse, analyze compare.
  - Deterministic artifact layout under the configured artifacts root (`--artifacts-root`; default `research/workspaces/research_1/artifacts/`).

- **Explicitly out-of-scope (initially)**:
  - Live trading / execution against broker.
  - “Policy”/market-state-specific logic (e.g. state/age_bucket) as core concepts.
  - Distributed scheduling / cluster orchestration (single-machine concurrency only).
  - Full UI (web) — CLI-first only (optional API later).

---

## Target tech stack + version pinning

Because this repo is currently documentation-only, the first implementation step is to **choose and pin exact dependency versions**. The requirement is “use very latest versions”; the safe/production way to do that is:

- **Decision**: use Python packaging with `pyproject.toml` and a lockfile so exact versions are recorded and reproducible.
- **Mechanism**: install with a modern resolver and produce a lock (e.g. `uv.lock`), then CI can verify it.

### Versions (how we will record “latest”)

- **Python**: latest stable **3.13.x** available on implementation day; record in `.python-version` and CI.
- **Key libraries** (latest stable on implementation day; record in `pyproject.toml` + lockfile):
  - CLI: `typer` (or `click`) + `rich` for readable logs.
  - Validation/models: `pydantic` v2.
  - DB: `duckdb` (Python package).
  - Parsing: standard library (`re`, `json`) is sufficient for report extraction; keep dependencies minimal.
  - Testing: `pytest`.
  - Formatting/linting: `ruff` (+ `mypy` optional if you want strict typing).

> Why: pinning exact versions is the only reliable way to guarantee “latest” + reproducibility at the same time. The plan below treats “latest” as **an explicit, locked set** checked into the repo.

---

## Repository layout (proposed)

Create a small, explicit package with engine-agnostic core and a cTrader adapter:

```text
ctrader_orchestrator/
  pyproject.toml
  uv.lock                       # or equivalent lockfile
  README.md
  .python-version
  .gitignore
  artifacts/                    # generated (not committed)
  src/
    ctrader_orchestrator/
      __init__.py
      cli.py
      core/
        ids.py
        models.py
        registry.py
        artifacts.py
        orchestrator.py
      store/
        duckdb_store.py
        schema.sql
      adapters/
        ctrader/
          __init__.py
          cbotset_materializer.py
          direct_runner.py
          report_parser.py
          ingest.py
      analysis/
        metrics.py
        compare.py
  tests/
    test_ids.py
    test_cbotset_materializer.py
    test_report_parser.py
    test_store_roundtrip.py
```

Notes:

- Keep `adapters/ctrader/*` closely aligned to the “transfer pack” code samples, then refactor carefully.
- Keep `core/*` free of `.cbotset` mentions.

---

## Editing + building C# algos (developer workflow + build adapter requirements)

The harness treats “build” as a first-class concept (**Build**) but it’s important to be explicit about how C# compilation works in practice:

- **Decision**: you build the project via its **`.csproj`** (you don’t “build a `.cs` file” standalone).
- **Constraint**: building while cTrader is actively backtesting against the same output artifact can cause “file in use” issues or accidental overwrites.

### Prerequisites (local dev + CI)

- **Install .NET SDK** matching the strategy project’s `TargetFramework` (e.g. `net6.0` in the referenced example).
- (Optional) Install Cursor/VS Code extensions for UX:
  - **C# Dev Kit** (adds Solution Explorer and a right-click **Build** action)

### How to build from Cursor (terminal)

From the strategy project directory (the one containing the `.csproj`):

- `dotnet restore`
- `dotnet build -c Debug` (or `-c Release`)

Output artifacts will be under:

- `bin/Debug/<TargetFramework>/`
- `bin/Release/<TargetFramework>/`

### Optional: “Build button” in Cursor (tasks)

If you want a standard build shortcut (**Cmd+Shift+B**) and to support debug launch `preLaunchTask`, add:

- `.vscode/tasks.json` with a default `"build"` task that runs `dotnet build <your.csproj>`
- `.vscode/launch.json` referencing that `"build"` task (optional)

**Note**: this is a developer convenience and should not be required by the orchestrator; the orchestrator must be runnable headlessly.

### Safe build strategy (avoid clashes with running backtests)

To keep builds from clashing with cTrader runs:

- **Decision**: the BuildAdapter writes compiled outputs into a dedicated build artifact directory:
  - `artifacts/builds/<strategy_id>/<build_id>/...`
- **Rule**: never point cTrader to `bin/Debug/...` directly for orchestrated jobs. Instead:
  - build in the strategy folder, then **copy** the produced `.dll`/algo artifact into `artifacts/builds/...`
  - run jobs against the copied artifact path (immutable per `build_id`)

This preserves reproducibility and avoids overwriting an artifact currently in use by a running backtest.

---

## Core data model (engine-agnostic)

Implement the primitives from `CTRADER_MINIMAL_HARNESS_ARCHITECTURE.md`:

- **Strategy**
  - `strategy_id`, `engine` (e.g. `"ctrader"`), `language` (`"csharp"`), `source_dir`, `metadata_json`.
- **Build**
  - `build_id`, `strategy_id`, `toolchain_versions`, `artifact_paths`, `created_at`.
- **ParameterSet**
  - `params_id`, `strategy_id`, `params_json` (typed JSON), `schema_version`.
- **Scenario**
  - `scenario_id`, `symbol`, `period`, `start`, `end`, `commission`, `starting_balance`, `profile` (credential profile), `metadata_json`.
- **Job**
  - `job_id`, `strategy_id`, `build_id`, `params_id`, `scenario_id`, `status`, `attempt`, `tags`, `created_at`.

### ID strategy (reproducible hashes)

- **Decision**: stable IDs are hashes of canonical JSON/config for reproducibility.
  - `params_id = sha256(canonical_json(params_json))[:12]`
  - `scenario_id = sha256(canonical_json(scenario_json))[:12]`
  - `build_id = sha256(source_rev + build_config + toolchain_versions)[:12]`
  - `job_id = sha256(build_id + params_id + scenario_id)[:16]`

Minimal comments should document **why** (determinism) not what.

---

## Artifact layout (deterministic)

Follow the docs exactly:

- `artifacts/builds/<strategy_id>/<build_id>/...`
- `artifacts/materialized_cbotsets/<strategy_id>/<build_id>/<params_id>.cbotset`
- `artifacts/jobs/<job_id>/`
  - `raw/` (engine outputs)
  - `meta.json` (resolved paths/hashes, **no secrets**)
  - `.RUN.START` / `.RUN.OK` markers for resume safety

---

## cTrader adapter implementation (required)

### 1) `.cbotset` materializer

Implement `ParameterSet JSON -> .cbotset JSON`:

- Output JSON structure:
  - optional `Chart` (`Symbol`, `Period`)
  - `Parameters`: mapping `param_name -> string_value`
- **Decision**: always stringify values (`True`/`False`, ints, floats with stable formatting) for compatibility.
- Cache key based on `(strategy_id, build_id, params_id)` and write to deterministic path.
- Validate parameter keys against strategy parameter schema if available; otherwise warn (do not hard-fail in MVP).

### 2) Direct CLI runner

Implement a job runner that:

- Calls the binary directly: `.../cTrader.Mac backtest ...` (never `open -a`).
- Passes:
  - `--exit-on-stop`
  - `--report <path>` and `--report-json <path>` into `artifacts/jobs/<job_id>/raw/`
  - `--environment-variables` and pass auth token via `CTRADER_CLI_AUTHTOKEN` env var (preferred)
- Uses process group isolation and signal forwarding so a stop kills the entire run tree.
- Concurrency controls:
  - `--parallel N` (thread pool)
  - optional jitter
  - macOS memory guard (best-effort) before launching new runs
- Resume markers:
  - create `.RUN.START` on launch
  - create `.RUN.OK` only once reports exist and process returns success

### 3) Report parser

Parse `report.html` by extracting embedded JSON from:

- `<script id="backtesting-report"> ... </script>`

Then map into normalized outputs:

- Trades (recommended)
- Daily metrics (required)
- Optional equity curve

---

## Storage (DuckDB)

Implement the “greenfield DuckDB schema” from the transfer pack (job-keyed, no market-state coupling):

- `runs(job_id, strategy_id, build_id, params_id, scenario_id, status, started_at, ended_at, exit_code, error, config_hash, engine_id, parser_id, ...)`
- `daily_metrics(job_id, date, net_pnl, gross_pnl, commissions, n_trades, max_dd_intraday, context_json)`
- `trades(job_id, trade_id, open_time, close_time, direction, size, entry_price, exit_price, pnl, context_json)`

Implementation notes:

- Use idempotent writes keyed by:
  - `(job_id)` for `runs`
  - `(job_id, date)` for daily rows
  - `(job_id, trade_id)` for trades
- **Decision**: never store secrets; never store raw auth tokens; store only non-sensitive `meta.json`.

---

## CLI (agent-friendly surface)

Build a CLI consistent with `CTRADER_MINIMAL_HARNESS_ARCHITECTURE.md`:

- `strategy add --id <strategy_id> --source <path> --engine ctrader`
- `strategy build --strategy <id> [--toolchain <...>]`
- `params add --strategy <id> --file params.json`
- `params grid --strategy <id> --out params.jsonl` (optional MVP+)
- `scenario add --file scenario.json`
- `run job --strategy <id> --build <build_id> --params <params_id> --scenario <scenario_id>`
- `run sweep --strategy ... --params-jsonl ... --scenario ... --parallel N`
- `parse job --job-id <job_id>` (or `parse dir --path artifacts/jobs/...`)
- `analyze compare --job-ids a,b,c`

Security rule enforcement:

- Accept credentials via env vars only.
- Support **profiled env var convention** (from docs):
  - `CTRADER_<PROFILE>_CTID`
  - `CTRADER_<PROFILE>_ACCOUNT`
  - `CTRADER_<PROFILE>_AUTH_TOKEN`

---

## Milestones (phased implementation)

### Phase 0 — Project skeleton + reproducibility (1 day)

- Add `pyproject.toml`, lockfile, `.python-version`, `README.md`.
- Add `src/ctrader_orchestrator` package skeleton + `cli.py`.
- Add `artifacts/` to `.gitignore`.
- Add minimal CI checks (format/lint/tests) if desired.

#### Acceptance criteria (Phase 0)

- `python -m ctrader_orchestrator --help` works locally.
- Dependency lock exists and installs cleanly.

### Phase 1 — Core models + IDs + artifact paths (1–2 days)

- Implement canonical JSON + stable hash IDs (`core/ids.py`).
- Implement models (`core/models.py`) and artifact path helpers (`core/artifacts.py`).
- Implement basic registry persistence (simple JSON files under `artifacts/registry/` or DuckDB tables; choose one).

#### Acceptance criteria (Phase 1)

- Given the same inputs, IDs and artifact paths are stable across runs/machines.

### Phase 2 — cTrader adapter MVP (2–4 days)

- Port/implement:
  - `.cbotset` materializer
  - direct runner with resume markers + logs
  - report parser (HTML extract)
- Implement `adapters/ctrader/ingest.py` to convert parsed output into store writes.

#### Acceptance criteria (Phase 2)

- Running a single job produces:
  - `artifacts/jobs/<job_id>/raw/report.html` and `report.json`
  - `artifacts/jobs/<job_id>/meta.json` (no secrets)
  - parsed metrics inserted into DuckDB

### Phase 3 — Orchestrator: job execution, sweeps, retries (2–4 days)

- Implement `core/orchestrator.py`:
  - schedule jobs
  - parallel execution
  - timeouts/retries
  - status tracking in DuckDB `runs`
- Implement `run sweep` (params.jsonl fan-out to jobs).

#### Acceptance criteria (Phase 3)

- `run sweep --parallel N` runs N jobs and DB contains all run rows + metrics.
- Resume works: re-running does not redo completed jobs unless forced.

### Phase 4 — Analysis and comparisons (1–3 days)

- Implement `analysis/metrics.py` and `analysis/compare.py`:
  - compute summary stats per job
  - rank sweeps by objective metrics (net pnl, dd, sharpe if derivable)
  - export CSV/JSON summaries for agent consumption

#### Acceptance criteria (Phase 4)

- `analyze compare --job-ids ...` outputs a deterministic report (stdout + saved artifact).

### Phase 5 — Daily switching (optional, MVP+)

- Implement a minimal “policy emits jobs” layer without embedding domain-specific market states.
- Two modes (from docs):
  - per-day tournament (K candidates per day)
  - single-candidate per day

#### Acceptance criteria (Phase 5)

- A policy module can emit a list of jobs (one per day) and the orchestrator executes them.

---

## Security checklist (must implement)

- **No secret leakage**:
  - auth tokens only in env vars
  - never written to DuckDB, `meta.json`, or committed logs
- **Process listing safety**:
  - prefer `CTRADER_CLI_AUTHTOKEN` + `--environment-variables` over `--auth-token <token>` argument
- **Path hygiene**:
  - ensure artifact paths are inside repo `artifacts/` and do not allow traversal

---

## Testing strategy

- Unit tests:
  - ID canonicalization/hashing determinism
  - `.cbotset` materializer stringification and output stability
  - report parser extraction for representative HTML fixture
- Integration (optional, local-only):
  - “runner command builder” test without executing cTrader (dry run)
  - DuckDB roundtrip insert/upsert tests

---

## Open decisions to confirm early (first implementation hour)

- **Build adapter**: do we compile cBots in-repo (MSBuild/dotnet) or treat `--algo` artifact as externally produced for MVP?
  - Updated suggestion: MVP can still treat build as external, but the first “build automation” step should be a **thin BuildAdapter** that runs `dotnet restore/build` on a `.csproj` and then copies outputs into `artifacts/builds/<strategy_id>/<build_id>/...` (so jobs never target `bin/Debug/...` directly).
- **Registry storage**: JSON files vs DuckDB tables.
  - MVP suggestion: store registry entities in DuckDB for a single source of truth (simpler querying for agents).
- **Scenario time format**: dates only vs date+time.
  - Recommendation: store ISO strings and convert at adapter boundary (the runner already has `to_cli_time` logic in the transfer pack).
