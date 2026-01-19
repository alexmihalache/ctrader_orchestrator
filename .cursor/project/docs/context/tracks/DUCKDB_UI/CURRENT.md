PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: DUCKDB_UI
SCID: 20260113-001
CPID: DUCKDB_UI-20260113-001-002

# Objective
Build a local UI to monitor and explore cTrader harness jobs (ongoing + historical) with directory auto-discovery, artifact-first status/results, and optional DuckDB enrichment with lock-aware handling.

# Non-negotiables
- execution-first
- minimal diffs
- long outputs -> .cursor/project/tmp/agent/DUCKDB_UI/
- summaries -> .cursor/project/docs/results/tracks/DUCKDB_UI/latest.md

# Current status
- Task record created; implementation not started.

# Next actions
1) Review `legacy_root_scripts/monitor_sweep.py` and identify which on-disk artifacts can drive real-time + historical job status without DB.
2) Design a minimal UI/route structure for job list + job detail + artifact viewers, then layer DuckDB enrichment using the existing lock-aware patterns from `research/duckdb_ui/`.

# Verification (minimum)
- Command:
  - `uv run python research/duckdb_ui/server.py`
- Success criteria:
  - Server starts and UI loads; user can point it at a job root directory and see discovered jobs.

# Stop criteria
- Stop once the UI supports running + historical job browsing with artifact-first status/results/configs, plus optional DuckDB enrichment with lock-aware handling.

# Pointers
- Task folder: .cursor/project/tasks/tracks/DUCKDB_UI/DUCKDB_UI-20260113-001-ctrader-harness-jobs-monitor-ui/
- Latest checkpoint: .cursor/project/docs/context/tracks/DUCKDB_UI/checkpoints/DUCKDB_UI-20260113-001-002.md
- Latest results: .cursor/project/docs/results/tracks/DUCKDB_UI/latest.md
- Decisions: .cursor/project/docs/DECISIONS.MD (filter [TRK: DUCKDB_UI])
- Tasks: .cursor/project/tasks/tracks/DUCKDB_UI/

