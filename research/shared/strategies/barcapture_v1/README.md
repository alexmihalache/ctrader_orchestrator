# barcapture_v1

Bar capture strategy v1: writes **machine-readable OHLCV bars** (tick-volume) at a configurable **bar resolution** (and optionally multiple timeframes), optionally **gzip-compressed** (default on).

## Output format

Default output is one file per timeframe:
- filename: `{Symbol}_bars__{TfCode}__{FileNameSuffix}.csv.gz`
- columns:
  - `tf` (string, e.g. `m1`, `m5`, `h1`, `d1`)
  - `open_time` (UTC, `yyyy-MM-dd HH:mm:ss`)
  - `open` (double)
  - `high` (double)
  - `low` (double)
  - `close` (double)
  - `tick_volume` (long)

Notes:
- Bars are written only when **closed** (the currently-forming bar is excluded).
- On start, `WriteHistoryOnStart=true` will dump all available closed bars in the backtest window.

## Timeframe / resolution codes

Use codes like:
- seconds: `s1`, `s5`, `s10`, `s15`, `s30` (if supported by your cTrader build)
- minutes: `m1`, `m5`, `m15`, `m30`
- hours: `h1`, `h4`
- daily/weekly/monthly: `d1`, `w1`, `month1`

If `Timeframes CSV (optional)` is `auto`/empty, the robot uses the single `Bar Resolution` value.

