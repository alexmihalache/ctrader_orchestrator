# sma_crossover_v1

Simple SMA crossover **example strategy** used for end-to-end harness testing.

## When to use
- Smoke-test the orchestrator pipeline (register → build → params/scenario → run-job → query).
- Quick sanity check that cTrader CLI + ingestion is working.

## Parameters
See the cBot parameters in `sma_crossover_v1.cs`. Common knobs:
- `FastPeriod`, `SlowPeriod`
- `VolumeInUnits`
- `MaxSpreadPips`
- `MinBarsBetweenTrades`

Example params:
- `research/shared/examples/sma_crossover_params_v1.json`
- `research/shared/examples/sma_crossover_params_v2.json`
- Sweep: `research/shared/examples/sma_crossover_sweep.jsonl`

## How to run (copy/paste)

```bash
ARTIFACTS_ROOT="$PWD/research/workspaces/research_1/artifacts"

uv run python run_cli.py strategy-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id sma_crossover_v1 \
  --source-dir research/shared/strategies/sma_crossover_v1/sma_crossover_v1 \
  --plugin-id sma_crossover

uv run python run_cli.py build-dotnet \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id sma_crossover_v1 \
  --csproj research/shared/strategies/sma_crossover_v1/sma_crossover_v1/sma_crossover_v1.csproj \
  --configuration Release \
  --tfm net6.0 \
  --output-name sma_crossover_v1.algo

uv run python run_cli.py params-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id sma_crossover_v1 \
  --file research/shared/examples/sma_crossover_params_v1.json

uv run python run_cli.py scenario-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --file research/shared/examples/sma_crossover_scenario_v1.json

uv run python run_cli.py run-job \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id sma_crossover_v1 \
  --build-id <build_id> \
  --params-id <params_id> \
  --scenario-id <scenario_id> \
  --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac
```

