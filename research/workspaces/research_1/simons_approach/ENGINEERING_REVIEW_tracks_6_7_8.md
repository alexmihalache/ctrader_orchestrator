# Engineering review — Track A/B/C implementation (cycles 006/007/008) + reliability/storage improvements

This note reviews the **technical approach** in the “track” stages (what we’ve been referring to as tracks 6/7/8 in cycle scripts: Track A/B/C), why some runs were long-running and appeared to “fail silently”, and what we should improve.

## 1) Did we copy ticks into multiple DuckDB files?

**No: raw ticks were not copied into the per-cycle `out/*.duckdb` files.**

All cycle runners **ATTACH** `artifacts/results.duckdb` read-only and build *derived* tables from it.

Evidence (table inspection):
- `cycle_006.duckdb` and `cycle_007.duckdb` contain derived tables like `bars_1s_raw`, `bars_1s`, `bars_feat`, `opp_outcomes_long`, etc., but **do not** contain `plugin__tickcapture__ticks`.
- `cycle_008.duckdb` was intentionally redesigned to persist only final outputs (`xev_by_*`, `gating_entry_*`) and is small.

So the multi-GB size in cycle_006/007 is not duplicated ticks; it is duplicated **intermediate derived datasets**.

## 2) Where the disk usage actually came from (cycle_006/007)

The largest disk drivers in cycle_006/007 were the persisted intermediate tables:

- **`bars_1s`**: dense 1-second grid per day (`generate_series(min_ts, max_ts, 1s)`) with forward-filled bid/ask and `staleness_s`.
- **`bars_outcomes`**: adds many `lead(...)` columns across horizons (mid/bid/ask/staleness/spread*). These widen the table substantially.
- **`opp_outcomes_long`**: long-form union across horizons and cost layers (mid + quoted), multiplying rows.
- **Track C tables**: `tokens`, `tokens_seq3`, `xev_by_seq3`—they scan a large portion of bars again and persist results.
- **Null-support tables**: `bars_idx`, `pnl_by_idx_*`, `opp_test_idx*` can be non-trivial.

Cycle_008 demonstrates the target shape: keep *final* tables and artifacts, avoid persisting the large intermediates.

## 3) Why some stages were long-running (technical)

### Track A (regime bins)

Track A is mostly SQL joins/aggregations. It is typically not the main runtime hog, but it becomes heavy when it joins against a very large `opp_outcomes_long`.

**Improvement:** avoid materializing `opp_outcomes_long` (see §5), or at minimum compute/regroup per horizon and insert into `xev_by_regime` incrementally.

### Track C (seq3 diagnostic)

Cycle_006/007 Track C builds `tokens` on **all bars** (for each fold/job/day/ts), then `tokens_seq3`, then joins tokens to opportunities and outcomes.

This is expensive because it:
- scans large bar tables,
- creates a new table of similar cardinality (tokens),
- then creates another wide table (seq3),
- and persists them.

**Improvements:**
- Compute tokens only for **timestamps that are needed**:
  - simplest: join `tokens` against `opportunities` timestamps (or only the subset of families/horizons being evaluated).
  - diagnostic intent: compute Track C only for a bounded horizon (e.g. 60s) and only for test split.
- Make tokens tables **TEMP** or compute them as CTEs (don’t persist to disk).

### Track B (continuous conditioning)

Cycle_006/007 Track B pulls large `(move5_bps, pnl_bps)` arrays into Python via `.fetchall()` and runs a naive kernel smoother:
- runtime is roughly \(O(n \cdot grid)\) (grid≈50, n can be tens of thousands after subsampling),
- memory spikes during `fetchall()` and list construction,
- and it is relatively opaque while running unless heavily logged.

**Improvements:**
- Prefer a SQL-native approach:
  - bin `move5_bps` into quantiles (`ntile(100)` or deciles) on train, compute conditional mean, and apply to test via bin membership; or
  - build a monotone/binned conditional curve rather than a full kernel regression.
- If staying in Python:
  - use streaming queries / chunking instead of `fetchall()`;
  - precompute bin edges in SQL and only pull aggregated bin stats.

## 4) “Failed silently” — what was really happening

Operationally, cycle_006/007 were typically run in the background with stdout redirected to a file. Two failure modes made them feel “silent”:

