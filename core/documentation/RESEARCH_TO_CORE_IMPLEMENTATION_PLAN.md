# Research/Usage Artifacts → Core Library Integration Plan

Status (today):
- The core integrations described here are now present in `src/ctrader_orchestrator/` and exposed via `python run_cli.py` commands (e.g. `report-metrics`, `portfolio-curve`, `workflow-run`, `monitor-*`).
- Artifact paths written as `artifacts/...` in older notes should be interpreted relative to the configured artifacts root (default `research/workspaces/research_1/artifacts/`) or replaced with `--artifacts-root`.

## Objective

Bring the **repeatedly-used** “during research” tooling into the **core `ctrader_orchestrator` library** (and CLI), while keeping:

- **core**: engine-agnostic orchestration + storage + stable interfaces
- **adapter**: cTrader-specific execution/parsing
- **plugins**: strategy-specific ingest/inspection/ranking
- **research_log/**: narrative + one-off analyses that are not reusable APIs

This plan is based on what was actually used during the `tsmom_v1` 2024 portfolio work (see `research_log/FINAL_REPORT.md`, `research_log/JOURNAL.md`, `research_log/PORTFOLIO_CHART.md`), plus the existing core CLI workflow.

---

## Current state (what is “core” today)

### Core library (shippable, installable)

Code: `src/ctrader_orchestrator/`

- **Core primitives**: deterministic IDs + registry + artifacts
  - `core/ids.py`, `core/models.py`, `core/registry.py`, `core/artifacts.py`, `core/env.py`
- **Adapter (cTrader)**: `.cbotset`, runner, HTML report parser, ingestion
  - `adapters/ctrader/cbotset_materializer.py`
  - `adapters/ctrader/direct_runner.py`
  - `adapters/ctrader/report_parser.py`
  - `adapters/ctrader/ingest.py` (currently ingests **trades** + a **single** “daily_metrics” row)
- **Store**: DuckDB wrapper + schema
  - `store/schema.sql` (`runs`, `daily_metrics`, `trades`)
  - `store/duckdb_store.py` (DuckDB + `NullStore` fallback)
- **Plugins**: strategy-specific validation/ingest/inspect/rank
  - `plugins/api.py`, `plugins/runner.py`, `plugins/tickcapture.py`, `plugins/sma_crossover.py`
- **CLI**: implemented in `src/ctrader_orchestrator/cli.py`
  - `strategy-add`, `build-dotnet`, `params-add`, `scenario-add`
  - `run-job`, `run-sweep`, `parse-job`
  - `inspect-job`, `sql`, `analyze-rank`, `clean`

### Key constraint surfaced by real usage

Some runs can end with **open positions**, meaning:

- `trades` may show **0 closed trades**
- but cTrader `report.json` still shows **netProfit / endingEquity / equity curve**

This is explicitly documented in `research_log/PORTFOLIO_CHART.md` and observed in `research_log/FINAL_REPORT.md`.

Implication: core analysis/ranking and portfolio aggregation must **not** rely solely on `trades`.

---

## Research/usage artifacts (what exists outside core)

### Research narrative + outputs (should remain outside core)

- `research_log/PLAN.md`, `research_log/JOURNAL.md`, `research_log/RESULTS_2024.md`, `research_log/FINAL_REPORT.md`
- `research_log/TECHNICAL_ISSUES.md` (excellent operational guide; keep as docs)
- `research_log/results/*` (outputs of a specific research run)

### Custom tools built during use (candidates for core)

These were used as “operational tooling”, not one-off narrative:

- `research_log/tools/report_metrics.py`
  - extracts comparable metrics from `<ARTIFACTS_ROOT>/jobs/<job_id>/raw/report.json`
- `research_log/tools/portfolio_curve.py`
  - builds a **portfolio equity curve** from multiple `report.json` equity series (CSV + SVG, no dependencies)
- `research_log/tools/run_remaining_jobs.sh`
  - **sequential workflow runner**:
    - compute deterministic job_id
    - cleanup partial artifacts
    - run job (retry once)
    - parse/ingest
    - emit metrics per job
    - resume completed jobs

### Other scripts (should stay as scripts, or move behind plugins)

These are either strategy-specific or tied to a specific experiment layout:

- `analyze_*` scripts and `monitor_sweep.py` (`<removed_strategy>_composite_v1` oriented)
- `run_full_sweep_2024.py`, `run_sweep_sequential.py` (pre-date the current CLI, use subprocess, duplicate `run-sweep`)

If we want their capabilities, we should port them as **generic library modules** or **plugin-provided analysis**, not as “core = hardcoded strategy parameters”.

---

## What should move into core (based on actual use)

### Must-have (directly supported by `tsmom_v1` research workflow)

1. **Job report metrics extraction** (from `report.json`)
   - Required for:
     - consistent per-job summaries
     - ranking when trades are empty
     - debugging (drawdown, profit factor, etc.)
2. **Portfolio curve generator** (from report equity points)
   - Required for:
     - accurate portfolio aggregation even with open PnL
3. **Multi-job sequential workflow runner** (“treat each job as a unit”)
   - Required for:
     - interruption tolerance (`exit_code=-2` cases)
     - deterministic resume
     - rerunning a curated list across markets/iterations
4. **Text-mode monitors** (like `monitor_sweep.py`)
   - Required for:
     - long-running runs with human-friendly progress display

### Nice-to-have (high utility, but not strictly required to reproduce current workflow)

- **Store core job summary metrics in DuckDB** (a new table)
  - makes ranking/querying fast and consistent, without re-reading files
- **Optional CLI “graphical” tooling** (monitor-sweep style + richer TUI)
  - make heavy use of the `monitor_sweep.py` pattern for research workflows
  - keep UI dependencies optional (install via extras)
  - prioritize interfaces that reduce manual JSON parsing during long runs:
    - monitors: `monitor job`, `monitor sweep`, `monitor workflow`
    - dashboards: `dashboard`, `compare jobs`, `explore sweep`
    - viewers: `view sql`, `view trades`, `view equity`
    - browsers: `browse registry`
    - ops: `analyze artifacts` (storage breakdown + cleanup hints)

### Explicit non-goals (keep out of core)

- Strategy-specific parameter analytics (“market regime”, “BaseTicks × …”) should be:
  - either in `research_log/`
  - or in a strategy plugin (with separate namespaces) if it’s truly reusable for that strategy family

---

## Target design (minimal additions, reusable)

### New modules (core, generic)

Add two top-level packages under `src/ctrader_orchestrator/`:

```text
src/ctrader_orchestrator/
  analysis/
    __init__.py
    report_json.py          # load/validate report.json payload
    metrics.py              # extract comparable metrics (ported from report_metrics.py)
    portfolio.py            # portfolio equity curve (ported from portfolio_curve.py)
    job_summary.py          # “best-effort” summary: DB + report.json fallbacks
  workflow/
    __init__.py
    manifest.py             # parse a job manifest (jsonl)
    runner.py               # sequential execution with resume/retry/cleanup
    resume.py               # job completion checks (.RUN.OK, report presence, DB status)
  tui/                      # optional (human-friendly CLI “graphical” interfaces)
    __init__.py
    ansi.py                 # monitor_sweep-style rendering (no dependencies)
    rich_ui.py              # Rich-based rendering helpers (optional extra)
    monitor.py              # reusable monitor logic (job/sweep/workflow)
    views.py                # table viewers (sql/trades/equity)
    dashboard.py            # aggregated dashboards (performance, comparisons)
```

### CLI additions (minimal, focused)

Extend `src/ctrader_orchestrator/cli.py` with:

- `report-metrics --job-id ...` (prints JSON summary, optionally writes to file)
- `portfolio-curve --job-ids ... --out-csv ... --out-svg ...`
- `workflow-run --manifest <jobs.jsonl> [--resume] [--retries N] [--continue-on-error]`
- `monitor-workflow --manifest <jobs.jsonl> [--ui auto|ansi|rich]` (progress + ETA + top performers)
- `monitor-sweep --strategy-id ... --build-id ... --scenario-id ... --params-jsonl ... [--ui auto|ansi|rich]`
- `monitor-job --job-id ... [--ui auto|ansi|rich]`

Additional “graphical CLI” commands (optional, but strongly recommended for research UX):

- `view-sql --query ... [--page-size N] [--ui auto|ansi|rich]`
- `dashboard [--since 24h] [--strategy-id ...] [--ui auto|ansi|rich]`
- `compare-jobs --job-ids a,b,c [--ui auto|ansi|rich]`
- `explore-sweep --strategy-id ... --build-id ... --scenario-id ... [--ui auto|ansi|rich]`
- `browse-registry [--ui auto|ansi|rich]`
- `analyze-artifacts [--ui auto|ansi|rich]`
- `view-trades --job-id ... [--ui auto|ansi|rich]`
- `view-equity --job-id ... [--ui auto|ansi|rich]`

Important: keep output machine-friendly:

- monitors are human-readable
- underlying workflow commands can always emit JSON (lines) for automation

---

## Canonical manifest format (replaces hardcoded shell scripts)

The missing “real usage” primitive is: **run a curated matrix** of jobs across markets and iterations.

Introduce a manifest file: `jobs.jsonl` (one JSON object per job unit).

Example line:

```json
{
  "label": "NAS100_SB iter2",
  "strategy_id": "tsmom_v1",
  "build_id": "262c7f4ed8e7",
  "scenario_id": "f9248b6e9027",
  "params_id": "ba3d539919d4"
}
```

Optional fields:

- `tags`: `["NAS100_SB", "iter2"]`
- `expected_total_jobs`: for progress displays
- `notes`: freeform

This manifest becomes the input to `workflow-run` and `monitor-workflow`, replacing:

- `research_log/tools/run_remaining_jobs.sh` (hardcoded IDs)
- ad-hoc “copy/paste job IDs into files”

---

## Phased implementation plan

### Phase 1 — Report metrics extraction (core, no new dependencies)

**Goal**: replace `research_log/tools/report_metrics.py` with a library module + CLI command.

- **Changes**:
  - Add `analysis/report_json.py`
    - `load_report_json(path: Path) -> dict`
    - strict-ish parsing with clear error messages (missing file, invalid JSON, missing keys)
  - Add `analysis/metrics.py`
    - `extract_report_metrics(report: dict, job_id: str) -> dict`
    - preserve the exact output fields currently used in `report_metrics.py`
  - Add CLI command `report-metrics`
    - `ctrader-orchestrator report-metrics --job-id <id> [--out <path>]`
    - uses `ArtifactPaths` to locate `<ARTIFACTS_ROOT>/jobs/<job_id>/raw/report.json`
  - **Files**:
    - `src/ctrader_orchestrator/analysis/report_json.py` (new)
    - `src/ctrader_orchestrator/analysis/metrics.py` (new)
    - `src/ctrader_orchestrator/analysis/__init__.py` (new)
    - `src/ctrader_orchestrator/cli.py` (add subcommand)
    - (docs) `core/documentation/LIBRARY.md` (add usage)
  - **Acceptance criteria**:
    - For any completed job directory with `report.json`, `report-metrics` outputs JSON equivalent to the existing script.
    - Works without DuckDB installed (no dependency on store).

---

### Phase 2 — Portfolio curve generator (core, no new dependencies)

**Goal**: replace `research_log/tools/portfolio_curve.py` with a library module + CLI command.

- **Changes**:
  - Add `analysis/portfolio.py`
    - `load_equity_points(report: dict) -> list[Point]`
    - `build_portfolio_curve(job_ids: list[str], artifacts_root: Path) -> ...`
    - `write_portfolio_csv(...)`, `write_portfolio_svg(...)`
    - keep the “forward-fill step function” logic (critical design choice)
  - Add CLI command `portfolio-curve`
    - `ctrader-orchestrator portfolio-curve --job-ids a,b,c --out-csv ... --out-svg ...`
  - **Files**:
    - `src/ctrader_orchestrator/analysis/portfolio.py` (new)
    - `src/ctrader_orchestrator/cli.py` (add subcommand)
    - (docs) `research_log/PORTFOLIO_CHART.md` can be simplified to call the new command
  - **Acceptance criteria**:
    - Produces the same CSV/SVG semantics as the current script for the same job_ids.
    - Handles missing/empty equity series with a clear error.

---

### Phase 3 — Core job summary table (optional but high leverage)

**Goal**: make ranking/querying robust even when `trades` are empty.

**Why (from real usage)**:

- best-per-market selection sometimes relies on `report.json` netProfit / equity, not closed trades
- `analyze-rank` core fallback currently uses `SUM(trades.pnl)` which can mis-rank “open PnL” runs

- **Changes**:
  - Extend DuckDB schema with a **core** table, e.g. `job_metrics`:
    - job_id, startingCapital, netProfit, `roi`, endingEquity, maxEquityDrawdownPercent, totalTrades, profitFactor, …
  - During `parse-job` / `run-job` ingestion:
    - parse `report.html` payload (already done) or `report.json`
    - `upsert` one row into `job_metrics`
  - Update `analyze-rank` fallback:
    - prefer `job_metrics.netProfit` (or `roi`) if present
    - fallback to `SUM(trades.pnl)` otherwise
  - **Files**:
    - `src/ctrader_orchestrator/store/schema.sql` (add table)
    - `src/ctrader_orchestrator/store/duckdb_store.py` (add `upsert_job_metrics`)
    - `src/ctrader_orchestrator/adapters/ctrader/ingest.py` (extract + store)
    - `src/ctrader_orchestrator/cli.py` (`cmd_analyze_rank` fallback improvement)
  - **Acceptance criteria**:
    - `analyze-rank` ranks “0 closed trades but positive netProfit” jobs correctly (based on job_metrics).

---

### Phase 4 — Workflow runner (manifest-driven, sequential, resume-capable)

**Goal**: replace `research_log/tools/run_remaining_jobs.sh` with a first-class core workflow primitive.

- **Changes**:
  - Add `workflow/manifest.py`
    - parse `jobs.jsonl` into typed objects
    - validate required fields + file existence in registry
  - Add `workflow/resume.py`
    - `is_job_complete(job_id)`: checks in order:
      1) `.RUN.OK` marker
      2) `report.json` exists
      3) `runs.status == 'ok'` (if DuckDB available)
  - Add `workflow/runner.py`
    - sequential loop over manifest jobs
    - for each job unit:
      - compute job_id deterministically (already possible)
      - if complete and `--resume`, skip run but ensure ingest is present (`parse-job`)
      - else cleanup job dir and call the existing run pipeline
      - retry once (or `--retries N`)
      - always log failures to `failures.jsonl`
    - optionally emit per-job metrics using Phase 1 `analysis.metrics`
  - Add CLI command `workflow-run`
  - **Important implementation constraint**:
    - Do **not** shell out to `python run_cli.py ...` from inside the library.
    - Reuse the existing internal functions (or refactor a thin “service layer”) so errors are exceptions and state is explicit.
  - **Files**:
    - `src/ctrader_orchestrator/workflow/{__init__.py,manifest.py,resume.py,runner.py}` (new)
    - `src/ctrader_orchestrator/cli.py` (add subcommand)
    - (docs) `documentation/LIBRARY.md` (add “manifest-driven workflows” section)
  - **Acceptance criteria**:
    - Can reproduce the behavior of `run_remaining_jobs.sh`:
      - resume completed jobs
      - delete and retry incomplete jobs
      - log failures and continue
      - emit per-job metrics JSON

---

### Phase 5 — CLI monitors (text-mode, no dependencies; optional Rich later)

**Goal**: turn the usefulness of `monitor_sweep.py` into official CLI commands.

- **Changes**:
  - Add `monitor-workflow --manifest jobs.jsonl`
    - progress bar, ETA, recent completed jobs, top performers (by netProfit/ROI)
    - data source: filesystem + DuckDB (if present)
  - Add `monitor-sweep` that mirrors `run-sweep` inputs
    - derive expected jobs from `params.jsonl` + scenario_id + build_id
    - show running/ok/error counts from DuckDB + markers
  - Add `monitor-job --job-id <id>`
    - show run status, last log lines, elapsed/ended timestamps
    - show “job summary” (metrics) if `report.json` is present
  - Optional: Rich-based UI behind an extra (e.g. `pip install -e ".[tui]"`).
    - UI policy:
      - default `--ui auto`:
        - use Rich if installed
        - otherwise fall back to ANSI rendering that mirrors `monitor_sweep.py`
  - **Files**:
    - `src/ctrader_orchestrator/cli.py` (new monitor commands)
    - `src/ctrader_orchestrator/tui/monitor.py` (new, shared monitor logic)
    - `src/ctrader_orchestrator/tui/ansi.py` (new, no dependencies)
    - optionally `src/ctrader_orchestrator/tui/rich_ui.py` (new, Rich helper)
    - `pyproject.toml` (optional dependency extra `tui` if adopting Rich)
  - **Acceptance criteria**:
    - Monitor works in a plain terminal, refreshes cleanly, and doesn’t require the user to parse JSON logs.
    - With Rich installed, the monitor uses tables/panels/progress bars for higher readability.

---

### Phase 6 — Research UX TUI suite (recommended, optional dependency)

**Goal**: add the most useful “graphical CLI” components from `core/documentation/CLI_GRAPHICAL_INTERFACES.md`, prioritizing the ones that materially improve research execution speed.

- **Scope (prioritized)**:
  - `view-sql` (formatted tables + pagination; dramatically improves day-to-day querying)
  - `dashboard` (success rates + best/worst + recent activity feed)
  - `compare-jobs` (side-by-side job summaries; useful for per-market selection)
  - `explore-sweep` (interactive filter/sort for a sweep; requires `job_metrics` for best UX)
  - `analyze-artifacts` (artifact storage breakdown; pairs with `clean`)
  - **Dependencies**:
    - Add an optional extra:
      - `tui`: `rich` (latest at install time via a `>=` constraint)
  - **Key technical dependency**:
    - For best results, Phase 6 should follow (or include) Phase 3 (`job_metrics`) so that:
      - dashboards and comparisons can use report-derived metrics even when `trades` are empty
      - sweep exploration can sort/filter by ROI/netProfit reliably
  - **Files**:
    - `src/ctrader_orchestrator/tui/views.py` (new)
    - `src/ctrader_orchestrator/tui/dashboard.py` (new)
    - `src/ctrader_orchestrator/cli.py` (add commands: view-sql, dashboard, compare-jobs, explore-sweep, analyze-artifacts)
    - `pyproject.toml` (add `[project.optional-dependencies]` for `tui`)
  - **Acceptance criteria**:
    - Each command has a clean ANSI fallback (non-interactive mode) and a Rich-enhanced mode.
    - All views are read-only and safe by default (same policy as `sql`).

---

## Documentation updates (keep it aligned with reality)

After Phases 1–4, update:

- `core/documentation/LIBRARY.md`
  - add:
    - `report-metrics`
    - `portfolio-curve`
    - `workflow-run` (manifest format + example)
    - monitoring commands
- `research_log/PORTFOLIO_CHART.md`
  - replace “use helper script” with “use core command”
- `research_log/FINAL_REPORT.md`
  - link to the new canonical commands for reproducibility

---

## Concrete “what stays in research_log” vs “what becomes core”

### Move into core (as library + CLI)

- `research_log/tools/report_metrics.py` → `ctrader_orchestrator.analysis.metrics` + `report-metrics`
- `research_log/tools/portfolio_curve.py` → `ctrader_orchestrator.analysis.portfolio` + `portfolio-curve`
- `research_log/tools/run_remaining_jobs.sh` → `ctrader_orchestrator.workflow.runner` + `workflow-run`
- `monitor_sweep.py` (pattern) → `monitor-*` CLI commands (generic, manifest-driven)

### Keep as research artifacts (but optionally refactor later)

- Deep strategy-specific analyses:
  - `analyze_sweep_results.py`, `analyze_market_conditions.py`, `analyze_2025_results.py`
- One-off orchestration scripts that predate current CLI:
  - `run_full_sweep_2024.py`, `run_sweep_sequential.py`

---

## Estimated effort (engineering time)

- **Phase 1**: 0.5–1 day
- **Phase 2**: 0.5–1 day
- **Phase 3** (optional DB table): 0.5–1 day
- **Phase 4**: 1–2 days
- **Phase 5**: 0.5–1 day (plain ANSI monitors)
- **Phase 6**: 1–3 days (Rich-based dashboards/viewers)

Total (recommended scope): **4–7 days**.
