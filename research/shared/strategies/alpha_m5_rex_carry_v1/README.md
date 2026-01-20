# alpha_m5_rex_carry_v1

M5 alpha candidate (range-expansion / carry style).

This is an **exploration-stage** strategy: keep expectations modest and enforce baseline discipline + OOS quickly.

## How to run

```bash
ARTIFACTS_ROOT="$PWD/research/workspaces/research_1/artifacts"

uv run python run_cli.py strategy-add \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id alpha_m5_rex_carry_v1 \
  --source-dir research/shared/strategies/alpha_m5_rex_carry_v1/alpha_m5_rex_carry_v1

uv run python run_cli.py build-dotnet \
  --artifacts-root "$ARTIFACTS_ROOT" \
  --strategy-id alpha_m5_rex_carry_v1 \
  --csproj research/shared/strategies/alpha_m5_rex_carry_v1/alpha_m5_rex_carry_v1/alpha_m5_rex_carry_v1.csproj \
  --configuration Release \
  --tfm net6.0 \
  --output-name alpha_m5_rex_carry_v1.algo
```

