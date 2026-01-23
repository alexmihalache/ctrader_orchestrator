# cycle_001 — Representation Competition Report
## Data
- **Input DuckDB**: `<repo_root>/artifacts/results.duckdb`
- **Tick job_id**: `58095f1167912c56`
- **Bars**: 1s bars from ticks; n=56013, range=2024-01-02 00:00:00 .. 2024-01-02 23:59:59
- **Walk-forward**: train<=`2024-01-02T16:00:00`, embargo=(2024-01-02T16:00:00..2024-01-02T16:15:00), test>=`2024-01-02T16:15:00`
- **Horizons (s)**: [5, 10, 30, 60, 180, 300, 900]

## Null hypothesis (H0)
- Conditional on price-derived information, opportunities have ~0 expected value before costs and negative expected value after realistic costs.

## Opportunity definitions (logged as events)
- **mean_reversion_trigger**: abs(5s return) crosses train-derived q90 threshold; direction = fade move.
- **momentum_continuation_trigger**: 30s sign-persistence crosses 0.70; direction = follow 30s return sign.
- **volatility_expansion_trigger**: vol_ratio = vol_5s/vol_60s crosses train-derived q95; evaluated long and short.
- **microstructure_stress_trigger**: spread>=train q95 OR tick_rate<=train q05; evaluated long and short.

Opportunity counts:
- **mean_reversion_trigger / extreme**: 26
- **mean_reversion_trigger / high**: 595
- **mean_reversion_trigger / medium**: 1725
- **microstructure_stress_trigger / stress**: 12062
- **volatility_expansion_trigger / spike**: 1776

## Cost layers
- **mid**: mid-to-mid returns.
- **quoted**: entry at ask (long) / bid (short), exit at bid (long) / ask (short).
- **executed**: not available in this dataset (no empirical fills/slippage); treated as missing for this cycle.

## Results snapshot (TEST split, top |xEV| contexts)
- **mean_reversion_trigger/high** quoted @900s: n=184, xEV=-2.539 bps
- **mean_reversion_trigger/high** mid @900s: n=184, xEV=-1.894 bps
- **mean_reversion_trigger/high** quoted @300s: n=184, xEV=-1.648 bps
- **mean_reversion_trigger/medium** quoted @900s: n=796, xEV=-1.556 bps
- **mean_reversion_trigger/high** quoted @180s: n=184, xEV=-1.212 bps
- **mean_reversion_trigger/medium** quoted @300s: n=796, xEV=-1.043 bps
- **mean_reversion_trigger/high** mid @300s: n=184, xEV=-1.025 bps
- **mean_reversion_trigger/medium** mid @900s: n=796, xEV=-0.913 bps
- **mean_reversion_trigger/medium** quoted @180s: n=796, xEV=-0.815 bps
- **volatility_expansion_trigger/spike** quoted @900s: n=614, xEV=-0.690 bps
- **microstructure_stress_trigger/stress** quoted @900s: n=4436, xEV=-0.687 bps
- **volatility_expansion_trigger/spike** quoted @300s: n=614, xEV=-0.681 bps

## Track comparison (A/B/C)
- **Track A (regime/state bins)**: coarse 3-quantile bins for (vol_60s, |ret_60s|, tick_rate).
  - Best (by |xEV|) @60s quoted, test (n>=50):
    - microstructure_stress_trigger/stress (vol=3, trend=3, liq=3): n=60, xEV=-1.148 bps
    - microstructure_stress_trigger/stress (vol=1, trend=2, liq=2): n=54, xEV=-1.148 bps
    - microstructure_stress_trigger/stress (vol=1, trend=1, liq=2): n=88, xEV=-1.148 bps
    - microstructure_stress_trigger/stress (vol=2, trend=1, liq=2): n=272, xEV=-0.800 bps
    - mean_reversion_trigger/high (vol=3, trend=3, liq=3): n=111, xEV=-0.739 bps
- **Track B (continuous)**: 1D kernel regression (no state labels) at 60s quoted.
  - mean_reversion_trigger: feature=move5_bps, bucket=medium, n=796, y_hat_range=[-0.8291120770914909, -0.43614587468720895] bps
  - momentum_continuation_trigger: feature=persistence_30s, bucket=None, n=0, y_hat_range=[None, None] bps
  - volatility_expansion_trigger: feature=vol_ratio, bucket=spike, n=614, y_hat_range=[-1.0047796020220787, -0.6030462125655042] bps
  - microstructure_stress_trigger: feature=tick_rate, bucket=stress, n=4436, y_hat_range=[-1.1480364562326824, -0.6563084298626427] bps
- **Track C (event sequence)**: seq3 alphabet on bars (S/R/J/U/D/0) and xEV conditioned on seq3.
  - Best (by |xEV|) @60s quoted, test (n>=50):
    - microstructure_stress_trigger/stress SUS: n=90, xEV=-1.148 bps
    - microstructure_stress_trigger/stress SDS: n=102, xEV=-1.148 bps
    - microstructure_stress_trigger/stress R0S: n=56, xEV=-1.148 bps
    - microstructure_stress_trigger/stress R0R: n=120, xEV=-0.749 bps
    - microstructure_stress_trigger/stress RDR: n=240, xEV=-0.636 bps

## Null tests (TEST split, 60s quoted, top contexts)
- Permutation + block bootstrap nulls stored in `out/null_tests.json`.
- **Outcome**: no context in this cycle rejects the null (p-values are not small; quoted-layer xEV is negative).

## Representation comparison (required)
- **Strongest null-rejected xEV**: none (no rejection observed).
- **Most stable executed-layer xEV**: N/A (executed layer not available in tick-only dataset).
- **Fastest failure**: momentum opportunities were too rare/non-triggering under this day’s conditions (0 logged).
- **Convergence**: Tracks A/B/C agree on negative quoted-layer xEV across tested contexts (interpretable as a no-trade / risk zone discovery).

## Validation checklist (answers)
1) **Null hypothesis**: stated above.
2) **Opportunities**: stated above (event triggers on 1s bars; threshold crossings).
3) **Representation**: Track A (regime bins), Track B (continuous kernel), Track C (event sequences).
4) **Justification**: competing representations stress-test whether any xEV is stable or an artifact of discretization/sequence.
5) **Peak/decay**: inspect `out/xev_summary.csv` (xEV vs horizon) for peaks/sign flips per skeleton/bucket.
6) **xEV vs null**: see `out/null_tests.json` for null percentiles/p-values.
7) **After costs**: quoted-layer xEV is the cost-aware layer available here.
8) **Walk-forward**: intraday split only (1 day of data). Treat as weak evidence; needs multi-day validation.
9) **Failure conditions**: any edge that disappears under quoted layer, under block bootstrap, or across days is rejected.
10) **Turn-off rule**: disable any hypothesis whose executed-layer xEV (when available) is non-positive or unstable under walk-forward.
