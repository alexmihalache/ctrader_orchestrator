# research/

This directory is intended to hold **multiple research workspaces** (e.g. `research_1`, `research_2`, ...),
each with its own `artifacts/` output root to keep experiments isolated.

## Structure

- `research/workspaces/<workspace>/`
  - `context/EXPORT.json`: the small “context interface” used for cross-workspace discovery
  - `artifacts/`: generated outputs (ignored by git; can be large)

- `research/catalog/`
  - `rebuild_catalog.py`: scans `workspaces/*/context/EXPORT.json` and generates an index

## Catalog rebuild

```bash
python3 research/catalog/rebuild_catalog.py
```

