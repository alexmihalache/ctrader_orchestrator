PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: DUCKDB_UI
TASKID: DUCKDB_UI-20260113-001-ctrader-harness-jobs-monitor-ui
SCID: 20260113-001
CPID-BASE: DUCKDB_UI-20260113-001-002

# Task objective
Local UI to monitor/explore cTrader harness jobs (running + historical) via directory auto-discovery and artifact-first data, with optional DuckDB enrichment that is lock-aware.

# Relevant state (only what this task needs)
- Existing local DuckDB web UI work lives under `research/duckdb_ui/` and includes lock-aware DB handling that must be reused for any DB enrichment.
- Existing CLI monitoring in `core/` depends on DB connectivity and is not sufficient for real-time monitoring.
- Reference script to consult: `research/workspaces/research_1/legacy_root_scripts/monitor_sweep.py`.

# Inputs
- Files:
  - `research/duckdb_ui/` (lock checks / safe connect/disconnect patterns)
  - `core/` (existing monitor CLI patterns; DB assumptions)
  - `research/workspaces/research_1/**/out/` artifacts (e.g., jsonl, reports, logs, configs)
- Assumptions:
  - Job runs produce on-disk artifacts that can be used to infer status/results without DB.
  - The UI will need to handle large job counts (paging/filtering; directory scanning strategies).

# Outputs expected
- Files to change:
  - Likely `research/duckdb_ui/*` (extend routes/UI to include job monitor views) OR a new `research/<jobs_ui>/` module that reuses `duckdb_ui` backend pieces.
- Artifacts to produce:
  - Task checkpoints + evidence logs under `.cursor/project/tmp/agent/DUCKDB_UI/` as needed during runs.

# Evidence pointers (paths only)
- Logs: .cursor/project/tmp/agent/DUCKDB_UI/...
- Results: .cursor/project/docs/results/tracks/DUCKDB_UI/latest.md
- Checkpoints: .cursor/project/docs/context/tracks/DUCKDB_UI/checkpoints/...
- Decisions: .cursor/project/docs/DECISIONS.MD#... (filter [TRK: DUCKDB_UI])

