TRK: BARCAPTURE_V2
TASKID: BARCAPTURE_V2-20260115-001-tick-built-rich-bars
SCID: 20260115-001

# Objective
Produce a minimal, implementation-ready plan for `barcapture_v2`: build bars directly from ticks, compute a rich per-bar “inside view” using online aggregations (no tick dumps), and flush outputs frequently to keep memory bounded.

# Constraints / Non-goals
- No code changes in this task; documentation only.
- Do not store all ticks; compute per-bar features online (O(1) state per bar/timeframe).
- Avoid heavy per-bar lists (medians/quantiles) unless explicitly needed; prefer streaming stats.
- Bars should be written primarily on **close**; optionally write a final partial bar on stop (explicitly flagged).
- Keep output payload much smaller than raw ticks.

# Touchpoints (files/modules)
- Reference implementations:
  - `research/shared/strategies/barcapture_v1/barcapture_v1/barcapture_v1.cs`
  - `research/shared/strategies/tickcapture_v1/tickcapture_v1/tickcapture_v1.cs`
  - External example: `<your_path>/cAlgo/Sources/Robots/tickcapture_v1/tickcapture_v1/tickcapture_v1.cs`
- Likely new strategy location (future implementation, not in this task):
  - `research/shared/strategies/barcapture_v2/`

# Minimal plan (tick → rich bar, memory-bounded)
## 1) Bucketing (build bars from ticks)
- **Bar boundaries**: time-bucket by flooring tick UTC time to an interval:
  - `bar_open = floor_utc(Server.Time, interval_seconds)`
  - a bar is **closed** when a tick arrives with `floor_utc(time) > current_bar_open`
- **Multi-timeframe**: for each configured interval, maintain an independent `BarState`.
- **Clock source**: use `Server.Time` (UTC) for determinism in backtest/live.
- **Catch-up**: if a time gap spans multiple intervals, emit:
  - the completed current bar
  - optional empty bars (default off; if on, emit with `tick_count=0` and carry-forward last prices explicitly flagged)

## 2) Online per-bar aggregates (no tick retention)
Compute and update these on every tick (all O(1) memory):
- **Prices** (bid/ask/mid): open/high/low/close; mid range/body + **CLV** (close location value) for mid.
- **Counts**: tick_count; bid_up/down tick counts; ask_up/down tick counts; bid_change_count; ask_change_count.
- **Spread (level + dynamics)**:
  - open/high/low/close
  - mean + variance (Welford) for spread level
  - `spread_change_count`
  - **`spread_twap`** (time-weighted avg spread over the bar) via accumulating \( \sum spread_t \cdot \Delta t \)
- **Path moments (mid)** (highest signal pulled from `barcap_detailed`):
  - `sum_abs_dmid`, `sum_sq_dmid` (realized variance proxy)
  - `zero_dmid_count`, `sign_change_count`, `max_run_len`
- **Extrema timing**: `t_of_high_sec`, `t_of_low_sec` (time-of-first strictly-new high/low within bar; default 0 if no new extreme beyond open).
- **Intensity**:
  - update_count
  - mean/max tick gap (ms)
  - first/last update offset in ms from bar open (`first_update_ms`, `last_update_ms`)

### Feature groups (optional, behind toggles)
- **Quote movement decomposition** (from `barcap_detailed`):
  - counts: `qm_both_up/down`, `qm_bid_only_up/down`, `qm_ask_only_up/down`
  - directional mid sums: `sum_pos_dmid`, `sum_neg_dmid`
- **Asymmetric quote “who moved first”** (simplified):
  - counts for bid-only vs ask-only vs both changes
  - optional: magnitude sums and/or duration sums (duration requires integrating between ticks, like TWAP spread)
- **Staleness seconds**: `stale_seconds` via `bool[]` second-bucket bitmap
  - default **off** except for small intervals (to avoid `O(interval_seconds)` memory for large bars)

## 3) Output format (compact but “inside” the bar)
- **Files**: one per interval, consistent with v1 naming:
  - `{Symbol}_bars__{TfCodeOrSec}__{FileNameSuffix}.csv(.gz)`
