# cycle_004 — Do all 3 ideas and compare

This cycle implements and compares **three follow-up ideas** from cycle_003, evaluated on the same 10-day tick dataset.

## Inputs
- Tick job manifest: `simons_approach/cycle_002/manifests/tick_jobs_cycle_002.json`
- DuckDB source: `artifacts/results.duckdb` (table `plugin__tickcapture__ticks`)

## Opportunity definition (same for all policies)
Event timestamps are **threshold crossings** on a 5s move:
- Build 1s bars (forward-filled) from ticks.
- Compute `ret_5s` on mid.
- Trigger an opportunity when `abs(ret_5s)` crosses train-derived q90.
- Bucket the opportunity by train quantiles:
  - `medium` = q90..q95
  - `high`   = q95..q99
  - `extreme` >= q99

## Policies compared

All policies share the same opportunity timestamps and buckets; only the **direction** (or “no-trade”) differs.

- **baseline_fade**: fade for all buckets.
- **medium_follow_all**: medium follows, high/extreme fade (cycle_003 variant).
- **medium_follow_short_only**: medium follows only for horizons <= 900s, and is **no-trade** for horizons > 900s; high/extreme fade.
- **medium_follow_if_trend_high**: medium follows only when `trend_regime==3` (train-quantile trend), else medium fades; high/extreme fade.

## Control baseline (idea #3)

We also compute a direction-symmetric control stream:
- random timestamps in test days
- directions ±1

And report:
- **delta vs control**: `xEV(policy) - xEV(control)` per horizon/cost layer.

## Run

```bash
python3 simons_approach/cycle_004/run_cycle_004.py
```

## Outputs

Under `simons_approach/cycle_004/out/`:
- `xev_policy_summary.csv`
- `stability_policy_test.csv`
- `delta_policy_vs_baseline.csv`
- `delta_policy_vs_control.csv`
- `null_tests.json` (small, pre-selected contexts)
- `report.md`

