# info_m5_feature_gate_v1

Minimal “feature monetization” cBot for NAS100_SB M5 screening follow-ups:
- Computes one selected feature (OHLCV-only, past-only) on the last fully formed bar.
- Enters long/short when the feature crosses thresholds.
- Exits after `HoldBars` or at session boundary.

This is intentionally simple: it is *not* a production strategy—just a way to convert top-ranked features into net-of-cost backtests.

