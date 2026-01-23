# Portfolio chart — how to generate it from DuckDB

This repo stores normalized results in:

- `artifacts/results.duckdb`

Core tables we use:

- `daily_metrics(job_id, date, net_pnl, ...)`
- `runs(job_id, strategy_id, scenario_id, ...)`

## Step 1 — decide the “best job” per market

After your per-market optimization, you should have **one best `job_id` per market**.

Record them here:

- NAS100_SB = `<job_id>`
- XAUUSD_SB = `<job_id>`
- EURUSD_SB = `<job_id>`
- USDCHF_SB = `<job_id>`
- USDJPY_SB = `<job_id>`
- CRUDE_SB = `<job_id>`

## Important note (open PnL vs closed trades)

Some parameter sets can end the year with **open positions**. In those cases:

- `trades` may show **0 closed trades**
- but `report.json` can still show positive/negative **ending equity** and **netProfit**

So for an accurate “portfolio performance chart”, prefer using cTrader’s `report.json` equity series.

## Step 2 — export a portfolio equity curve from report.json (recommended)

This uses the helper `research_log/tools/report_metrics.py` (already in this repo) plus each job’s `artifacts/jobs/<job_id>/raw/report.json`.

If you want a single portfolio curve, the simplest robust method is:

- pick your best 6 `job_id`s
- extract each job’s `equity.points` from `report.json`
- sum across markets per timestamp (forward-fill between points)

If you want, I can add a small helper to generate `research_log/results/portfolio_curve.csv` and a basic SVG plot without extra dependencies.

## Step 3 — export a portfolio daily equity curve (CSV) from DuckDB (trade-based, optional)

Replace the `IN (...)` list below with your 6 job_ids (and keep `portfolio_starting_equity_gbp = 6000.0`).

Run:

```bash
python3 run_cli.py sql --query "
WITH dm AS (
  SELECT date, job_id, net_pnl
  FROM daily_metrics
  WHERE job_id IN (
    '<NAS100_JOB_ID>',
    '<XAUUSD_JOB_ID>',
    '<EURUSD_JOB_ID>',
    '<USDCHF_JOB_ID>',
    '<USDJPY_JOB_ID>',
    '<CRUDE_JOB_ID>'
  )
),
agg AS (
  SELECT date, SUM(net_pnl) AS portfolio_net_pnl
  FROM dm
  GROUP BY date
)
SELECT
  date,
  portfolio_net_pnl,
  6000.0 + SUM(portfolio_net_pnl) OVER (ORDER BY date) AS portfolio_equity_gbp
FROM agg
ORDER BY date
"
```

If you want CSV output, you can copy/paste the JSON output and convert it externally, or run a DuckDB client directly against `artifacts/results.duckdb`.

## Step 3 — plot

The harness doesn’t currently draw charts. Two simple options:

- Paste the exported daily curve into Excel/Google Sheets and plot `portfolio_equity_gbp` vs `date`.
- Use a local notebook/script (Python/R) to plot the CSV.


