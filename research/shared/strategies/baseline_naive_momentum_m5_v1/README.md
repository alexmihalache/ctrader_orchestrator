# baseline_naive_momentum_m5_v1

Baseline strategy: naive momentum on M5.

## When to use
- Baseline discipline comparisons (a “simple heuristic baseline”).
- Useful to detect when an alpha idea is just re-discovering trend/momentum.

## How to run

```bash
ARTIFACTS_ROOT="$PWD/research/workspaces/research_1/artifacts"

uv run python run_cli.py strategy-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id baseline_naive_momentum_m5_v1 \
  --source-dir research/shared/strategies/baseline_naive_momentum_m5_v1/baseline_naive_momentum_m5_v1

uv run python run_cli.py build-dotnet \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id baseline_naive_momentum_m5_v1 \
  --csproj research/shared/strategies/baseline_naive_momentum_m5_v1/baseline_naive_momentum_m5_v1/baseline_naive_momentum_m5_v1.csproj \
  --configuration Release \
  --tfm net6.0 \
  --output-name baseline_naive_momentum_m5_v1.algo
```

