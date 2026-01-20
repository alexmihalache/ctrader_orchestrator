## Rollback guide: core/ + research/ restructure

This repo was restructured to introduce:
- `core/` (installable library + CLI)
- `research/` (multi-workspace scaffolding + auto-discovery catalog)
- root `pyproject.toml` for `uv` workspace membership

The intent was to keep rollback cheap and avoid moving large artifacts.

### What we did (high signal)

- Moved Python package and tests:
  - `src/ctrader_orchestrator/` → `core/src/ctrader_orchestrator/`
  - `tests/` → `core/tests/`
  - root `pyproject.toml` → `core/pyproject.toml`
- Added a compatibility symlink:
  - `src` → `core/src`
- Kept `.cursor/`, `docs/`, `tasks/`, `tmp/agent/` at repo root.
- Added `research/` scaffolding and introduced `research/workspaces/research_1/`.
- Moved research folders into the workspace and left root symlinks for compatibility:
  - `simons_approach` → `research/workspaces/research_1/simons_approach` (root `simons_approach` is now a symlink)
  - `research_log` → `research/workspaces/research_1/research_log` (root `research_log` is now a symlink)

### Rollback steps (restore old layout)

1) Remove the compatibility symlink:

```bash
cd <your_path>/ctrader_orchestrator
rm src
mkdir -p src
```

2) Move the core package back to the old location:

```bash
mv core/src/ctrader_orchestrator src/
```

3) Move tests back:

```bash
mv core/tests ./tests
```

4) Restore the old root pyproject:

```bash
mv core/pyproject.toml ./pyproject.toml
```

5) Remove the new scaffolding (optional):

```bash
rm -rf core research env
```

6) Remove the research workspace symlinks (optional; no data loss):

```bash
rm -f research/workspaces/research_1/artifacts
rm -f research/workspaces/research_1/simons_approach
rm -f research/workspaces/research_1/research_log
```

7) Restore moved research folders from the workspace back to root (optional):

```bash
rm -f simons_approach research_log
mv research/workspaces/research_1/simons_approach ./simons_approach
mv research/workspaces/research_1/research_log ./research_log
```

### Large files safety note

No DuckDB files or `artifacts/` content are moved by default in this refactor.
Large outputs remain in-place; new research workspaces can reference them via symlinks.

