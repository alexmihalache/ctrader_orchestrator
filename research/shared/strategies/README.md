# Shared strategies (cTrader cBots)

This directory is the **durable source of truth** for the strategy code that the orchestrator runs.

- Strategy code: `research/shared/strategies/<strategy_id>/<strategy_id>/*.cs|*.csproj`
- Strategy registry (structured): `research/shared/strategies/STRATEGIES.yml`

## Quick lookup

- **Registry**: see `STRATEGIES.yml` for a structured inventory (kind, purpose, plugin, paths).
- **Docs**: each strategy should have `research/shared/strategies/<strategy_id>/README.md`.

Conventions (to reduce conflicts when multiple tracks/agents are active):
- Prefer **minimal diffs**.
- When adding strategies, append entries to `STRATEGIES.yml` (don’t reorder the entire file).

## How to run an existing strategy (copy/paste)

Assumptions:
- You have `uv` set up (`docs/UV_WORKSPACE.md`).
- You have local credentials in repo root `.env` (template: `env/examples/env_credentials_only.example`).

From repo root:

```bash
ARTIFACTS_ROOT="$PWD/research/workspaces/research_1/artifacts"

# Register the strategy (once per artifacts root)
uv run python run_cli.py strategy-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id <strategy_id> \
  --source-dir "research/shared/strategies/<strategy_id>/<strategy_id>" \
  --plugin-id <plugin_id_or_omit>

# Build (creates build_id; copies .algo into $ARTIFACTS_ROOT/builds/...)
uv run python run_cli.py build-dotnet \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id <strategy_id> \
  --csproj "research/shared/strategies/<strategy_id>/<strategy_id>/<strategy_id>.csproj" \
  --configuration Release \
  --tfm net6.0 \
  --output-name "<strategy_id>.algo"

# Add params + scenario (see research/shared/examples/ for ready-to-use examples)
uv run python run_cli.py params-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id <strategy_id> \
  --file <params.json>

uv run python run_cli.py scenario-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --file <scenario.json>

# Run
uv run python run_cli.py run-job \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id <strategy_id> \
  --build-id <build_id> \
  --params-id <params_id> \
  --scenario-id <scenario_id> \
  --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac
```

## How to create a new strategy (durable workflow)

### 1) Choose an ID + folder layout

- Pick `strategy_id` (lowercase, underscores): e.g. `alpha_m5_my_idea_v1`
- Create:
  - `research/shared/strategies/<strategy_id>/<strategy_id>/<strategy_id>.cs`
  - `research/shared/strategies/<strategy_id>/<strategy_id>/<strategy_id>.csproj`
  - `research/shared/strategies/<strategy_id>/README.md`

### 2) Scaffold the C# robot

You can use the Cursor command `/research/scaffold_cbot` to generate a lean `.cs` file (you still need to place it under the folder layout above).

### 3) Add it to the registry

- Add an entry to `research/shared/strategies/STRATEGIES.yml` (append-only style).
- Keep the `README.md` alongside the strategy describing purpose + params + run instructions.

### 4) Run it through the orchestrator

Follow the “How to run” steps above:
- `strategy-add` → `build-dotnet` → `params-add`/`scenario-add` → `run-job` / `run-sweep`

## Where examples live

- `research/shared/examples/`: example params + scenarios + sweeps for the CLI.
- `core/documentation/LIBRARY.md`: CLI cookbook and monitoring tools.

