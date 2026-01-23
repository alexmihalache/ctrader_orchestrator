# cycle_008 — Pre-registration (freeze before running)

This cycle is a tight follow-up to cycle_007. Goal: make the gating rule **fully implementable (past-only)** and make candidate null tests **apples-to-apples** with observed conditioning.

## 1) Null hypothesis (H0)
Conditional on price-derived information, opportunities have ~0 expected value before costs and negative expected value after realistic costs.

## 2) Data scope (frozen)
- DuckDB: `artifacts/results.duckdb`
- Ticks: `plugin__tickcapture__ticks`
- Symbol: `NAS100_SB`
- Day set: 90-day manifest, one job per day (see `cycle_008/config.json`).

## 3) Horizons (frozen)
Seconds: 5, 10, 30, 60, 180, 300, 900, 1800, 3600

## 4) Entry-only / past-only tradability (frozen)
Let:
- `entry_quote_age_s` = staleness at entry, with `QFRESH = 1s`
- `entry_spread_bps` = \((ask-bid)/mid * 10,000\) at entry

We will compare two **past-only** spread gates:

- Gate A (**absolute threshold**): `entry_spread_ok_abs` iff `entry_spread_bps <= train_quantile(entry_spread_bps, q)` where \(q = 0.80\) and the quantile is computed from **train only** (per fold).
- Gate B (**rolling quantile**, past-only): `entry_spread_ok_roll` iff `entry_spread_bps <= rolling_quantile(entry_spread_bps, q, window)` where the rolling quantile uses only past bars within the day (e.g., last 1800s) with warmup.

Quote quality remains entry-only: `quote_quality='fresh_fresh'` iff `entry_quote_age_s <= QFRESH`, else `'stale_involved'`.

## 5) Hypotheses (frozen)

### H_E8 (Shippable gating)
At least one past-only spread gate (A or B) improves:
- mean quoted xEV vs baseline (avoided-loss improvement > 0), and
- ES5 (tail mean) vs baseline,
and is stable across days (≥70% test days improved at 1800s and 3600s), with retention meeting a practical threshold (reported).

### H_B8 / H_C8 (Candidate pockets with matched nulls)
Candidate pockets (cycle_007-style A/B/C sets) must survive:
- matched-conditioning nulls (time-shift + matched-jitter),
- day-level stability,
to be considered promotable. Directional alpha promotion remains unlikely; this is primarily a validation step.

## 6) Walk-forward (frozen)
- Train window: 10 days
- Test window: 5 days
- Step: 5 days
- Embargo: 300s

## 7) Null models (frozen)
Per fold, over that fold’s test days:
- time-shift null (within-day, matched conditioning)
- matched-jitter null (±30s, ±60s) with **rejection** until entry-only filters are satisfied

Block/bootstrap is computed as a secondary diagnostic.

## 8) Promotion criteria (frozen)
Promote only if ALL hold:
- implementable (entry-only + past-only; no within-day full-sample statistics),
- positive improvement (gating) / positive xEV (pockets) on test,
- rejects at least one matched null,
- stability and robustness.

## 9) Kill criteria (frozen)
If both past-only gates collapse (no ES5 improvement at long horizons) and matched nulls do not validate any pockets, we should kill the tick-only alpha thread for this feed/opportunity family (or pivot to executed-layer research in a new cycle).

