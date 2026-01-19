# research/catalog/

Auto-discovery index for `research/workspaces/*`.

## Source of truth

Each workspace must provide:

- `research/workspaces/<workspace>/context/EXPORT.json`

That file is the **only** thing scanned for discovery.

## Rebuild

```bash
python3 research/catalog/rebuild_catalog.py
```

Outputs:
- `research/catalog/INDEX.jsonl` (generated; ignored by git)
- `research/catalog/exports/*.json` (generated; ignored by git)

## Create a new workspace

```bash
python3 research/catalog/new_workspace.py research_2
python3 research/catalog/rebuild_catalog.py
```
