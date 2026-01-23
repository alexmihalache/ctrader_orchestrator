# cycle_005 — Option A (executed-layer) probe report

This report summarizes executed-layer returns from `xev_probe_v1`.

Key definitions:
- **Executed return (bps)** is computed from executed prices:
  - BUY: `((exit/entry)-1)*10000`
  - SELL: `((entry/exit)-1)*10000`
- **xEV_executed_bps** is the mean executed return per trade.
- **ES5** is the mean of returns below the 5% quantile (per params_id).

Outputs:
- `out/optionA_executed_summary.csv`

