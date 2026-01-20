# barcapture_v2 (spec + plan)

Build **time-bucket bars directly from ticks** and emit a compact “inside-the-bar” feature set that is **much smaller than raw tick dumps**, while keeping runtime memory bounded via frequent flushing.

This is intentionally **more minimal than** `/Users/alexmihalache/cAlgo/Sources/Robots/barcap_detailed/barcap_detailed/barcap_detailed.cs`, but pulls over the **highest-signal** ideas that remain **online/O(1)**.

## Objectives
- Build bars from ticks (no `MarketData.GetBars(...)` dependency for the bar itself).
- Capture “inside bar” microstructure with **online aggregates** (no per-bar tick storage).
- Flush frequently and cap buffers to stay memory-bounded for long runs.

## Non-goals (v2-minimal)
- Persist or export all ticks.
- Per-bar lists + sorting (medians, quantiles) by default.
- Multi-scale rolling windows (can be computed downstream).
- Indicator features (SMA/EMA/RSI/ATR) from built-in bars (compute offline if needed).

## 1) Bar construction (tick → bar bucketing)
- **Clock**: use `Server.Time` (UTC) for determinism in backtest/live.
- **Alignment**: `bar_open = floor_utc(nowUtc, interval_seconds)`.
- **Lifecycle**:
  - On tick: compute `aligned = floor_utc(nowUtc, interval_seconds)`.
  - If `aligned != current_bar_open`: **close** current bar (emit 1 row), then start a new bar at `aligned`.
- **Multi-timeframe**:
  - Maintain independent `BarState` per configured interval (e.g. `s5`, `m1`, `m5`).
  - Each tick updates all active `BarState`s.
- **Catch-up gaps**:
  - Default: close the previous bar, then start the next bar at the tick’s aligned bucket.
  - Optional (off by default): emit explicit empty bars (flagged) for missing buckets.

## 2) Output model
### Files
One file per interval (consistent with v1 style):
- Filename: `{Symbol}_bars__{TfCodeOrSec}__{FileNameSuffix}.csv.gz` (or `.csv` if gzip disabled)

### Write policy
- Write only **closed bars** during the run.
- Optionally write a final partial bar on stop with `is_partial=1` (explicitly flagged).

### Columns (core, selected highest-signal subset)
Time / identity:
- `tf`
- `open_time` (UTC, `yyyy-MM-dd HH:mm:ss.fff` recommended)
- `close_time` (UTC)
- `is_partial` (0/1)

Bid/Ask/Mid OHLC:
- `bid_open,bid_high,bid_low,bid_close`
- `ask_open,ask_high,ask_low,ask_close`
- `mid_open,mid_high,mid_low,mid_close`

Mid bar shape:
- `mid_range` (= `mid_high-mid_low`)
- `mid_body` (= `mid_close-mid_open`)
- `clv_mid` (close location value in \([-1,1]\), robustly 0 when `mid_range≈0`)

Tick dynamics (counts):
- `tick_count`
- `bid_up_ticks,bid_down_ticks`
- `ask_up_ticks,ask_down_ticks`
- `bid_change_count,ask_change_count` (non-zero moves only; use `eps` around `Symbol.TickSize`)

Spread (level + dynamics):
- `spread_open,spread_high,spread_low,spread_close`
- `spread_mean,spread_std` (Welford online mean/variance)
- `spread_change_count`
- `spread_twap` (time-weighted spread average via \(\sum spread_t \cdot \Delta t\) / \(\sum \Delta t\))

Mid path moments (online):
- `sum_abs_dmid`
- `sum_sq_dmid` (realized-variance proxy)
- `zero_dmid_count`
- `sign_change_count` (ignoring zeros)
- `max_run_len` (ignoring zeros)

Extrema timing:
- `t_of_high_sec,t_of_low_sec` (time-of-first strictly-new high/low within bar; 0 if no new extreme beyond open)

Intensity:
- `update_count`
- `gap_mean_ms,gap_max_ms` (from tick-to-tick deltas)
- `first_update_ms,last_update_ms` (offset from bar open)

## 3) Optional feature groups (behind toggles)
These are retained as ideas, but **not part of the v2 core schema**.

- **Quote movement decomposition**
  - `qm_both_up/down`, `qm_bid_only_up/down`, `qm_ask_only_up/down`
  - `sum_pos_dmid`, `sum_neg_dmid`
  - Rationale: good microstructure signal; still O(1); add only if used downstream.

- **Asymmetric quote “who moved first” (simplified)**
  - counts for bid-only vs ask-only vs both changes
  - optional: magnitude sums and/or duration sums (duration uses \(\Delta t\) integration like `spread_twap`)
  - Rationale: potentially useful; keep optional to avoid widening payload prematurely.

- **Staleness seconds**
  - `stale_seconds` via `bool[interval_seconds]` second-bucket bitmap
  - Default: off except for small intervals, since memory is `O(interval_seconds)`.

## 4) Features explicitly rejected (for v2-minimal) and why
Pulled from the detailed reference(s) but not selected for v2 core:
- **Built-in indicators (SMA/EMA/RSI/ATR)**:
  - Not tick-internal; cheap to recompute offline from the emitted bar series; increases payload and coupling.
- **Multi-scale rolling windows (4/8/16/32 min)**:
  - Adds persistent state + complexity; can be computed downstream from bar features as needed.
- **List-heavy stats (medians of step sizes, tick-gap medians)**:
  - Requires per-bar lists + sorting; can blow memory/CPU in long/high-tick runs; mean/max is online and robust.
- **Spread level duration histogram (`spread_level_durations`)**:
  - Dictionary growth + serialization overhead; if needed later, implement a capped/top-K or quantized version.
- **Full “resample breadcrumbs” suite**:
  - More implementation complexity for marginal incremental signal vs the chosen core path/run/timing features.
- **Session flags / spread regime id mapping**:
  - Joinable offline by timestamp; keep v2 core purely tick-derived.

## 5) Flush + memory policy (must-have)
- Maintain a lock-protected per-interval line buffer (like `barcapture_v1` / `tickcapture_v1` patterns).
- Flush triggers:
  - periodic `Timer` flush every N seconds (default 5)
  - immediate flush when buffer exceeds `MaxBufferedLines` (guard for extreme tick rates)
- On stop:
  - close bars (optionally write partial bar), flush buffers, dispose streams.

## 6) Implementation steps (plan)
1) **Scaffold** `research/shared/strategies/barcapture_v2/barcapture_v2/` as a cTrader Automate robot project (net6.0 like v1).
2) Implement:
   - `BarState` per interval: contains online accumulators + last tick time + last mid/spread.
   - `StartNewBar(alignedOpen)` and `FinalizeBar(closeTime,isPartial)` producing one CSV line.
3) Output plumbing:
   - One writer per interval; gzip optional; header written once.
   - Timer flush + max-buffer flush guard.
4) Validate:
   - compile
   - run in backtest for a short window and verify row counts, bar boundaries, and that memory stays bounded.

## Verification commands
- Baseline reference build (already works):
  - `dotnet build "research/shared/strategies/barcapture_v1/barcapture_v1/barcapture_v1.csproj"`
- Once implemented:
  - `dotnet build "research/shared/strategies/barcapture_v2/barcapture_v2/barcapture_v2.csproj"`

