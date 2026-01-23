# Results — `tsmom_v1` (Jan 2024 → Dec 2024)

## Per-market best configurations (fill in)

| Market | scenario_id | Best job_id | Params summary | Net PnL | Max DD | # Trades | Notes |
|---|---|---|---|---:|---:|---:|---|
| NAS100_SB | f9248b6e9027 | 4f3f9ab19ea4a1fe | Lookback=120, Threshold=0.0, StopATR=2.5, TP=0, Trailing=false | 323.19 | 26.49% | 0 | build_id=262c7f4ed8e7 (netProfit reported with 0 closed trades; equity-based) |
| XAUUSD_SB | 80f6636fdae3 | 10864b807202f882 | Lookback=60, Threshold=0.0, StopATR=2.5, TP=5.0, Trailing=true | 259.75 | 22.23% | 25 | build_id=15017f9f6fe7 (consider rerun for full consistency) |
| EURUSD_SB | 2cb0e96a549c | 3a39c6f39b721155 | Lookback=60, Threshold=0.2, StopATR=3.0, TP=0, Trailing=false | 13.95 | 6.64% | 15 | build_id=262c7f4ed8e7 |
| USDCHF_SB | 6b34d067af8b | 70ddec19f5f94b40 | Lookback=60, Threshold=0.0, StopATR=2.5, TP=0, Trailing=false | -7.43 | 6.28% | 10 | build_id=262c7f4ed8e7 |
| USDJPY_SB | 6a5913c46914 | 981e678b5eaefbd1 | Lookback=60, Threshold=0.2, StopATR=3.0, TP=0, Trailing=false | 24.73 | 15.83% | 10 | build_id=262c7f4ed8e7 |
| CRUDE_SB | fee912f45a74 | 5698f10aff9f0dd9 | Lookback=120, Threshold=0.2, StopATR=3.0, TP=0, Trailing=false | -30.20 | 3.80% | 18 | symbol=Crude_SB, build_id=262c7f4ed8e7 |

## Portfolio aggregation (fill in)

Assuming **£1000 per market** and independent jobs per market:

- Portfolio starting equity: **£6000**
- Portfolio best job_ids (in symbol order):
  - NAS100_SB:
  - NAS100_SB: 4f3f9ab19ea4a1fe
  - XAUUSD_SB: 10864b807202f882
  - EURUSD_SB: 3a39c6f39b721155
  - USDCHF_SB: 70ddec19f5f94b40
  - USDJPY_SB: 981e678b5eaefbd1
  - CRUDE_SB: 5698f10aff9f0dd9

Attach / paste:

- the portfolio equity curve CSV extract (from `PORTFOLIO_CHART.md`)
- a screenshot or exported chart image


