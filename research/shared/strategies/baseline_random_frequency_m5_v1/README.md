# baseline_random_frequency_m5_v1

Baseline strategy: random entry with controlled frequency on M5.

## When to use
- Baseline discipline comparisons for intraday alpha candidates.
- Sanity check that a “signal” isn’t just overfitting noise.

## Notes
This is intended to be **dumb** by design. Any alpha claim should beat this baseline after costs.

## How to run

```bash
ARTIFACTS_ROOT="$PWD/research/workspaces/research_1/artifacts"

uv run python run_cli.py strategy-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id baseline_random_frequency_m5_v1 \
  --source-dir research/shared/strategies/baseline_random_frequency_m5_v1/baseline_random_frequency_m5_v1

uv run python run_cli.py build-dotnet \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id baseline_random_frequency_m5_v1 \
  --csproj research/shared/strategies/baseline_random_frequency_m5_v1/baseline_random_frequency_m5_v1/baseline_random_frequency_m5_v1.csproj \
  --configuration Release \
  --tfm net6.0 \
  --output-name baseline_random_frequency_m5_v1.algo
```

