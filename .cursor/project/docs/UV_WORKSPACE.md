## uv workspace (monorepo)

This repo is structured as a `uv` workspace:
- root `pyproject.toml` defines workspace membership
- `core/` is the installable library (`ctrader-orchestrator`)

### Create / sync the environment (one venv under `env/`)

```bash
cd <your_path>/ctrader_orchestrator
uv venv env/.venv --clear
# Make uv happy from any subdirectory: uv expects a project env at `.venv/`.
ln -sfn env/.venv .venv
uv sync
```

### Run the CLI without installing globally

```bash
cd <your_path>/ctrader_orchestrator
uv run python run_cli.py --help
```

### Install core in editable mode (optional)

If you want to use `pip` (e.g. without `uv`):

```bash
pip install -e core
```

### Run tests (dev extras)

```bash
cd <your_path>/ctrader_orchestrator
uv sync --extra dev
uv run python -m pytest -q core/tests
```

### Notebook usage (core as a library)

```bash
cd <your_path>/ctrader_orchestrator
uv run python -c "import ctrader_orchestrator; print(ctrader_orchestrator.__file__)"
```

### Running from a subdirectory (no activation)

If you're in e.g. `research/workspaces/research_1/simons_approach/`:

```bash
cd <your_path>/ctrader_orchestrator/research/workspaces/research_1/simons_approach
uv run python run_cycle_008.py
```

