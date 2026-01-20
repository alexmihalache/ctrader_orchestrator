PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: DUCKDB_UI
SCID: 20260115-001
CPID: DUCKDB_UI-20260115-001-001

# Objective
Build a local UI to monitor and explore cTrader harness jobs (ongoing + historical) with directory auto-discovery, artifact-first status/results, and optional DuckDB enrichment with lock-aware handling. Also provide a Docs view to render research Markdown from disk.

# Non-negotiables
- execution-first
- minimal diffs
- long outputs -> tmp/agent/DUCKDB_UI/
- summaries -> docs/results/tracks/DUCKDB_UI/latest.md

# Current status
- Implemented Jobs UI (artifact-first + optional DuckDB enrichment) in `research/duckdb_ui`.
- Implemented Docs (Markdown) UI with tree discovery + safe rendering.

# Next actions
1) (Optional) Improve Markdown rendering (syntax highlighting / math) while keeping safe-by-default behavior.
2) (Optional) Add a dedicated `/api/md/asset` endpoint with an explicit allowlist (instead of reusing `/api/jobs/file`).

# Verification (minimum)
- Command:
  - `uv run python research/duckdb_ui/server.py`
- Success criteria:
  - Server starts and UI loads; user can point it at a job root directory and see discovered jobs.

# Stop criteria
- Stop once the UI supports running + historical job browsing with artifact-first status/results/configs, plus optional DuckDB enrichment with lock-aware handling.

# Pointers
- Task folder: tasks/tracks/DUCKDB_UI/DUCKDB_UI-20260113-001-ctrader-harness-jobs-monitor-ui/
- Latest checkpoint: docs/context/tracks/DUCKDB_UI/checkpoints/DUCKDB_UI-20260115-001-001.md
- Latest results: docs/results/tracks/DUCKDB_UI/latest.md
- Decisions: docs/DECISIONS.MD (filter [TRK: DUCKDB_UI])
- Tasks: tasks/tracks/DUCKDB_UI/

