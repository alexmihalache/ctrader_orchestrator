# Results — info-theory screening (NAS100_SB, M5)

## Executive summary
- What was tested:
  - Information-style screening of candidate features using null-calibrated MI proxy + stability + VOI proxy.
- Verdict (Exploratory / Promising / Robust / Production-grade): **Exploratory** (screening only; some candidates confirm on OOS1, but nothing is monetized yet).

## Ranking table (30–50 features)
Scoring details:
- **Proxy info score**: discretized MI proxy with block-permutation null calibration; we report **`mi_z`** per split (IS/OOS1/OOS2).
  - Bins: 10 (fit on IS, applied to OOS)
  - Null: block permutation size=48 bars, permutations=200
- **Stability across time buckets**: monthly MI CV (lower is better), reported as `*_mi_month_cv`.
- **VOI proxy**: naive z-score policy on IS only (see `run_screen.py` docstring); reported as `voi_proxy` (very small values; use for ranking/triage only).

Full table (43 features) is in:
- `research/experiments/EXP-20260119-004/artifacts/feature_screen_rankings.csv`

Top candidates that *do* confirm on OOS1 (by positive `mi_z_oos1` and low rank drift):
- `roll_high_50_dist_atr14` (OOS1 positive; low rank drift)
- `mom_20`
- `logret_12`
- `gap_norm_atr14` (note: raw `gap` itself is negative on OOS1)

