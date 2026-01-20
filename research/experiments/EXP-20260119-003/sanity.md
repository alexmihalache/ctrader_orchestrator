# Sanity (Data Window Validity Gate) — stress/sentiment proxy

## Presence
- Observation count:
  - IS trades (base-log): `n=13` (`job_id=024febbd2468ba8f`)
  - OOS trades (base-log): `n=32` (`job_id=ceb5ef3dce048845`)
  - Proxy warmup bars: requires `StressLookbackBars=60` plus 2 bars (last-closed indexing).
- % windows with 0 observations:
  - Trade-level stress metadata present in `~92%` of IS trades and `100%` of OOS trades (missing only on earliest trades when lookback not yet available).
- Hard-stop status:
  - Pass (trade-level metadata indicates stress computed for the vast majority of trades; see diagnostics JSON).

## Coverage
- Timestamp span (min/max): inferred from scenarios:
  - IS: 2024-01-02 → 2024-03-31 (UTC, M5)
  - OOS: 2024-04-01 → 2024-06-30 (UTC, M5)
- Expected interval: 5 minutes (scenario period `m5`)
- Timezone declared: UTC (scenario + robot)
- Session boundary notes (if applicable):
  - If using intraday boundaries, ensure the proxy and gates do not use post-boundary information.

## Non-degeneracy
- % zeros / constant segments:
  - Fail if any feature is constant across long spans (e.g., >1 trading day) without an explicit reason.
- # unique values (approx):
  - Should be large enough to support bucketing without collapsing.
- Variance / IQR:
  - Report per feature on IS and OOS separately.

## Leakage / alignment checks (minimum)
- Feature alignment:
  - Ensure features at bar \(t\) are only used to affect decisions at \(t+1\) or later (no same-bar execution).
- Rolling-only:
  - All normalizations (z-scores, quantiles, ATR) must be rolling/past-only within each evaluation segment.
- Time-of-day:
  - Any ToD bucket uses fixed UTC minutes-of-day (no within-day percentile ranks computed using future bars).

## Notes / follow-ups
- Evidence pointers:
  - `research/experiments/EXP-20260119-003/artifacts/stress_proxy_diagnostics.json`
  - `tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/stress_proxy_diagnostics_th025_final.log`

