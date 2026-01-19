PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: DUCKDB_UI
TASKID: DUCKDB_UI-20260113-001-duckdb-webui-local-file-browser
SCID: 20260113-001
CPID-BASE: DUCKDB_UI-20260113-001-001

# Task objective
Local DuckDB Web UI for browsing/querying research `.duckdb` files (multi-file navigator, connect/disconnect, lock-aware, lightweight).

# Relevant state (only what this task needs)
- Research runs produce many local `.duckdb` files that are useful to inspect manually.
- We want a small local tool (not a heavy BI stack) with a modern light UI.

# Inputs
- Files:
  - Local `.duckdb` files under `research/` and `research/workspaces/.../artifacts/...` (varies by run).
- Assumptions:
  - Single-user local usage on macOS.
  - Server runs on localhost only.
  - Prefer read-only connections unless user explicitly opts into write mode.

# Outputs expected
- Files to change:
  - New project under `research/duckdb_ui/`
- Artifacts to produce:
  - A minimal run command, and a UI that can connect and execute queries.

# Evidence pointers (paths only)
- Logs: .cursor/project/tmp/agent/DUCKDB_UI/...
- Results: .cursor/project/docs/results/tracks/DUCKDB_UI/latest.md
- Checkpoints: .cursor/project/docs/context/tracks/DUCKDB_UI/checkpoints/...
- Decisions: .cursor/project/docs/DECISIONS.MD#...

