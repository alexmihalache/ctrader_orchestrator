# tickcapture_v1

Tick capture strategy v1: writes **machine-readable CSV**, optionally **gzip-compressed** (default on).

## Output format

Default output is:
- filename: `{Symbol}_ticks__{FileNameSuffix}.csv.gz`
- columns:
  - `ts` (UTC, `yyyy-MM-dd HH:mm:ss.fff`)
  - `bid` (double)
  - `ask` (double)
  - `spread` (double, only if `IncludeSpread=true`)

## Why v1
- Much faster to ingest (DuckDB `read_csv` instead of Python line parsing).
- Smaller on disk (gzip).

