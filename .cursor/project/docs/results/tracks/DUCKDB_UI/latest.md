TRK: DUCKDB_UI
Last updated: 2026-01-13

# DuckDB UI + Jobs/Manifest UI — review (code, UX, functional)

Scope of this review:
- **Fully reviewed**: `research/duckdb_ui/server.py` + `research/duckdb_ui/duckdb_ui/static/*`
- **Partially reviewed (interface-level only)**: job artifact conventions under `research/workspaces/research_1/artifacts/` and manifest formats (`jobs_*.jsonl`)
- **Not fully reviewed**: the broader `core/` package and other research tooling (would require a separate pass)

## Executive summary
- **Strengths**: lock-aware DuckDB connect (including snapshot-open), strong path sandboxing, artifact-first job status, and a functional manifest table with metrics + drill-down.
- **Main risks**: performance scaling (large artifacts/jobs + large manifests), unsafe broad file-serving within allowed roots, and maintainability (everything in one large server + one large JS file).
- **UX**: the manifest table + detail split is now viable, but the UI still needs guardrails for persisted state, less polling work, and keyboard/navigation/accessibility improvements.

## What works well (keep)
- **Path sandboxing** via `_safe_resolve_path()` + `_is_within_roots()` reduces accidental access outside `DUCKDB_UI_ROOTS`.
- **DuckDB lock handling**:
  - `/api/db/probe` + “open snapshot if locked” behavior in `DuckDbUiState` is a pragmatic way to keep the UI usable during writes.
  - Connection cleanup on disconnect + shutdown reduces self-inflicted locking.
- **Artifact-first job status**:
  - Uses `.RUN.START`, `.RUN.OK`, and `report.json` presence as a DB-free source of truth.
- **Manifest flow**:
  - Paged read of `jobs_*.jsonl` and deterministic `job_id` derivation enables “what ran / what remains” without DB.

## Critical issues / fixes (priority 0–1)
### P0 — File-serving is too permissive within allowed roots
Current behavior:
- `/api/jobs/file?path=...` will serve **any file** under allowed roots (default includes `research/`).
Risk:
- Accidental exposure of sensitive local files (credentials, secrets, private notes) if they reside under allowed roots.
Fix options:
- **Restrict** `/api/jobs/file` to files under:
  - selected `artifacts_root`, and/or
  - selected job raw dir (`artifacts/jobs/<job_id>/raw/`)
- Add an **allowlist of extensions** for viewing (`.html`, `.json`, `.log`, `.txt`, `.csv`) and require explicit `download=1` for other types.
- Consider changing defaults: allowed roots should be **`research/workspaces/*/artifacts` only** unless explicitly widened.

### P1 — Large-file memory usage in `/api/jobs/file`
Current behavior:
- `Handler._send_file()` reads the entire file into memory (`path.read_bytes()`).
Risk:
- Large logs / reports can cause high memory usage or slow UI.
Fix options:
- Stream responses in chunks (read in blocks) instead of loading whole file.
- Add `Range` support (partial reads) for logs.
- Add a max size threshold (e.g., refuse to inline-view files > N MB; require download).

### P1 — Polling can do heavy work repeatedly
Current behavior:
- JS uses a 5s interval which can call summary/overview and job refresh.
Risk:
- For big manifests, repeated full-file scans can be expensive.
Fix options:
- Pause polling when:
  - Jobs tab isn’t active
  - no manifest is loaded
  - tab isn’t visible (`document.visibilityState`)
- Debounce search input.
- Cache manifest-derived results server-side by `(manifest_path, mtime, artifacts_root)` with a short TTL.

## Performance & scalability (priority 1–2)
### Hot paths to optimize
- `/api/jobs/recent`:
  - iterates all job dirs and sorts by mtime; may become slow with tens of thousands of jobs.
  - improvement: keep only top N via `heapq.nlargest` or incremental top-N while scanning.
- `/api/jobs/headlines`:
  - reads and JSON-parses `report.json` for up to 1000 jobs; expensive.
  - improvement: compute/store a small `headline.json` alongside each job on completion, or use DuckDB when available (read-only query) to fetch metrics.
- Manifest summary/overview endpoints:
  - scan the full manifest every time; can be costly for huge manifests.
  - improvement: incremental caching + only scan until enough items for lists (running/errors/remaining) if counts are the main need.

## Functional correctness notes
- **Job ID computation** is reimplemented in `server.py`.
  - risk: drift if core hashing changes.
  - improvement: extract shared hashing logic into a tiny `ctrader_orchestrator_ids.py` module and import from both, or add a test that validates IDs against `core/src/ctrader_orchestrator/core/ids.py`.
- **Stalled detection** uses mtimes only:
  - can misclassify if logs are buffered or written infrequently.
  - improvement: include file size deltas (store last seen size per job in memory; compare across polls).

## UX review (priority 2)
### What’s good now
- Manifest table with metrics + clickable drill-down is the right model.
- Collapsing Remaining prevents sidebar domination.
- Resizer and persisted height improves operator workflow.

### Remaining UX issues / ideas
- **Keyboard navigation**:
  - j/k to move rows, Enter to open, Space to toggle checkbox.
- **Visible “selected job” context**:
  - keep job_id + label sticky in the detail header.
- **Clearer state**:
  - explicit “Manifest loaded” header and a “Clear manifest” button.
- **Selection semantics**:
  - provide “Only selected” toggle so triage sets don’t get lost when filters change.
- **Avoid scroll traps**:
  - ensure only the table area scrolls for long manifests; keep chips/filters fixed.

## Maintainability (priority 2–3)
- `server.py` is now doing routing, state, locking, job parsing, and UI file serving in one file.
  - improvement: split into `server_state.py`, `routes_duckdb.py`, `routes_jobs.py`, `fs_sandbox.py`.
- `app.js` is a monolith with many responsibilities.
  - improvement: split into modules or at least section it into “duckdb”, “jobs table”, “job detail”, “layout”.
- Add lightweight automated checks:
  - `python -m py_compile research/duckdb_ui/server.py`
  - a small unit test for `_compute_job_id` compatibility and for path sandboxing.

## Documentation gaps
- `README.md` describes DuckDB browsing but not the Jobs/Manifest UI.
  - improvement: add a “Jobs tab” section with:
    - how to point to artifacts root
    - how manifests are expected to look (`jobs_*.jsonl`)
    - what “missing/running/error” means

## Suggested roadmap (pragmatic)
### Next (high value, low risk)
1) Restrict `/api/jobs/file` scope + extension allowlist.
2) Stream file responses (or cap inline sizes).
3) Add server-side caching for manifest summary/overview.
4) Pause polling when tab isn’t active / visible.

### Later (bigger improvements)
1) Precompute job headline metrics at job completion (`headline.json`) to avoid parsing huge report.json repeatedly.
2) Add keyboard navigation + “Only selected” mode.
3) Split server/frontend into smaller modules.

## Verification commands
- `uv run python -m py_compile research/duckdb_ui/server.py`
- `uv run python research/duckdb_ui/server.py`

Artifacts (paths only):
- .cursor/project/tmp/agent/DUCKDB_UI/last_cmd.log

Related checkpoint:
- .cursor/project/docs/context/tracks/DUCKDB_UI/checkpoints/DUCKDB_UI-20260113-001-002.md

