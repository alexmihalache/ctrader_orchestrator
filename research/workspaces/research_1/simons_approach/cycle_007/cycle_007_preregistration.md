# cycle_007 — Pre-registration (freeze before running)

This is the frozen spec for cycle_007. It is designed to address the cycle_006 blockers:
- remove exit-lookahead from gating (“quote quality” and “spread quality” must be entry-only),
- expand microstructure-consistent nulls to actual candidate pockets,
- keep the run bounded and reproducible.

## 1) Null hypothesis (H0)
Conditional on price-derived information, opportunities have ~0 expected value before costs and negative expected value after realistic costs.

## 2) Data scope (frozen)
- DuckDB: `artifacts/results.duckdb`
- Ticks: `plugin__tickcapture__ticks`
- Symbol: `NAS100_SB`
- Day set: 90-day manifest, one job per day, min ticks/day threshold (see `cycle_007/config.json`).

## 3) Horizons (frozen)
Seconds:
- 5, 10, 30, 60, 180, 300, 900, 1800, 3600

## 4) Entry-only tradability labels (frozen)
Let:
- `entry_quote_age_s` = staleness at entry
- `entry_spread_pct` = within-day spread percentile at entry
- `QFRESH = 1s`, `SPREAD_OK = 80`

Define:
- `quote_quality` = `'fresh_fresh'` iff `entry_quote_age_s <= QFRESH`, else `'stale_involved'`
- `spread_quality` = `'spread_ok'` iff `entry_spread_pct <= SPREAD_OK`, else `'spread_wide'`

Exit-quality fields may be logged for diagnostics, but must not be used by entry-time gating rules.

## 5) Hypotheses (frozen)

### H_E7 (Entry-only gating viability)
There exists an entry-only gating rule that improves:
- mean quoted xEV vs baseline (avoided-loss improvement > 0), and
- ES5 (tail mean) vs baseline,
and is stable across days (>60% test days improved), stable across folds, and robust to threshold perturbation.

### H_B7 (Directional pocket viability under entry-only constraints)
Candidate pocket set A (`move_5s_cross/extreme/follow @ 1800s, 3600s`) is evaluated under entry-only tradability filters and must meet promotion criteria to be promoted.

### H_C7 (Microstress pocket viability under entry-only constraints)
Candidate pocket set B (top-K microstress regime pockets selected from TRAIN only) must meet promotion criteria to be promoted.

## 6) Walk-forward (frozen)
- Train window: 10 days
- Test window: 5 days
- Step: 5 days
- Embargo: 300s

## 7) Null models (frozen)
For candidate sets A/B/C:
- time-shift null (per day)
- timestamp jitter null (±30s, ±60s)

Block/bootstrap and permutation are run as secondary diagnostics.

## 8) Promotion criteria (frozen)
Promote only if ALL hold:
- positive test xEV (or positive avoided-loss improvement for gating)
- rejects block/bootstrap and at least one microstructure-consistent null (time-shift or jitter)
- stability: >60% test days positive/improved
- robust to perturbation (±10–20%)
- implementable: entry-only (no exit-lookahead)

## 9) Kill criteria (frozen)
If entry-only gating collapses AND no pocket survives stability + nulls, kill the tick-only alpha thread for this feed/opportunity family (or pivot to executed-layer research in a new cycle).