#### Full ranking table (IS-sorted)
| feature_id              | family     |   mi_z |   mi_z_oos1 |   mi_z_oos2 |   is_mi_month_cv |   oos1_mi_month_cv |   voi_proxy |   rank_delta_abs_is_oos1 |
|:------------------------|:-----------|-------:|------------:|------------:|-----------------:|-------------------:|------------:|-------------------------:|
| gap                     | gap        |  3.023 |      -0.714 |      -0.302 |            0.653 |              0.408 |           0 |                       31 |
| sma20_slope_6_atr14     | trend      |  2.839 |      -0.134 |       0.084 |            0.647 |              0.314 |           0 |                       18 |
| logret_12               | returns    |  1.028 |       0.665 |       0.997 |            0.336 |              0.262 |          -0 |                        7 |
| gap_norm_atr14          | gap        |  0.943 |       0.589 |      -1.078 |            0.334 |              0.344 |           0 |                        7 |
| price_vs_sma50_atr14    | trend      |  0.815 |      -1.239 |       0.321 |            0.179 |              0.057 |           0 |                       36 |
| range_std_50            | volatility |  0.56  |      -1.12  |      -0.502 |            0.077 |              0.113 |           0 |                       31 |
| roll_high_50_dist_atr14 | trend      |  0.549 |       0.818 |       1.822 |            0.261 |              0.284 |          -0 |                        1 |
| wick_total_frac_range   | shape      |  0.463 |      -1.623 |      -0.47  |            0.256 |              0.447 |           0 |                       35 |
| day_of_week             | calendar   |  0.334 |      -0.925 |      -0.195 |            0.695 |              0.724 |         nan |                       26 |
| sma50_slope_12_atr14    | trend      |  0.265 |      -0.039 |       3.483 |            0.329 |              0.432 |           0 |                        8 |
| logret_3                | returns    |  0.202 |      -1.376 |       1.527 |            0.594 |              0.302 |           0 |                       31 |
| signed_vol              | volume     |  0.156 |      -0.636 |       0.149 |            0.182 |              0.427 |           0 |                       16 |
| sma_50                  | trend      |  0.152 |      -0.167 |      -0.812 |            0.496 |              1.06  |          -0 |                        9 |
| logret_6                | returns    |  0.114 |      -0.924 |      -1.22  |            0.437 |              0.57  |           0 |                       20 |
| mom_20                  | returns    |  0.113 |       0.957 |       0.923 |            0.218 |              0.466 |           0 |                       10 |
| body                    | shape      |  0.107 |      -0.427 |       0.28  |            0.931 |              0.239 |           0 |                        8 |
| wick_imbalance          | shape      | -0.011 |      -0.678 |      -0.17  |            0.224 |              0.324 |          -0 |                       12 |
| ret_pos_runlen_20       | returns    | -0.048 |      -0.151 |      -0.095 |            0.727 |              0.336 |           0 |                        3 |
| vol_z_50                | volume     | -0.049 |      -1.223 |      -0.069 |            0.461 |              0.595 |          -0 |                       21 |
| sma_20                  | trend      | -0.067 |      -0.086 |       1.778 |            0.163 |              1.124 |           0 |                        1 |
| price_vs_sma20_atr14    | trend      | -0.244 |       0.292 |       0.053 |            0.537 |              0.327 |           0 |                        8 |
| atr_50                  | volatility | -0.33  |      -0.828 |      -0.262 |            0.565 |              0.584 |          -0 |                       11 |
| upper_wick              | shape      | -0.334 |      -0.573 |      -0.5   |            0.433 |              0.52  |           0 |                        4 |
| tr                      | volatility | -0.399 |       0.184 |       0.783 |            0.356 |              0.228 |           0 |                        8 |
| range_per_vol           | volume     | -0.42  |       1.156 |       1.338 |            0.465 |              0.47  |           0 |                       24 |
| logret_1                | returns    | -0.513 |      -0.468 |       0.299 |            0.807 |              0.325 |           0 |                        1 |
| close_to_high_frac      | shape      | -0.566 |       0.843 |       1     |            0.624 |              0.411 |          -0 |                       20 |
| vol_per_range           | volume     | -0.582 |       0.745 |       1.232 |            0.488 |              0.489 |          -0 |                       19 |
| range_norm_close        | shape      | -0.589 |      -0.472 |       0.834 |            0.3   |              0.254 |           0 |                        3 |
| range                   | shape      | -0.641 |       0.162 |       1.06  |            0.281 |              0.174 |           0 |                       13 |
| ret_std_14              | returns    | -0.671 |       0.428 |      -0.454 |            0.19  |              0.511 |          -0 |                       19 |
| rv_14                   | volatility | -0.703 |       1.075 |      -0.635 |            0.133 |              0.59  |          -0 |                       30 |
| clv                     | shape      | -0.703 |       1.065 |       1.002 |            0.609 |              0.407 |           0 |                       30 |
| close_to_low_frac       | shape      | -0.746 |       1.035 |       0.933 |            0.6   |              0.418 |           0 |                       30 |
| log_vol                 | volume     | -0.757 |      -0.946 |       0.342 |            0.136 |              0.492 |           0 |                        1 |
| lower_wick              | shape      | -0.872 |      -0.685 |       1.296 |            0.174 |              0.451 |           0 |                        6 |
| body_abs                | shape      | -0.948 |      -0.326 |       0.785 |            0.651 |              0.231 |          -0 |                       14 |
| body_frac_range         | shape      | -0.983 |      -0.701 |       0.843 |            0.383 |              0.391 |           0 |                        7 |
| gap_abs_norm_atr14      | gap        | -1.037 |      -1.128 |       0.003 |            0.361 |              0.246 |           0 |                        1 |
| roll_low_50_dist_atr14  | trend      | -1.046 |       0.949 |      -1.353 |            0.366 |              0.222 |           0 |                       34 |
| utc_minute_bucket       | calendar   | -1.075 |       0.255 |      -1.404 |            0.162 |              0.321 |         nan |                       27 |
| vol_ratio_14_50         | volume     | -1.169 |       0.247 |       0.506 |            0.506 |              0.277 |           0 |                       27 |
| atr_14                  | volatility | -1.193 |      -1.199 |       0.699 |            0.291 |              0.345 |          -0 |                        4 |

## Stability across time buckets
- Buckets:
  - Monthly
  - Volatility terciles (rolling ATR or range proxy)
  - Time-of-day buckets (UTC)
- Metrics:
  - Spearman rank correlation of feature ranks across buckets
  - “Top-k retention” across buckets
  - Sign stability of conditional outcome difference (top vs bottom bin)

## Decay analysis
- Track the proxy info score over time slices (e.g., monthly):
  - Identify features with rapid decay / regime-specific behavior.
  - Report a “half-life” proxy (time until score falls below threshold).

