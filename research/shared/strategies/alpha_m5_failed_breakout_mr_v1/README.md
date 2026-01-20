# alpha_m5_failed_breakout_mr_v1

M5 alpha candidate (failed-breakout mean reversion).

This is an **exploration-stage** strategy: enforce baseline discipline and treat any edge as fragile until it survives OOS and cost sensitivity.

## How to run

```bash
ARTIFACTS_ROOT="$PWD/research/workspaces/research_1/artifacts"

uv run python run_cli.py strategy-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id alpha_m5_failed_breakout_mr_v1 \
  --source-dir research/shared/strategies/alpha_m5_failed_breakout_mr_v1/alpha_m5_failed_breakout_mr_v1

uv run python run_cli.py build-dotnet \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id alpha_m5_failed_breakout_mr_v1 \
  --csproj research/shared/strategies/alpha_m5_failed_breakout_mr_v1/alpha_m5_failed_breakout_mr_v1/alpha_m5_failed_breakout_mr_v1.csproj \
  --configuration Release \
  --tfm net6.0 \
  --output-name alpha_m5_failed_breakout_mr_v1.algo
```

