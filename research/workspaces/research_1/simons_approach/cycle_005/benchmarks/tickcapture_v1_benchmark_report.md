# tickcapture_v1 benchmark (vs tickcapture_v0)

Date: 2026-01-06  
Scope: verify `tickcapture_v1` works end-to-end (cTrader → file → plugin ingest → DuckDB) and compare speed + size vs `tickcapture_v0`.

## What changed (v1)

- `tickcapture_v1` writes **CSV** and (by default) **gzip** directly: `*.csv.gz`
  - columns: `ts,bid,ask,spread`
  - timestamp format: `yyyy-MM-dd HH:mm:ss.fff` (UTC)
- `TickcapturePlugin` now ingests:
  - `.csv` / `.csv.gz` via DuckDB `read_csv` (fast path)
  - `.txt` (v0) via Python line parsing (fallback; unchanged behavior)

## Benchmark setup

Window used (requested as 2 hours, but observed tick timestamps span full day on this feed; both variants ingest identical tick counts so comparison is still fair):
- scenario: `2024-01-02 00:00 .. 2024-01-02 02:00`
- symbol: `NAS100_SB`, period: `t1`
- dedicated DB: `simons_approach/cycle_005/benchmarks/bench_results.duckdb` (avoids locking the main `artifacts/results.duckdb`)

## Results (end-to-end `run-job`, includes ingest)

From `simons_approach/cycle_005/benchmarks/bench_results.json`:

- **tickcapture_v0**
  - elapsed: **102.35s**
  - output: `.txt` **8,276,238 bytes** (~7.9 MiB)
- **tickcapture_v1**
  - elapsed: **10.51s**
  - output: `.csv.gz` **1,348,379 bytes** (~1.29 MiB)

Both ingested the same number of ticks into DuckDB:
- `n = 117,687` for both job_ids (verified in `bench_results.duckdb`)

## Results (ingest-only, isolates parsing/ingestion cost)

From `simons_approach/cycle_005/benchmarks/ingest_only_results.json` (no cTrader run):

- **v0 (.txt → python parse → executemany)**
  - ingest time: **74.04s**
  - size: **8.28 MiB** raw; **~0.79 MiB** if gzipped after the fact
- **v1 (.csv.gz → DuckDB read_csv)**
  - ingest time: **0.20s**
  - size: **~1.29 MiB** (already compressed; no intermediate file)

## Interpretation

- **Speed**: v1 is the clear winner:
  - ingest-only speedup is ~**370×** (74s → 0.2s)
  - end-to-end job time improved ~**10×** in this run (102s → 10s), largely due to removing Python parsing overhead.
- **Disk**:
  - vs **uncompressed v0**, v1 is ~**6× smaller**.
  - vs **gzipped v0**, v1 is **larger** (~1.29 MiB vs ~0.79 MiB) because v0’s repeated “Bid:/Ask:/Spread:” text compresses extremely well.
  - However, v1 avoids the temporary “big .txt file” spike entirely because it writes gzip directly.

## Files
- v1 strategy source: `strategies/tickcapture_v1/`
- plugin update: `src/ctrader_orchestrator/plugins/tickcapture.py`
- preview update: `src/ctrader_orchestrator/inspectors/tick_file.py`
- benchmark scripts:
  - `simons_approach/cycle_005/benchmarks/bench_tickcapture_v0_vs_v1.py`
  - `simons_approach/cycle_005/benchmarks/bench_ingest_only.py`

