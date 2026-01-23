# Research log — TSMOM v1 (2024)

This directory is the working journal for developing and evaluating the **`tsmom_v1`** cTrader strategy over **Jan 2024 → Dec 2024** across:

- `NAS100_SB`
- `XAUUSD_SB`
- `EURUSD_SB`
- `USDCHF_SB`
- `USDJPY_SB`
- `CRUDE_SB`

Constraints:

- **£1000 starting balance per market** (run as separate scenarios/jobs; portfolio aggregation is done after).
- **Max 5 optimization iterations per market** (to reduce overfitting).

Files:

- `PLAN.md`: research plan + optimization methodology.
- `JOURNAL.md`: per-iteration log template (fill as you run backtests).
- `RESULTS_2024.md`: final per-market best params + portfolio summary (fill in).
- `PORTFOLIO_CHART.md`: how to generate a single portfolio equity curve from DuckDB.
- `TECHNICAL_ISSUES.md`: any issues encountered (data gaps, cTrader CLI behavior, etc.).


