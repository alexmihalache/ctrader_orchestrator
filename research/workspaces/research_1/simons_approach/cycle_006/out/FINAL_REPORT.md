# cycle_006 — Final Research Report (Simons-style xEV, null-first)

## Executive summary

Cycle_006 ran a **tick-only** Simons-style alpha discovery loop on **`NAS100_SB`** using existing ticks in `artifacts/results.duckdb` (table `plugin__tickcapture__ticks`). We evaluated opportunity-level **xEV** across a horizon ladder and cost layers (mid/quoted), stratified by quote quality, with walk-forward splits and multiple null models.

**High-level outcome**:
- The **quoted cost floor** is approximately constant at **-1.068 bps** across all tested horizons (5s → 3600s), consistent with persistent spread drag in this feed/regime.
- The best-looking quoted-layer “alpha pocket” (`move_5s_cross / extreme / follow @ 3600s`, fresh+normal spread) shows **positive mean xEV** but **fails stability** (≈51% positive days on test, threshold is 60%).
- Bounded null tests do **not** provide evidence of null rejection for the pre-registered candidate set (no strong block/bootstrap p-values; microstructure-consistent nulls do not support a positive pocket).
- Gating using **quote-quality labels** improves mean and ES5 materially, but the current gate definition includes **exit quote conditions** (not knowable at entry), making it **not implementable** as a real-time gate as written.

**Decision (cycle_006)**:
- **Promote: none.**
- **Iterate:** re-score gating using **entry-only** gates (implementable), then re-run stability + null checks on any surviving pockets.
- **Kill:** not yet (defer until entry-only gating is evaluated).

---

## Objective and constraints

### Objective
Run a decisive, null-first, xEV-based alpha discovery cycle on ~90 tick days to determine whether any opportunity-context pocket shows tradeable expectancy after realistic quoted costs, or whether the deliverable should shift to robust “negative alpha” gating.

### Constraints (from `.cursor/rules/alpha_research.mdc`)
- Default stance: **null hypothesis** (H0) is ~0 before costs and negative after costs.
- Evaluate using **xEV per opportunity**, not PnL/Sharpe.
- Compare multiple **branches** and multiple **representation tracks** under identical evaluation settings.
- Use **microstructure-consistent nulls** and **walk-forward** validation.
- Promote ≤ 3 hypotheses per cycle; most ideas should be killed.

---

## Data and reproducibility

### Data source
- DuckDB: `artifacts/results.duckdb`
- Tick table: `plugin__tickcapture__ticks`
- Symbol: `NAS100_SB` (as resolved via `job_metrics.symbol`)

### Day selection / manifest
We built a 90-day manifest selecting **one best tick job per day**:
- filter: `ticks_per_day >= 80_000`
- preference: `tickcapture_v1` over `tickcapture_v0`
- prefer `runs.status='ok'` when present

Manifest produced:
- `simons_approach/cycle_006/manifests/tick_jobs_cycle_006__NAS100_SB.json`
  - days: **90**
  - range: **2024-01-02 → 2024-05-09**

### Environment
Use the repo virtual environment:

```bash
source .venv/bin/activate
```

### How to reproduce

```bash
source .venv/bin/activate

# 1) Build day manifest
python simons_approach/cycle_006/build_manifest_cycle_006.py

# 2) Run full cycle (expensive; includes null loops)
python simons_approach/cycle_006/run_cycle_006.py

# 3) If a run stops after nulls, resume Track A/B/C + gating from the cycle DB
python simons_approach/cycle_006/resume_cycle_006_after_nulls.py
```

Expected key artifacts:
- `simons_approach/cycle_006/out/cycle_006.duckdb`
- `simons_approach/cycle_006/out/xev_by_fold.csv`
- `simons_approach/cycle_006/out/null_tests.json`
- `simons_approach/cycle_006/out/xev_by_regime.csv`
- `simons_approach/cycle_006/out/trackB_continuous_kernel.json`
- `simons_approach/cycle_006/out/xev_by_seq3_top300_test_60s_quoted.csv`
- `simons_approach/cycle_006/out/gating_summary.csv`
- `simons_approach/cycle_006/out/gating_stability.csv`
- `simons_approach/cycle_006/out/gating_tail.csv`

