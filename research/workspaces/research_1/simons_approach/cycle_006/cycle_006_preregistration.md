# cycle_006 — Pre-registration (freeze before running)

This is the frozen spec for cycle_006, following `.cursor/rules/alpha_research.mdc` (null-first, xEV-centric, multi-branch + multi-track, strict promote/kill).

## 1) Null hypothesis (H0)

Conditional on price-derived information, opportunities have ~0 expected value before costs and negative expected value after realistic costs. Any apparent edge must survive:

- quoted costs,
- microstructure-consistent nulls,
- walk-forward stability,
- and perturbation/robustness checks.

## 2) Data scope (frozen)

- **DuckDB**: `artifacts/results.duckdb`
- **Ticks table**: `plugin__tickcapture__ticks` (symbol: `NAS100_SB`)
- **Day selection**: build a manifest of **90 days** by selecting one best tick job per day:
  - filter days with `best_ticks_per_day >= 80_000`,
  - prefer `tickcapture_v1` over `tickcapture_v0`,
  - require latest `runs.status = 'ok'` (when available).

## 3) Opportunity families (frozen definitions)

We evaluate discrete opportunity events (logged even if “no trade”):

### 3.1 `move_5s_cross`

Trigger when `abs(ret_5s(mid))` crosses a train-derived threshold band (quantiles on train only).

Direction policies (bounded set; no optimization):

- **fade**: \(d = -sign(ret_5s)\)
- **follow**: \(d = +sign(ret_5s)\)

### 3.2 `vol_spike`

Trigger when `rv_short/rv_long` crosses a train-derived threshold.

Direction policies:

- long (+1)
- short (-1)

### 3.3 `microstress`

Trigger on stress transitions:

- `stress_on`: spread/tick-rate/staleness stress turns on
- `stress_off`: stress turns off (recovery)

Direction policies:

- long (+1)
- short (-1)

## 4) Horizon ladder (frozen)

Seconds:

- 5, 10, 30, 60, 180, 300, 900, 1800, 3600

## 5) Quote quality stratification (frozen defaults)

All xEV reporting MUST be stratified by quote tradability:

- **freshness**: `entry_is_fresh` AND `exit_is_fresh` where `QFRESH = 1s`
- **spread quality**: within-day spread percentile <= 80 (pre-registered) at entry and exit

Report strata:

- `fresh_fresh` vs `stale_involved`
- `spread_ok` vs `spread_wide`

## 6) Branch hypotheses (frozen)

### H_B (Longer-horizon conditional alpha)

There exists at least one context pocket where **quoted-layer** \(xEV(H) > 0\) on out-of-sample for \(H \in \{300s, 900s, 1800s, 3600s\}\), and it rejects at least one microstructure-consistent null (time-shift or jitter), while remaining stable across days.

### H_C (Post-stress / recovery alpha)

Conditioning on stress transitions (stress_off / recovery windows), there exists a context pocket where quoted-layer xEV is materially improved vs unconditional, stable across folds, and not driven by stale quotes.

### H_E (Negative alpha detection / gating)

There exists at least one gating rule (e.g., “skip under stress_on” and/or “skip when quote-quality fails”) that yields **positive avoided-loss** and improves ES5 (tail loss) vs the baseline “trade all opportunities”, stable across folds and robust to threshold perturbation.

### H_A (Execution alpha) — optional

Executed-layer xEV is only evaluated if execution-probe runs exist for the same opportunity definitions. If not available, H_A is **not evaluated** in cycle_006.

## 7) Representation tracks (mandatory competition)

All tracks use identical opportunities, horizons, walk-forward, and nulls:

- **Track A**: regime/state bins (coarse quantiles)
- **Track B**: continuous conditioning (kNN neighborhoods; restrained; walk-forward)
- **Track C**: event/sequence conditioning (sequence length 2–3)

## 8) Walk-forward split (frozen)

Rolling scheme:

- Train window: 10 days
- Test window: 5 days
- Step: 5 days
- Embargo: 300s

## 9) Null models (frozen set)

All four:

1) permutation
2) block/bootstrap
3) time-shift (per day)
4) timestamp jitter (per day; \(J \in \{30s, 60s\}\))

## 10) Promotion / kill criteria (frozen)

### Promote a hypothesis only if ALL hold

- positive xEV (or positive avoided-loss for gating) **on test**
- rejects block/bootstrap and at least one of (time-shift, jitter)
- stability: >60% test days positive (or improved for gating)
- robust to perturbation (±10–20% thresholds)
- survives quote-quality stratification (not driven by stale/wide quotes)

### Kill criteria

Kill the thread for this dataset if:

- no hypothesis clears promotion, and
- cost floor / edge budget indicates gross edge required is implausible at all horizons.
