TRK: DUCKDB_UI
TASKID: DUCKDB_UI-20260113-001-duckdb-webui-local-file-browser
SCID: 20260113-001

# Objective
Add a lightweight local Web UI under `research/` to browse multiple local DuckDB files, connect/disconnect, run SQL queries, and display results.

# Constraints / Non-goals
- Keep dependencies minimal (avoid heavy frameworks and large dependency trees).
- No dark mode (modern light theme only).
- Local-only tooling (no auth/multi-user/remote hosting requirements).
- Do not modify existing research pipelines unless required for integration.

# Touchpoints (files/modules)
- `research/duckdb_ui/` (new: backend + frontend)
- `.cursor/project/docs/context/tracks/DUCKDB_UI/` (this task record)

# Acceptance criteria
- UI lets me add/browse/select multiple `.duckdb` files and shows them in a navigator.
- UI can connect to a selected DB read-only by default; shows connection status and lock status.
- UI can run ad-hoc SQL and render tabular results (with row/column counts).
- On-screen disconnect button cleanly releases resources.
- Server/UI shutdown cleans up active connections/locks owned by the process.

# Verification commands
- (TBD once scaffolded; will include a local run command and a minimal smoke query against a sample `.duckdb`.)

# Stop criteria
- Stop once the above acceptance criteria are met and the project can be run locally with a single command (documented).

