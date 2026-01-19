TRK: DUCKDB_UI
TASKID: DUCKDB_UI-20260113-001-ctrader-harness-jobs-monitor-ui
SCID: 20260113-001

# Objective
Build a local UI (under `research/`) to monitor and explore cTrader harness jobs (ongoing and historical), using auto-discovery over a directory and artifact-first status (DB optional/enrichment only).

# Constraints / Non-goals
- Prefer artifact-first monitoring (logs/jsonl/configs) because DB-based CLI monitoring isn’t real-time reliable.
- DB enrichment is allowed, but must include the same DuckDB lock checks / safe connect/disconnect behavior as `research/duckdb_ui/`.
- Minimal diffs; avoid repo-wide refactors/formatting.

# Touchpoints (files/modules)
- `research/` (new UI / job discovery + views)
- `research/duckdb_ui/` (reuse/extend lock-aware DB features as needed)
- `research/workspaces/research_1/legacy_root_scripts/monitor_sweep.py` (reference behavior)
- `core/` (existing monitoring tools; identify reusable pieces)

# Acceptance criteria
- UI can auto-discover jobs under a user-provided root directory and show:
  - running jobs (with “what’s left to do” / progress signal where available)
  - historical jobs (what ran, results summary, configs/params)
- UI provides a job detail view with:
  - configs/params used (from artifacts if available)
  - links/paths to outputs (e.g., jsonl, logs, reports, artifacts)
  - results (artifact-first), with optional DB enrichment when available
- Any DuckDB connections used by the UI are lock-aware and safe (no wedging; clear error when locked; clean close on shutdown), matching the behaviors implemented in `research/duckdb_ui/`.

# Verification commands
- `uv run python research/duckdb_ui/server.py`
  - Success: server starts and UI loads; can point it at a job root directory and see discovered jobs.

# Stop criteria
- Stop once the UI can browse running + historical jobs with artifact-first status + job detail (configs/params/results), plus optional DuckDB enrichment with lock-aware handling.

