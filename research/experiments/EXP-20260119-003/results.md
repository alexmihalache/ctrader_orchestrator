# Results — stress/sentiment proxy (NAS100_SB, price/volume only)

## Executive summary
- What was tested:
  - Implemented a price/volume-only stress proxy inside `<removed_strategy>_composite_v1` (computed from M5 bar shapes; past-only).
  - Logged stress metadata per trade via `report.json` trade comments.
  - A/B on `NAS100_SB` M5, IS vs OOS:
    - IS scenario: `4b41a4140a98` (2024-01-02 → 2024-03-31, commission=10)
    - OOS scenario: `ef2b699740cb` (2024-04-01 → 2024-06-30, commission=10)
  - Monetization: base (log-only) vs stress no-trade filter (block top-stress trades).
- Verdict (Exploratory / Promising / Robust / Production-grade): **Exploratory; not yet useful as a gate on this base strategy** (filter reduced trades and netProfit without improving drawdown; sample sizes are small).

## Proxy diagnostics (core)
- Feature definitions implemented: (list)
- Distribution sanity:
  - IS vs OOS means/quantiles
  - Tail frequency and clustering stats
- Regime labeling (targets):
  - Drawdown-risk regime: e.g., forward max adverse excursion / forward drawdown over horizon \(H\)
  - Slippage proxy regime (if available from executions): e.g., adverse fill vs mid/close, widened spread proxy, or realized impact measures

## Predictiveness (incremental, not just vol)
- Predict drawdown/slippage regimes:
  - AUC / precision@k / lift in worst-quantile outcomes (choose 1–2)
  - Stability across splits
- Incremental vs volatility:
  - Compare against vol-only baseline (ATR/range) with matched retention.
  - Stratify by volatility buckets: within each vol bucket, does proxy still separate outcomes?
  - Partial-out approach: model outcomes with vol + proxy and test proxy contribution (OOS).

## Confounding checks (required)
- **Volatility confound**:
  - Proxy–vol proxy correlation (trade-level): negative in both splits (i.e., proxy is **not** a plain “high ATR” detector).
  - Within-vol-bucket outcome separation at stress threshold \(0.25\): mixed directions with small \(n\); cannot claim robust incremental effect yet.
- **Time-of-day confound**:
  - Within the main ToD bucket (UTC 12–16), “high stress” trades have materially worse mean PnL in both IS and OOS (see diagnostics JSON).
  - Other ToD buckets have too few “high stress” trades to be conclusive.

## Monetization (net-of-cost)
- Base strategy vs base+proxy:
  - Base (log-only, StressGate=SizeDown with `StressThreshold=1.0`): **IS net=637.50, dd%=2.96, trades=13**; **OOS net=1964.68, dd%=3.67, trades=32**.
  - Stress no-trade filter (BlockEntries, `StressThreshold=0.25` ≈ IS ~90th percentile):
    - IS: **net=316.55, dd%=3.01, trades=12**
    - OOS: **net=1521.96, dd%=3.67, trades=23**
  - Sizer (SizeDown): ineffective in this setup because volume appears pinned to broker minimum for this symbol/strategy; results identical to base.
- Costs:
  - Results are net-of-cost via scenario commission=10; slippage not separately modeled here.

## Ways I could be wrong
- Data validity / alignment issues (lookahead, same-bar execution).
- Proxy is a disguised volatility or ToD filter.
- Multiple testing risk (too many features/thresholds).
- Non-stationarity: proxy triggers are regime-specific and do not persist OOS.

## Evidence pointers (paths only)
- Logs: `tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/last_cmd.log`
- Artifacts (small): `research/experiments/EXP-20260119-003/artifacts/`
- Jobs (durable):
  - IS base-log: `research/workspaces/research_1/artifacts/jobs/024febbd2468ba8f/raw/report.json`
  - IS block (th=0.25): `research/workspaces/research_1/artifacts/jobs/3b11a6097108141b/raw/report.json`
  - OOS base-log: `research/workspaces/research_1/artifacts/jobs/ceb5ef3dce048845/raw/report.json`
  - OOS block (th=0.25): `research/workspaces/research_1/artifacts/jobs/7ef4655475e231f2/raw/report.json`
  - Diagnostics JSON: `research/experiments/EXP-20260119-003/artifacts/stress_proxy_diagnostics.json`