## Monetization backtests (Top 3)
Each feature should have the smallest possible cBot implementation.
- Backtests must be net-of-cost and include at least one clean OOS split.
- Report:
  - netProfit, dd%, trades
  - retention (if gate) / exposure changes
  - confound checks: compare vs vol-only and ToD-only baselines at matched retention

Backtests executed (net-of-cost via scenario commission=10; naive standalone policies; **not tuned**):
- Strategy: `info_m5_feature_gate_v1` (new minimal cBot)
- Build: `6483ea82fdb4`
- Params ids:
  - roll_high_50_dist_atr14: `4bf10e8c4363`
  - mom_20: `fd1fe76eb572`
  - logret_12: `0405ef7c5382`

Results:

| feature | split | job_id | netProfit | maxDD% | totalTrades | profitFactor | commissions |
|---|---|---:|---:|---:|---:|---:|---:|
| roll_high_50_dist_atr14 | IS | 1d9851013b846f72 | -4068.24 | 43.19 | 2237 | 0.79 | -805.32 |
| roll_high_50_dist_atr14 | OOS1 | 68c04cc9cc1ac70f | -5078.36 | 52.90 | 2252 | 0.75 | -900.80 |
| roll_high_50_dist_atr14 | OOS2 | 0ddcdccba40fd35b | -3803.92 | 44.79 | 2290 | 0.87 | -916.00 |
| mom_20 | IS | 3acdb473b2811b47 | -3756.30 | 38.66 | 2497 | 0.82 | -898.92 |
| mom_20 | OOS1 | 208d1a7ed18ac59b | -6212.92 | 63.58 | 2547 | 0.73 | -1018.80 |
| mom_20 | OOS2 | 0daceb2fbe351936 | -3371.42 | 38.69 | 2580 | 0.90 | -1032.00 |
| logret_12 | IS | 042db89f88976b0b | -4036.59 | 41.21 | 2497 | 0.81 | -898.92 |
| logret_12 | OOS1 | 74cb3653ee98eae4 | -7100.07 | 73.25 | 2547 | 0.70 | -1018.80 |
| logret_12 | OOS2 | 716e583ad9fa70b9 | -3148.92 | 39.88 | 2580 | 0.90 | -1032.00 |

Verdict:
- As **standalone** strategies with the minimal threshold rules, these are **not viable** (large negative netProfit and high drawdown across splits).
  - This does **not** invalidate them as *conditional features* (e.g., filters/sizers) on a different base strategy, but it fails the “minimal monetization” gate as written.

## Leakage trap tests (run only if results look strong)
- Shift test:
  - Score collapses when feature is shifted forward by 1 bar (expected); if it doesn’t, investigate leakage.
- Same-bar sensitivity:
  - Ensure any bar high/low dependent features do not implicitly assume intrabar execution.
- Permutation sanity:
  - Under block-permuted labels, top-k scores should match null expectations.

Leakage traps executed (IS only; horizon=6):
- Script: `research/experiments/EXP-20260119-004/run_leakage_tests.py`
- Output: `research/experiments/EXP-20260119-004/artifacts/leakage_trap_tests.json`
- Result (expected behavior observed: **future-shift explodes the score** because it overlaps the label horizon):
  - `roll_high_50_dist_atr14`: baseline z≈0.66; **shift_future z≈19.05**; shift_past z≈0.68
  - `mom_20`: baseline z≈0.06; **shift_future z≈6.27**; shift_past z≈0.42
  - `logret_12`: baseline z≈1.37; **shift_future z≈13.00**; shift_past z≈1.77
Notes:
- These checks help detect “silent overlap”: if baseline were already near the future-shift score, that would be a red flag.

## Ways I could be wrong
- Data validity / alignment issues.
- Multiple-testing + holdout exhaustion.
- Confounds (volatility, time-of-day, regime shifts).
- Execution realism (commission/slippage mismatch).

## Evidence pointers (paths only)
- Logs: `tmp/agent/INFO_THEORY_FEATURES_NAS100_SB/last_cmd.log`
- Artifacts (small): `research/experiments/EXP-20260119-004/artifacts/`
  - Rankings CSV: `research/experiments/EXP-20260119-004/artifacts/feature_screen_rankings.csv`
  - Run summary JSON: `research/experiments/EXP-20260119-004/artifacts/run_summary.json`

