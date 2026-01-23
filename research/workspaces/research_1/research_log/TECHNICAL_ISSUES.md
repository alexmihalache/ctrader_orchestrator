# Technical issues / gotchas

Use this as a running log while executing the 2024 backtests locally.

## Known constraints (current session)

- This agent environment can implement the strategy code and scaffolding, but it **cannot run cTrader backtests here** (requires your local cTrader binary + your data feed).

## Common cTrader CLI/backtest issues to watch

- **Historical data gaps**: if the broker/data source doesn’t have continuous 2024 history for a symbol/timeframe, results can be misleading.
- **Spread/commission realism**: ensure `commission` in scenarios matches your account (or is set intentionally to 0.0).
- **Period strings**: the scenario `period` must match what cTrader CLI expects (e.g. `d1`, `h4`, `h1`, `m1`).
- **Sizing edge cases**: some CFDs have unusual `PipValue` / `LotSize`; if volume is always min-size, reduce `StopAtrMult` or increase `RiskPerTradePct` slightly (within reason).
- **Interrupted jobs**: if a run is canceled while loading/running, the harness may return `exit_code=-2` (SIGINT). These jobs usually have `.RUN.START` but no `.RUN.OK` and are missing `report.html/report.json`. Fix: delete `artifacts/jobs/<job_id>` and rerun (inputs are deterministic so the same `job_id` is recreated).
- **Symbol name mismatches**: cTrader CLI can reject a symbol with `Unknown symbol name` (e.g. `CRUDE_SB` vs `Crude_SB`). Fix: use the exact case-sensitive symbol name accepted by your cTrader install.

## Run-time artifacts to inspect on failures

- `artifacts/jobs/<job_id>/raw/stderr.log`
- `artifacts/jobs/<job_id>/raw/stdout.log`
- `artifacts/jobs/<job_id>/raw/report.html` (if present)


