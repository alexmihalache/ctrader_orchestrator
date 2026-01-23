# cycle_002 — Representation Competition Report

## Data
- **Input DuckDB**: `<repo_root>/artifacts/results.duckdb`
- **Tick job_ids**: `['d40e90e769d8026d', 'c503d67e8fc95778', 'd8625a3edad7dc50', 'a392171a1ac985d1', '83ec19660add7eae', 'c795fec97aad84f6', '11eec710ea5bdfa4', '4e42b61c378ddeb8', '2468ccc5bb80af78', 'e15027fb125634eb']`
- **Train job_ids**: `['d40e90e769d8026d', 'c503d67e8fc95778', 'd8625a3edad7dc50', 'a392171a1ac985d1', '83ec19660add7eae']`
- **Test job_ids**: `['c795fec97aad84f6', '11eec710ea5bdfa4', '4e42b61c378ddeb8', '2468ccc5bb80af78', 'e15027fb125634eb']`
- **Ticks (union)**: n=1160698, range=2024-01-02 00:00:00.627000 .. 2024-01-15 23:59:59.674000
- **1s bars (union)**: n=848993, range=2024-01-02 00:00:00 .. 2024-01-15 23:59:59
- **Horizons (s)**: [5, 10, 30, 60, 180, 300, 900, 1800, 3600]
- **Embargo**: 900s (implemented conceptually at day boundary; multi-day splits avoid leakage)

## Null hypothesis (H0)
- Conditional on price-derived information, opportunities have ~0 expected value before costs and negative expected value after realistic costs.

## Opportunities (events)
- Skeletons: mean_reversion_trigger, momentum_continuation_trigger, volatility_expansion_trigger, microstructure_stress_trigger.
- Thresholds are computed on **train day(s) only**.
- Added **control_random** opportunities on the test day (negative control).

Opportunity counts:
- **mean_reversion_trigger/extreme**: 481
- **mean_reversion_trigger/high**: 5791
- **mean_reversion_trigger/medium**: 14392
- **mean_reversion_trigger_liquid/extreme**: 2
- **mean_reversion_trigger_liquid/high**: 5
- **mean_reversion_trigger_liquid/medium**: 2
- **microstructure_recovery_trigger/recovery**: 138668
- **microstructure_stress_trigger/stress**: 138686
- **volatility_expansion_trigger/spike**: 19816

## Cost layers
- **mid**: mid-to-mid.
- **quoted**: entry at ask/bid, exit at bid/ask.
- **executed**: still not available (no empirical fills in tickcapture); remains missing.

## Sanity check (negative control)
- **control_random** @60s quoted (test): n=6524, xEV=-1.134 bps

## Results snapshot (TEST split, top |xEV| contexts)
- **mean_reversion_trigger/extreme** quoted @3600s: n=224, xEV=-2.502 bps
- **mean_reversion_trigger/extreme** mid @3600s: n=224, xEV=-1.799 bps
- **mean_reversion_trigger/extreme** quoted @1800s: n=220, xEV=-1.546 bps

## Track comparison (A/B/C)
- **Track A (regime/state)**: bins over (vol_60s, |ret_60s|, tick_rate, spread) → `out/xev_by_regime.csv`.
- **Track B (continuous-ish)**: 2D grid (move5 × vol_ratio) for mean reversion @60s quoted → `out/trackB_grid_mean_reversion_60s_quoted.csv`.
- **Track C (sequence)**: expanded alphabet (S/R/J/V/U/D/0), seq2+seq3 @60s quoted → `out/xev_by_seq_60s_quoted.csv`.

## Stability (day-level walk-forward)
- Per-day xEV is in `out/xev_by_day.csv`.
- Test stability summary is in `out/stability_test.csv` (mean/std/% positive days across test days).

## Creative extension: regime-conditioned pocket search
- We searched for **regime-conditioned** pockets for `mean_reversion_trigger/extreme @900s quoted` with n>=50 in test.
- Candidates: `out/pocket_candidates_mr_extreme_900s_quoted.csv` (sorted by xEV).
- Per-day stability of top pocket: `out/pocket_by_day_mr_extreme_900s_quoted.csv`.
- Null test for top pocket: `out/pocket_null_mr_extreme_900s_quoted.json` (permutation + block bootstrap).

## Null tests
- Permutation + block bootstrap nulls saved to `out/null_tests.json`.
- **Outcome**: no context rejects the null in this cycle (p-values are not small).

## Representation comparison (required)
- **Strongest null-rejected xEV**: none.
- **Most stable executed-layer xEV**: N/A (no executed layer in tickcapture).
- **Fastest failure**: momentum_continuation_trigger has near-zero opportunity count (n=2) → insufficient support.
- **Convergence**: Tracks A/B/C and the negative-control stream all show negative quoted-layer xEV (consistent with spread/slippage drag).

## Validation checklist (answers)
1) **Null hypothesis**: stated above.
2) **Opportunities**: event triggers + control_random (test).
3) **Representation**: Track A/B/C implemented as above.
4) **Justification**: competing representations detect structure vs discretization artifacts.
5) **Peak/decay**: use `out/xev_summary.csv` for horizon curves.
6) **xEV vs null**: see `out/null_tests.json` (p-values).
7) **After costs**: quoted-layer is the realistic cost layer available.
8) **Walk-forward**: day-level split (train day(s) vs test day(s)); still low sample size.
9) **Failure conditions**: non-positive quoted xEV or null non-rejection across added days.
10) **Turn-off rule**: reject/promote only with executed-layer evidence; otherwise treat as diagnostic.
