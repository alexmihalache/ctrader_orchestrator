# DuckDB UI (local)

Lightweight local Web UI for browsing and querying DuckDB (`.duckdb`) files produced by research runs.

## Goals
- Browse and select multiple local DuckDB files
- Connect/disconnect (read-only by default)
- Detect “locked / cannot open” and show the error
- Run ad-hoc SQL and render results
- Cleanly close connections on disconnect and server shutdown
- Browse artifacts manifests + inspect jobs
- Render research Markdown from disk (Docs tab)

## Run
From repo root:

```bash
source env/.venv/bin/activate
python research/duckdb_ui/server.py
```

Then open `http://127.0.0.1:8015/`.

## Config
- `DUCKDB_UI_PORT`: port (default `8015`)
- `DUCKDB_UI_HOST`: bind host (default `127.0.0.1`)
- `DUCKDB_UI_ROOTS`: comma-separated allowed roots for browsing (default: `research/` and `research/workspaces/` under this repo)

## Docs (Markdown viewer)
- Auto-discovery is rooted in a selected directory under `DUCKDB_UI_ROOTS`.
- Backend endpoints:
  - `GET /api/md/tree?root=...`: returns a capped directory tree of `*.md` files
  - `POST /api/md/render {path}`: renders markdown to HTML (raw HTML disabled)