- **No log tailing:** if you didn’t tail `out/run_cycle_00X.log`, it looked like nothing was happening.
- **Resource errors late in the run:** (disk-full, temp spill, binder errors) occurred after long stages. If the log wasn’t tailed, it looked like a hang.

Cycle_008 fixed some of this with:
- consistent stage heartbeats (`START ... / DONE ... (Xs)`),
- explicit progress counters during null loops,
- and an `exitcode` file.

**Recommended additional operational improvements:**
- Write a machine-readable heartbeat file (e.g. `out/heartbeat.json`) updated every stage and every N tasks:
  - `{"stage":"matched nulls","ts":"...","progress":{"done":150,"total":224}}`
- Add a top-level `try/except` around `main()` that logs the exception *and* writes `out/FAILED.json` with traceback, last stage, and config snapshot.
- Add a `--resume-from <stage>` option or “checkpoint markers” so failures don’t require rerunning everything.

## 5) The big structural improvement: stop persisting giant intermediates

Cycle_008 is the best model for how to avoid multi-GB per-cycle DBs:

- Use **TEMP** tables for large intermediates (`bars_*`, `opp_*`, token tables, idx tables).
- Persist only:
  - `xev_by_fold`, `xev_by_regime`
  - `gating_entry_*`
  - compact candidate sets / null outputs (JSON)
- Prefer writing outputs to **CSV/JSON** as the canonical artifacts, not a giant DB.

Concrete pattern:
- `duckdb.connect(':memory:')` + `ATTACH src results.duckdb READ_ONLY`
- compute everything in memory / temp
- `COPY (...) TO out/*.csv`
- optionally `ATTACH out_db` and `CREATE TABLE out_db.xev_by_fold AS SELECT ...` for a small persisted DB

If we want a queryable DB for later debugging, keep it small (cycle_008 style).

## 6) Reduce duplication across cycles: shared “bar cache”

Even without copying ticks, we currently repeat the expensive preprocessing (tick → 1s bars + features) per cycle.

Improvement options:

- **Shared derived cache DB**:
  - Build once: `artifacts/bars_cache.duckdb` (or Parquet files) keyed by `(job_id, day, ts)`.
  - Include stable fields: bid/ask/mid/spread_bps/tick_count/staleness_s/ret_1s/ret_5s/rv_* etc.
  - Each cycle attaches the cache read-only and avoids recompute.
- **Session-aware grids**:
  - Instead of generating 1s grid across `min_ts..max_ts` (which may include long quiet periods), restrict to known trading session windows (if available) or to “active” spans.

The cache approach makes runs faster and prevents repeated intermediate materialization.

## 7) Null tests: avoid DuckDB temp spills by design

Cycle_007’s expanded nulls and early cycle_008 iterations spilled huge DuckDB temp files (disk exhaustion). The robust pattern is:

- Keep DuckDB responsible for **small** filtered extracts.
- Prefetch into Python for the fold’s small test window (e.g., 5 days) and compute nulls in memory.
- Avoid building large `pnl_by_idx_*` tables for all data if you only need 5 test days per fold.

This is exactly how cycle_008 ended up: per-fold prefetch into arrays, then null loops operate on those arrays.

## 8) Recommended prioritized roadmap

### P0 — immediately (no research logic changes)
- Standardize the “runner wrapper”:
  - always produce `out/run.log`, `out/exitcode`, `out/heartbeat.json`, `out/FAILED.json`.
- Adopt cycle_008 persistence rules for future cycles:
  - TEMP for intermediates; persist only final outputs.

### P1 — medium effort, big payoff
- Introduce a shared `bars_cache` (DuckDB or Parquet) so cycles don’t rebuild bars/features repeatedly.
- Convert Track B to SQL binning (or a very small extracted dataset), no more `fetchall()` of large samples.
- Compute Track C tokens only on a bounded subset (e.g. opportunity timestamps or diagnostics on one horizon).

### P2 — clean architecture
- One “research DB” with schemas per cycle (optional), storing **only final tables**.
- A unified `run_cycle_common.py` library (bars, thresholds, folds, gating eval, null harness) to reduce drift and accidental inconsistencies across cycle scripts.

