# Sanity (Data Window Validity Gate) — info-theory screening (NAS100_SB, M5)

This gate must pass **before** reading OOS2 or running monetization cBots.

## Presence
- Observation count (bars):
  - IS: `n=17270` (2024-01-02 00:00 → 2024-03-31 22:00 UTC)
  - OOS1: `n=17808` (2024-04-01 00:00 → 2024-06-30 22:00 UTC)
  - OOS2: `n=18038` (2024-07-01 00:00 → 2024-09-30 22:00 UTC)
- Warmup:
  - Minimum warmup bars per split: `max(feature_lookback) + max(target_horizon) + 5`.
- % windows with 0 observations:
  - Must be ~0% after warmup.
- Hard-stop status:
  - Pass (all splits have sufficient bar counts for monthly bucketing; minor gaps exist—see Coverage).

## Coverage
- Timestamp span (min/max): (in-window)
  - IS: 2024-01-02 00:00:00 → 2024-03-31 22:00:00
  - OOS1: 2024-04-01 00:00:00 → 2024-06-30 22:00:00
  - OOS2: 2024-07-01 00:00:00 → 2024-09-30 22:00:00
- Expected interval: 5 minutes
- Timezone declared: UTC
- Session boundary notes:
  - Time-of-day buckets use fixed UTC minutes-of-day; no within-day percentiles using future bars.
- Missing bars (gap count where \(\Delta t > 5\) minutes, in-window):
  - IS: `63`
  - OOS1: `65`
  - OOS2: `67`

## Non-degeneracy (per feature; report IS and OOS1 separately)
- % zeros / near-zeros:
  - Fail if any feature is ~constant across long spans (e.g., > 1 trading day) without explicit reason.
- # unique values:
  - Must support binning (e.g., at least 20 unique values after warmup for continuous-like features).
- Variance / IQR:
  - Fail if IQR ~0 in a full split.
- Bin occupancy:
  - For quantile binning, each bin should have non-trivial mass; flag empty/near-empty bins.

## Leakage / alignment checks (minimum)
- Label alignment:
  - Targets \(Y_t\) must use only future bars \(t+1..t+H\); ensure no accidental overlap with feature window.
- Feature alignment:
  - Features at bar close \(t\) used to score/predict \(Y_t\); **no** same-bar execution dependence.
- Rolling-only:
  - Rolling quantiles / z-scores computed past-only within each split (no full-split normalization).
- Block permutation validity:
  - Null calibration uses block shuffles that preserve short-range autocorrelation; block size chosen pre-declared.

## Holdout exhaustion guard
- OOS1 reads:
  - Allowed: stability confirmation + null calibration check (one-time read).
  - Not allowed: tuning thresholds, adding features, or changing discretization based on OOS1.
- OOS2 reads:
  - Allowed: final confirmation for top-3 monetization only (one-time read).

## Notes / follow-ups
- Evidence pointers (paths only):
  - tmp/agent/INFO_THEORY_FEATURES_NAS100_SB/...
  - research/experiments/EXP-20260119-004/artifacts/

### Commands used to populate this gate
- Counts/coverage per split:
  - `uv run python -c "import pandas as pd; df=pd.read_csv('<file>',compression='infer'); ts=pd.to_datetime(df['open_time']); m=ts.between(<start>,<end>); t=ts[m].sort_values(); dif=t.diff().dropna(); print(int(m.sum()), t.min(), t.max(), int((dif>pd.Timedelta('5min')).sum()))"`
  - Note: use `between()` to avoid `&` in shell (workflow gate treats standalone `&` as backgrounding).

