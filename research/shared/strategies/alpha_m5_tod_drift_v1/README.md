# alpha_m5_tod_drift_v1

Intraday M5 micro-alpha candidate: trade a single UTC time bucket (buy/sell), flat outside the bucket.

## When to use
- Fast exploration of “time-of-day drift” hypotheses.
- Clean baseline comparisons: one bucket, one trade per bucket, explicit session boundary.

## Parameters
See `alpha_m5_tod_drift_v1.cs`. Key knobs:
- `Direction` (Buy/Sell)
- `BucketStartMinuteUtc`, `BucketEndMinuteUtc`
- Session boundary (`SessionBoundaryHourUtc`, `SessionBoundaryMinuteUtc`)
- `NoTradeMinutesBeforeBoundary`
- `MaxSpreadPips`, `VolumeInUnits`

## How to run

```bash
ARTIFACTS_ROOT="$PWD/research/workspaces/research_1/artifacts"

uv run python run_cli.py strategy-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id alpha_m5_tod_drift_v1 \
  --source-dir research/shared/strategies/alpha_m5_tod_drift_v1/alpha_m5_tod_drift_v1

uv run python run_cli.py build-dotnet \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id alpha_m5_tod_drift_v1 \
  --csproj research/shared/strategies/alpha_m5_tod_drift_v1/alpha_m5_tod_drift_v1/alpha_m5_tod_drift_v1.csproj \
  --configuration Release \
  --tfm net6.0 \
  --output-name alpha_m5_tod_drift_v1.algo
```

