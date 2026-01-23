# Plan — `tsmom_v1` (Time Series Momentum) portfolio (2024)

## Objective

Build and evaluate a **time-series momentum (TSMOM)** strategy (`tsmom_v1`) and tune it **per market** for the period:

- **Start**: 2024-01-02
- **End**: 2024-12-31

Markets:

- `NAS100_SB`, `XAUUSD_SB`, `CRUDE_SB` (trendier, higher volatility)
- `EURUSD_SB`, `USDCHF_SB`, `USDJPY_SB` (often lower vol; can be choppier)

## Strategy definition (what we’re testing)

Signal:

- Compute return over a lookback window \(L\): \( r = \frac{P_t}{P_{t-L}} - 1 \)
- **Long** if \( r > 0 \) and \( |r| \ge \) `SignalThresholdPct`
- **Short** if \( r < 0 \) and \( |r| \ge \) `SignalThresholdPct`
- **Neutral** otherwise (optionally flat if `CloseOnNeutral=true`)

Risk / sizing:

- Stop distance is ATR-based: `StopLossPips = ATR * StopAtrMult` (converted to pips)
- Position size targets a constant fraction of equity: `RiskPerTradePct` of balance per trade

## Backtest setup

- Run **one scenario per market** with `starting_balance = 1000.0`.
- Use a higher timeframe to match “time-series momentum” intent:
  - Recommended: **`d1`** (daily). Alternative if daily data is poor: `h4`.

## Optimization rules (max 5 iterations per market)

We’ll do **5 sequential iterations** per market. Each iteration is a small sweep (or a handful of hand-picked parameter sets), then we select the best and narrow ranges.

Selection criteria (ordered, to discourage overfit):

- **Primary**: net profit with acceptable drawdown (no “lottery ticket” equity curve)
- **Risk sanity**: max drawdown (from `daily_metrics.max_dd_intraday`) and trade count not extreme
- **Stability**: prefer params that work “well enough” without being hypersensitive

Suggested parameter search ranges (start broad, then narrow):

- `LookbackBars`: 40, 60, 90, 120, 180 (daily bars)
- `SignalThresholdPct`: 0.0, 0.1, 0.2, 0.3
- `StopAtrMult`: 1.5, 2.0, 2.5, 3.0
- `TakeProfitAtrMult`: 0.0 (none), 3.0, 4.0, 5.0, 6.0
- `UseTrailingStop`: true/false
- `TrailAtrMult`: 2.0, 2.5, 3.0, 3.5
- `RiskPerTradePct`: keep fixed initially at 1.0, adjust only in iteration 4/5 if needed

Per-market note:

- FX often benefits from **longer lookbacks and/or non-zero threshold** to reduce churn.
- NAS100/XAU/CRUDE may tolerate **shorter lookbacks** and trailing stops.

## Deliverables to fill in

During execution, record:

- Scenario IDs for each market (from `scenario-add`)
- Parameter set IDs per iteration (from `params-add`)
- Job IDs per run/sweep (from `run-job` / `run-sweep --emit-job-ids`)
- Final chosen params per market
- Portfolio chart (see `PORTFOLIO_CHART.md`)