---

## Methodology (what was computed)

### Bar construction
- Built **1-second bars** from ticks using last quote per second.
- Created full 1-second grid per day and **forward-filled** quotes.
- Computed **staleness** (seconds since last tick at each 1s bar).

### Quote quality stratification (as implemented in cycle_006)
Defaults:
- `QFRESH = 1s`
- `SPREAD_OK = within-day spread percentile <= 80`

Per opportunity and horizon exit, label:
- `quote_quality`: `fresh_fresh` vs `stale_involved`
- `spread_quality`: `spread_ok` vs `spread_wide`

**Important limitation:** these labels use both **entry and exit** quote conditions (exit not known at entry).

### Opportunities (logged regardless of trading)
All opportunities are discrete events:
- `move_5s_cross`: abs 5s mid return crosses train-derived threshold band; direction policies: **fade** and **follow**
- `vol_spike`: rv_short/rv_long crosses train-derived threshold; direction policies: long/short
- `microstress`: stress_on/stress_off transitions based on spread/tick-rate/staleness proxies; direction policies: long/short

### Outcomes and xEV
Horizon ladder (seconds):
- 5, 10, 30, 60, 180, 300, 900, 1800, 3600

Cost layers:
- `mid`: direction × (mid_f / mid - 1) in bps
- `quoted`: direction × (bid/ask round-trip) in bps
- executed-layer was **not** evaluated in cycle_006 (tick-only run)

### Walk-forward validation
Rolling fold scheme:
- train: 10 days
- test: 5 days
- step: 5 days
- embargo: 300s

### Null models
We ran (per pre-registration):
- permutation null (degenerate for mean; included for completeness)
- block/bootstrap null (dependence-aware)
- time-shift null (circular shifts within day)
- timestamp jitter null (±30s and ±60s within day)

In cycle_006, the microstructure-consistent nulls were evaluated on a **bounded context set** (pre-registered for speed / falsification):
- family: `move_5s_cross`
- bucket: `high`
- direction_policy: `fade` and `follow`
- horizons: 60s, 180s, 900s
- quoted layer, `fresh_fresh` and `spread_ok`

Outputs: `out/null_tests.json`

---

## Results

### 1) Cost floor and feasibility (edge budget)

**Quoted cost floor** (control_random, quoted layer):
- Approximately constant across horizons at **-1.067747849 bps** (see `out/cost_floor_by_horizon.csv`).

Implication: at these horizons, the feed behaves like a roughly flat spread drag in bps, so any quoted-layer edge must exceed ~1.07 bps in expectation to break even.

**Edge budget diagnostic**:
- `out/edge_budget_by_horizon.csv` is positive across horizons (best mid-layer pockets on train exceed the measured cost floor), so the thread is **not mathematically dead** by edge-budget alone.

### 2) Branch B (longer-horizon quoted alpha): best pocket and why it fails promotion

The best-looking **quoted-layer** pocket (test, `fresh_fresh` & `spread_ok`) was:
- `move_5s_cross / extreme / follow / 3600s`
  - overall test mean (opportunity-weighted): **+0.272 bps**, \(n=2253\) opportunities
  - day-level test mean: **+0.486 bps**, \(n=2253\) (see `out/alpha_pocket_stability_3600s_extreme_follow.csv`)
  - **stability**: test fraction positive days ≈ **0.5125** (51.25%), below the pre-registered threshold (>60%)

This fails promotion criteria due to insufficient day-level stability.

### 3) Branch C (post-stress / recovery): regime pockets exist, but need stricter implementability checks

Track A regime binning finds some large positive-xEV pockets (example, test quoted, `fresh_fresh` & `spread_ok`):
- `microstress / stress_off / short / persist_bin=p75 / rv_bin=v50 / 3600s`
  - mean xEV ≈ **+6.878 bps**, \(n=5196\) (from `xev_by_regime`)

However, cycle_006 did **not** run microstructure-consistent nulls for these `microstress` regime pockets, and (critically) these pockets are extremely sensitive to:
- how “stress_off” is defined,
- and whether the tradability filters use exit information.

