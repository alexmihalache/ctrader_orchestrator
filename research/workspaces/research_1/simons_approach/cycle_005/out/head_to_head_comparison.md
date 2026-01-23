# cycle_005 — Head-to-head (Option A vs Option B)

Inputs:
- `out/cycle_005.duckdb` (quoted-layer xEV + features)
- `out/null_tests_microstructure.json`
- `out/gating_overall.csv`, `out/gating_day_stability.csv`
- `out/optionA_executed_summary.csv` (if present)

## Option A — Executed-layer alpha retest

- Status: **FAIL** — executed-layer xEV is negative across all sufficiently-sampled probe configurations
- Executed-layer summary (per params_id): see `out/optionA_executed_summary.csv`

| hold_s | thr_bps | policy | stress_gate_pips | n_trades | xev_executed_bps |
|---:|---:|---|---:|---:|---:|
| 60 | 1.6 | Fade | 3.0 | 3310 | -0.8148 |
| 60 | 1.6 | Fade | 9999.0 | 3310 | -0.8148 |
| 60 | 1.6 | Follow | 9999.0 | 3310 | -0.7679 |
| 180 | 1.6 | Fade | 9999.0 | 1694 | -0.8587 |
| 180 | 1.6 | Follow | 9999.0 | 1694 | -0.8144 |

## Option B — Gating deliverable (avoided-loss)

- Metric: **avoided_loss_mean_bps = gated_mean_bps − baseline_mean_bps** (positive is better)
- Constraint: must retain a non-trivial fraction of opportunities (reported as `retained_frac`).

Best gate per (bucket, horizon) among candidates with `retained_frac >= 0.5`:

| bucket | horizon_s | gate | avoided_loss_mean_bps | baseline_es5_bps | gated_es5_bps | retained_frac | frac_days_improved | passes_prereg |
|---|---:|---|---:|---:|---:|---:|---:|---|
| extreme | 5 | cooldown_180 | 0.3672 | -9.3419 | -4.9155 | 0.7364 | 0.8000 | YES |
| extreme | 10 | cooldown_180 | 0.4375 | -11.7923 | -6.3922 | 0.7362 | 0.8250 | YES |
| extreme | 30 | cooldown_180 | 0.3538 | -15.2024 | -10.4264 | 0.7416 | 0.6750 | YES |
| extreme | 60 | cooldown_180 | 0.4308 | -19.9052 | -14.1132 | 0.7412 | 0.6344 | YES |
| extreme | 180 | cooldown_180 | 0.4026 | -28.9400 | -22.9908 | 0.7409 | 0.5719 | NO |
| extreme | 300 | cooldown_180 | 0.4116 | -35.3941 | -28.6070 | 0.7417 | 0.5344 | NO |
| extreme | 900 | quote_quality | 0.3528 | -49.4181 | -45.1645 | 0.8361 | 0.4594 | NO |
| extreme | 1800 | quote_quality | 0.3807 | -63.6873 | -60.1178 | 0.8524 | 0.4594 | NO |
| extreme | 3600 | quote_quality | 0.2610 | -77.8225 | -73.7481 | 0.8464 | 0.4062 | NO |
| high | 5 | cooldown_180 | 0.1700 | -4.3616 | -3.9956 | 0.8173 | 1.0000 | YES |
| high | 10 | cooldown_180 | 0.1710 | -5.7560 | -5.3801 | 0.8189 | 0.9875 | YES |
| high | 30 | cooldown_180 | 0.1471 | -9.4094 | -8.6725 | 0.8214 | 0.9625 | YES |
| high | 60 | cooldown_180 | 0.1275 | -12.6987 | -11.8654 | 0.8224 | 0.9000 | YES |
| high | 180 | cooldown_180 | 0.1359 | -20.3126 | -19.1716 | 0.8242 | 0.8250 | YES |
| high | 300 | cooldown_180 | 0.1399 | -26.2378 | -24.8365 | 0.8239 | 0.7375 | YES |
| high | 900 | cooldown_180 | 0.1323 | -42.3892 | -40.6277 | 0.8264 | 0.7750 | YES |
| high | 1800 | cooldown_60 | 0.0983 | -56.6787 | -55.5502 | 0.8961 | 0.6500 | YES |
| high | 3600 | cooldown_180 | 0.2198 | -76.4564 | -73.3136 | 0.8264 | 0.6500 | YES |
| medium | 5 | cooldown_180 | 0.3319 | -3.1932 | -2.9840 | 0.6532 | 1.0000 | YES |
| medium | 10 | cooldown_180 | 0.3321 | -4.1853 | -3.9299 | 0.6558 | 1.0000 | YES |
| medium | 30 | cooldown_180 | 0.3287 | -6.6675 | -6.2533 | 0.6586 | 1.0000 | YES |
| medium | 60 | cooldown_180 | 0.3265 | -9.1207 | -8.5334 | 0.6586 | 1.0000 | YES |
| medium | 180 | cooldown_180 | 0.3215 | -15.4765 | -14.3470 | 0.6610 | 1.0000 | YES |
| medium | 300 | cooldown_180 | 0.3160 | -19.7180 | -18.2817 | 0.6609 | 1.0000 | YES |
| medium | 900 | cooldown_180 | 0.3267 | -33.3500 | -30.9783 | 0.6625 | 0.9500 | YES |
| medium | 1800 | cooldown_180 | 0.3103 | -47.0644 | -43.2476 | 0.6598 | 0.9375 | YES |
| medium | 3600 | cooldown_180 | 0.2771 | -65.7921 | -59.9001 | 0.6544 | 0.9125 | YES |

## Nulls sanity check

- Microstructure-consistent nulls: observed quoted xEV is negative and sits at the extreme worst tail vs nulls (pctl≈1.0), i.e. no null rejections.

