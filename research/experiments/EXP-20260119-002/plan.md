# EXP-20260119-002 — M5 intraday alpha sprint (NAS100_SB)

Mode: Validation (promoted candidate: C only)

## Objective
- Validate candidate C (time-of-day drift) under conservative assumptions with a small, pre-declared bucket grid and strict OOS discipline (no OOS re-tuning).

## Candidate (mechanism + falsifier)
- C (ToD drift, strategy `alpha_m5_tod_drift_v1`):
  - Hypothesis: A small set of fixed intraday UTC buckets exhibits stable signed drift on `NAS100_SB` M5 after conservative costs, when traded intraday-only and flattened at a fixed day boundary.
  - Primary falsifier (hard stop): after selecting the best bucket+direction on IS only, OOS netProfit \(\le 0\) at mid costs.
  - Secondary falsifiers:
    - Edge collapses under high costs (profitability flips sign).
    - Trade count explodes (proxy for “edge from overtrading”): trades/day increases >2× vs IS without any rule change.

## Data scope
- Instrument(s): `NAS100_SB`
- Timeframe(s): `m5`
- Window:
  - IS: 2024-01-02 → 2024-03-31
  - OOS: 2024-04-01 → 2024-06-30 (add a second OOS period before claiming stability)
- Timezone/session assumptions:
  - UTC; intraday boundary at 22:00 UTC (flat required; no new entries within 10 minutes of boundary)

## Baselines
- Do nothing (0 exposure)
- Random-frequency baseline (match trade count distribution per day; direction random)
- Simple heuristic baseline: naive M5 momentum (previous bar sign), intraday-only

## Gates checklist (promote to Validation before claiming “works”)
- Data Window Validity Gate: required for any window/session feature (A/B used windows; C does not)
- Leakage Gate: fixed bucket boundaries; no using information after the bucket to decide within the bucket
- OOS split: required (>=2 periods)
- Costs/execution realism: required (>=3 cost levels on IS and OOS)
- Robustness: bucket+direction chosen from a pre-declared grid only (no continuous search)

## Validation procedure (pre-declared)
- Define a small grid of candidate buckets (UTC minutes-of-day) and directions:
  - Buckets (start,end):
    - 14:30–16:30 (870–990)
    - 12:00–14:00 (720–840)
    - 16:30–18:30 (990–1110)
    - 00:00–02:00 (0–120)
  - Directions: Buy, Sell
- Select best config on IS only (objective: netProfit after mid costs; tie-breaker: lower maxDD%).
- Evaluate the chosen config on OOS (no parameter change).
- Costs: low/mid/high per `config.json` (commission levels; slippage not modeled by CLI—document as limitation).

## How to run (commands)
- Build:
  - `python3 run_cli.py build-dotnet --strategy-id alpha_m5_tod_drift_v1 --csproj research/shared/strategies/alpha_m5_tod_drift_v1/alpha_m5_tod_drift_v1/alpha_m5_tod_drift_v1.csproj --configuration Release --tfm net6.0 --output-name alpha_m5_tod_drift_v1.algo`
- Backtest (example for IS mid):
  - `python3 run_cli.py run-job --strategy-id alpha_m5_tod_drift_v1 --build-id <BUILD_ID> --params-id <PARAMS_ID> --scenario-id <SCENARIO_ID> --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac`