Given the current quote-quality stratification includes exit conditions, these pockets require re-validation under implementable gating (entry-only) before any promotion consideration.

### 4) Branch E (negative alpha / gating): strong tail improvements, but current gate is not implementable

We evaluated gating against a baseline policy:
- baseline: `move_5s_cross / fade` opportunities, quoted layer
- gated policies: replace gated opportunities’ pnl with 0.0 and recompute expectation (“skip trade”)

On **test**, the “quote_quality” gate shows consistent improvements in both mean and ES5. Examples:
- horizon 60s:
  - mean improvement: **+0.172 bps**
  - ES5 improvement: **+0.469 bps**
- horizon 900s:
  - mean improvement: **+0.185 bps**
  - ES5 improvement: **+1.885 bps**
- horizon 3600s:
  - mean improvement: **+0.269 bps**
  - ES5 improvement: **+6.669 bps**

Sources:
- `out/gating_tail.csv` (mean + ES5)
- `out/gating_stability.csv` (fraction of days improved; mostly ~1.0)

**But**: the current `quote_quality`/`spread_quality` flags used in gating incorporate **exit quote conditions**, which are not observable at entry, so this cannot be used as a real-time gate as written.

The “stress_on” gate is implementable (entry-only) but much smaller:
- mean improvement around **+0.024 to +0.028 bps** depending on horizon (see `out/gating_stability.csv`).

### 5) Representation tracks comparison (required)

#### Track A — Regime bins
- Produces some large positive pockets (notably `microstress/stress_off/short` at long horizons), but they need:
  - entry-only implementability constraints,
  - and null testing beyond the bounded `move_5s_cross` set.

#### Track B — Continuous conditioning (1D kernel on move5)
- `trackB_continuous_kernel.json` shows mild improvement across predicted deciles, but decile-10 remains negative:
  - horizon 60s: decile-0 ≈ -0.747 bps vs decile-9 ≈ -0.617 bps
  - horizon 180s: decile-0 ≈ -0.744 bps vs decile-9 ≈ -0.624 bps
- Interpretation: conditioning helps a bit, but does not overcome quoted costs in these setups.

#### Track C — Sequence structure (seq3)
- The most supported sequences at 60s quoted remain negative (top-by-support pockets are negative), suggesting no short-horizon edge under quoted costs in these features (see `out/xev_by_seq3_top300_test_60s_quoted.csv`).

### 6) Null model outcomes (required)

Bounded-context null results summary (`out/null_tests.json`):
- contexts evaluated: **4** (high bucket × {fade, follow} × horizons {60,180,900} with tradable quote filters)
- smallest two-sided block/bootstrap p-value observed: **~0.166**
- time-shift and jitter do not provide consistent support for positive pockets in the bounded set.

Interpretation: within the bounded pre-registered null-evaluation set, we do not have evidence to reject H0.

---

## Decision and recommendations

### Promotion decision
**Promote: none** (no hypothesis meets all pre-registered criteria: positive test xEV + null rejection + stability + robustness + non-artifact).

### What to do next (highest value)
1) **Fix implementability of quote-quality gating**:
   - Redefine gates using **entry-only** information (entry staleness, entry spread percentile, stress_at_entry).
   - Recompute avoided-loss + ES5 + day-level stability.
2) If any pocket remains positive and stable under entry-only constraints:
   - extend time-shift/jitter null testing to that pocket/horizon (microstructure-consistent evidence).
3) If executed-layer probe jobs exist (or are added), evaluate H_A (execution alpha) under executed costs.

### Kill trigger
If after entry-only gating re-evaluation:
- quoted-layer xEV remains negative across horizons/contexts, and
- nulls do not reject, and
- no implementable gating yields meaningful avoided-loss under realistic constraints,
then kill this thread for this dataset.

---

## Artifacts produced

Primary:
- `out/cycle_006.duckdb`
- `out/xev_by_fold.csv`
- `out/null_tests.json`
- `out/xev_by_regime.csv`
- `out/trackB_continuous_kernel.json`
- `out/xev_by_seq3_top300_test_60s_quoted.csv`
- `out/gating_summary.csv`
- `out/gating_stability.csv`
- `out/gating_tail.csv`
- `out/decision.md`

