# tsmom_v1

Time-series momentum **research strategy** with ATR-based sizing/stops.

## When to use
- Daily/intraday momentum research with a simple, risk-aware template.
- Portfolio-style experiments where you want a consistent schema across instruments.

## Parameters
See `tsmom_v1.cs` for the full list. Key knobs:
- Lookback: `LookbackBars`, `SignalThresholdPct`
- Risk: `RiskPerTradePct`, `AtrPeriod`, `StopAtrMult`, `TakeProfitAtrMult`
- Exits: `UseTrailingStop`, `TrailAtrMult`, `MaxHoldingBars`, `CloseOnNeutral`
- Ops: `MaxSpreadPips`, `MinBarsBetweenEntries`, `MaxVolumeInUnits`

## Example configs (2024)
- `research/shared/examples/tsmom_v1_2024/tsmom_v1_baseline_params.json`
- `research/shared/examples/tsmom_v1_2024/params_sweep_iter1.template.jsonl`
- `research/shared/examples/tsmom_v1_2024/scenario_*_d1_2024.json`

## How to run (copy/paste)

```bash
ARTIFACTS_ROOT="$PWD/research/workspaces/research_1/artifacts"

uv run python run_cli.py strategy-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id tsmom_v1 \
  --source-dir research/shared/strategies/tsmom_v1/tsmom_v1

uv run python run_cli.py build-dotnet \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id tsmom_v1 \
  --csproj research/shared/strategies/tsmom_v1/tsmom_v1/tsmom_v1.csproj \
  --configuration Release \
  --tfm net6.0 \
  --output-name tsmom_v1.algo
```

Then add params/scenario and run a job:

```bash
uv run python run_cli.py params-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id tsmom_v1 \
  --file research/shared/examples/tsmom_v1_2024/tsmom_v1_baseline_params.json

uv run python run_cli.py scenario-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --file research/shared/examples/tsmom_v1_2024/scenario_NAS100_SB_d1_2024.json

uv run python run_cli.py run-job \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id tsmom_v1 \
  --build-id <build_id> \
  --params-id <params_id> \
  --scenario-id <scenario_id> \
  --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac
```

