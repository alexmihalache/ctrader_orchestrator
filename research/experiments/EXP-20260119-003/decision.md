# Decision

Decision type: Do not promote (yet)

## Evidence
- Link results: `research/experiments/EXP-20260119-003/results.md`
- Key deltas vs baselines:
  - Stress proxy exists and is non-leaky (past-only) and captured per trade (`report.json` comments).
  - As a trade filter (block high stress, threshold ≈ IS 90th percentile):
    - IS: netProfit drops (637.50 → 316.55) and drawdown does not improve.
    - OOS: netProfit drops (1964.68 → 1521.96) and drawdown does not improve.
  - Sizing modifier is ineffective for this symbol/strategy because trade volume appears pinned to broker minimum.

## What would change this decision (falsifier)
- If the proxy fails incremental tests vs volatility and time-of-day on OOS, it is not used for monetization.

## Next actions
1) If we keep this direction: re-define stress proxy scaling so it produces a wider dynamic range (avoid “everything ~0.2–0.3”), and re-run.
2) Try a different base strategy or a shorter-horizon/high-turnover strategy where stress gating is more likely to matter.