- **Rows**: write on bar close; optionally write a final partial bar on stop with `is_partial=1`.
- **Columns (core)** (selected “highest-signal” subset; intentionally smaller than `barcap_detailed`):
  - `tf,open_time,close_time,is_partial`
  - `bid_open,bid_high,bid_low,bid_close`
  - `ask_open,ask_high,ask_low,ask_close`
  - `mid_open,mid_high,mid_low,mid_close`
  - `mid_range,mid_body,clv_mid`
  - `tick_count,bid_up_ticks,bid_down_ticks,ask_up_ticks,ask_down_ticks,bid_change_count,ask_change_count`
  - `spread_open,spread_high,spread_low,spread_close,spread_mean,spread_std,spread_change_count,spread_twap`
  - `sum_abs_dmid,sum_sq_dmid,zero_dmid_count,sign_change_count,max_run_len`
  - `t_of_high_sec,t_of_low_sec`
  - `update_count,gap_mean_ms,gap_max_ms,first_update_ms,last_update_ms`

## 4) Flush / memory policy (bounded)
- **Per-timeframe line buffer** (like `barcapture_v1`): `List<string>` protected by a lock.
- **Flush triggers**:
  - periodic `Timer` flush every N seconds (default 5)
  - immediate flush when buffer exceeds `MaxBufferedLines` (guard for extreme tick rates)
- **OnStop**:
  - close any open bars (optionally write as partial) and flush buffers
  - dispose writers/streams safely

## 5) Feature selection from `barcap_detailed` (what we keep vs skip)
### Keep (high value / low complexity / online)
- **Mid bar derived shape**: `mid_range`, `mid_body`, `clv_mid`.
  - Why: cheap summary of bar microstructure beyond OHLC.
- **Path moments**: `sum_abs_dmid`, `sum_sq_dmid`, `sign_change_count`, `max_run_len`, `zero_dmid_count`.
  - Why: captures “chop vs trend”, realized activity, and direction persistence without storing ticks.
- **Extrema timing**: `t_of_high_sec`, `t_of_low_sec`.
  - Why: “where did the move happen” inside the bar; very compact signal.
- **Intensity basics**: `gap_mean_ms`, `gap_max_ms`, `update_count`, `first_update_ms`, `last_update_ms`.
  - Why: differentiates “quiet bar” vs “active bar”; bounded and robust.
- **Spread TWAP**: `spread_twap` (plus spread OHLC + mean/std).
  - Why: spread quality is microstructure-critical; TWAP is more meaningful than simple average when ticks are irregular.
- **(Optional)** Quote movement decomposition counts.
  - Why: informative about bid/ask micro-dynamics; still O(1) state.

### Skip for v2-minimal (defer) + why
- **Indicators (SMA/EMA/RSI/ATR)** from built-in bars.
  - Why: not tick-internal; easy to recompute offline from bar series; adds dependencies and payload.
- **Multi-scale rolling windows (4/8/16/32m)**.
  - Why: additional state + complexity; can be computed downstream from the emitted bar features if needed.
- **List-heavy stats (medians of bid/ask step sizes, tick-gap medians)**.
  - Why: requires per-bar lists and sorting; memory/CPU risk in long/high-tick runs; prefer mean/max (online).
- **Spread level duration histogram (`spread_level_durations`)**.
  - Why: dictionary can grow; serialization overhead; if needed later we can add a capped/top-K or quantized version.
- **Full “resample breadcrumbs” suite (prefix/suffix run details, first/last nonzero return magnitudes, etc.)**.
  - Why: higher implementation complexity for marginal incremental signal beyond `sign_change_count/max_run_len/first&last_update_ms`.
- **Session flags / spread regime id mapping**.
  - Why: can be joined offline by timestamp; keep v2 core purely tick-derived.

## 6) Remaining simplifications (intentional)
- No per-bar lists for medians/quantiles (can be added later behind a toggle using approximate sketches).
- No calendar-month bucketing in v2-minimal.

# Acceptance criteria
- A documented plan that specifies:
  - how bars are bucketed from ticks (time alignment, multi-timeframe handling)
  - a minimal “rich bar” schema (columns) computed from ticks without storing ticks
  - flush strategy (timer + max-buffer guard) and memory bounds
  - explicit design decisions and simplifications vs the external example
- Track artifacts created/updated per `/task_begin` gate.

# Verification commands
- Sanity (existing build still works):
  - `dotnet build "research/shared/strategies/barcapture_v1/barcapture_v1/barcapture_v1.csproj"`
- When `barcapture_v2` is implemented later:
  - `dotnet build "research/shared/strategies/barcapture_v2/barcapture_v2/barcapture_v2.csproj"`

# Stop criteria
- The new `BARCAPTURE_V2` track exists with CURRENT + initial checkpoint.
- The task envelope files exist and contain the minimal plan + decisions.
