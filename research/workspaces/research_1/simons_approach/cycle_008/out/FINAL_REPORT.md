# cycle_008 — Final Research Report (past-only spread gates + matched-conditioning nulls)

## Executive summary

Cycle_008 was the “make gating shippable + make nulls apples-to-apples” follow-up to cycle_007.

**What changed (vs cycle_007):**
- Replaced within-day **spread percentiles** (lookahead) with **past-only** spread gates:
  - **Abs threshold**: train-derived `spread_bps` threshold (per fold), `spread_ok_abs := spread_bps <= threshold`.
  - **Rolling threshold**: past-only rolling quantile over a window (with warmup), `spread_ok_roll`.
- Rebuilt candidate nulls as **matched-conditioning** nulls (time-shift + matched-jitter restricted to the same entry-only filter manifold).

**Primary result:** gating survives strongly under **past-only** definitions and is now implementable. Directional pockets remain **not promotable** under quoted costs when evaluated with matched-conditioning nulls.

## Plain-terms “so what”

- **The big win**: We can now define “bad to trade” conditions *without lookahead*, and avoiding those windows consistently reduces bad outcomes (tail risk) and improves average results.
- **This is not a buy/sell edge**: It’s a **risk/cost reduction layer** (a tradability gate) that can sit in front of other strategies.
- **What we should ship next**: a small reusable gate module with a clear policy output (ALLOW / COOLDOWN / SIZE_DOWN) and business-tunable retention targets.

## Run details (repro)

- Output DB: `simons_approach/cycle_008/out/cycle_008.duckdb`
- Exit code: `simons_approach/cycle_008/out/run_cycle_008.exitcode = 0`
- Inputs:
  - DuckDB: `artifacts/results.duckdb`
  - Table: `plugin__tickcapture__ticks`
  - Symbol: `NAS100_SB`
  - Manifest: `simons_approach/cycle_008/manifests/tick_jobs_cycle_008__NAS100_SB.json` (90 days: 2024-01-02..2024-05-09)
- Walk-forward: 10 train / 5 test / step 5 / embargo 300s (16 folds)

## What we measured

### Opportunity families (same spirit as cycle_007)

- `move_5s_cross`: event when 5s move crosses a fold-specific train threshold; directional policies include `fade` and `follow`.
- `microstress`: entry at stress transitions (`stress_on`, `stress_off`) with long/short directions.

### Cost layer

- All results here are **quoted** (crossing the spread).

### Entry-only filters

- `quote_quality`: `fresh_fresh` if `staleness_s <= 1s`, else `stale_involved`.
- `spread_quality` (abs gate): `spread_ok` if `spread_bps <= spread_ok_bps(fold, train_quantile=0.80)`, else `spread_wide`.
- `spread_quality_roll` (rolling gate): `spread_ok` if `spread_bps <= rolling_quantile(spread_bps, q=0.80, window=1800s)` after warmup (300s); else `spread_wide`.

## Results — H_E8 (Shippable gating)

Baseline for gating evaluation: `move_5s_cross / fade` on quoted PnL (avoided-loss framing: set PnL to 0 when “gated out”).

### Gate quality trade-off (test)

From `out/gating_entry_summary.csv` (TEST; n=339,847 baseline opportunities per horizon):

- **`entry_combo_abs`** (stress OR stale quote OR wide spread, using abs spread gate):
  - **retained** ≈ 0.874
  - xEV improvement:
    - 900s: **+0.139 bps**
    - 1800s: **+0.129 bps**
    - 3600s: **+0.120 bps**
- **`entry_combo_roll`** (same logic, using rolling spread gate):
  - **retained** ≈ 0.652
  - xEV improvement:
    - 900s: **+0.278 bps**
    - 1800s: **+0.270 bps**
    - 3600s: **+0.261 bps**

Interpretation: rolling gating is more aggressive (lower retention), and it buys more avoided-loss improvement.

### Tail-risk reduction (test)

From `out/gating_entry_tail.csv` (TEST):

- **Abs gate (`entry_combo_abs`)**:
  - 900s ES5 improvement: **+1.239 bps**
  - 1800s ES5 improvement: **+1.764 bps**
  - 3600s ES5 improvement: **+2.480 bps**
- **Rolling gate (`entry_combo_roll`)**:
  - 900s ES5 improvement: **+4.522 bps**
  - 1800s ES5 improvement: **+6.290 bps**
  - 3600s ES5 improvement: **+8.742 bps**

Interpretation: the rolling gate is a much stronger tail-risk suppressor, consistent with it filtering more aggressively.

### Day-level stability (test)

From `out/gating_entry_stability.csv` (TEST; frac days improved):

- **Abs combo**:
  - 900s: **0.8875**
  - 1800s: **0.8125**
  - 3600s: **0.7750**
- **Rolling combo**:
  - 900s: **0.9500**
  - 1800s: **0.8000**
  - 3600s: **0.7125**

Interpretation: both gates are stable at long horizons; abs-gate retains more flow, rolling-gate yields larger improvements at the cost of lower retention and slightly lower long-horizon stability.

### Important nuance (how to “promote” this)

Baseline quoted PnL is still negative (e.g. ~-0.73 bps mean in `gating_entry_tail.csv`). Gating is an **avoided-loss** lever: it makes “not trading” less bad, but it does not, by itself, create a positive standalone expectancy strategy.

This is still valuable: it is exactly the kind of layer that improves realized trading by reducing poor microstructure conditions.

## Results — pockets (H_B8 / H_C8)

### Unconditional “top pockets” (test)

From `out/xev_by_fold.csv` (TEST, quoted, `fresh_fresh` + `spread_ok_abs`, n≥500):
- Best-looking large-n items are mostly microstress-related and longer horizon.
- `move_5s_cross/high/follow @ 3600s` shows large mean in aggregate (**~+2.6 bps**) but is not pre-registered as a promotable pocket here and is vulnerable to selection bias without matched-null validation.

### Candidate set + matched-conditioning nulls

Null artifact: `out/null_tests_matched.json`.

What makes these nulls “matched”:
- **Observed** opportunities are filtered by the same entry-only rules used in trading (fresh + spread_ok_abs, plus regime bins when applicable).
- **Time-shift null** shifts within day *within the valid conditioning manifold*.
- **Matched-jitter null** jitters each opportunity time by ±J seconds but **rejects** jittered samples until the same conditioning filters are satisfied.

#### Candidate A (cycle_006 pocket retest)

- `A_move_extreme_follow_1800`:
  - mean observed (across folds): **-0.542 bps**
  - not promotable.
- `A_move_extreme_follow_3600`:
  - mean observed (across folds): **+0.248 bps**
  - **matched-jitter percentiles are near zero** (e.g. mean ~0.004 at 30s jitter), indicating the observed mean is not in a favorable tail vs matched nulls.

Conclusion: Candidate A fails matched null validation (no promotion).

#### Candidate B (top-K microstress regime pockets, selected on TRAIN only)

Some microstress pockets show large observed means on test, but null percentiles are not convincingly high (typical medians are not near 0.95+), so we cannot reject matched nulls robustly.

Conclusion: do not promote any candidate B pocket yet.

#### Candidate C (negative controls)

Negative controls behave as expected (generally negative observed xEV), supporting that the matched-null machinery is not spuriously “finding alpha everywhere”.

## Implementation / operational notes (what went wrong and what we fixed)

This run surfaced two operational issues that are now addressed in code:

- **Disk exhaustion** from DuckDB temp spills on large intermediates and null staging.
  - Fixed by making large intermediates TEMP, reducing materialization, and rewriting matched null staging to prefetch the fold’s 5 test days into Python arrays.
- A minor SQL bug (`{max_h}` not interpolated) during iteration was fixed; final run succeeded with exit code 0.

## Decision (cycle_008)

- **Promote**: gating as a reusable, implementable **tradability gate** concept.
  - Recommended defaults:
    - **`entry_combo_abs`**: higher retention (~0.87) with strong tail improvements.
    - **`entry_combo_roll`**: “risk-off” mode: lower retention (~0.65) with very strong tail suppression.
- **Do not promote**: any directional alpha pocket.

## Next steps (practical)

1. Productize gating into a small module that emits:
   - `ALLOW`, `COOLDOWN`, `SIZE_DOWN` + reason flags (`spread_wide`, `stale_quote`, `stress_on`).
2. Decide target retention (business constraint) and choose default gate:
   - abs gate for broader participation; rolling gate for stronger risk suppression.
3. Validate gating impact on any existing executed-layer strategies (it should reduce tail + costs).

## Artifacts

- `out/gating_entry_summary.csv`
- `out/gating_entry_stability.csv`
- `out/gating_entry_tail.csv`
- `out/xev_by_fold.csv`
- `out/xev_by_regime.csv`
- `out/candidate_set.json`
- `out/null_tests_matched.json`
- `out/decision.md`

## How to reproduce (copy/paste)

```bash
cd <repo_root>
source .venv/bin/activate

python simons_approach/cycle_008/build_manifest_cycle_008.py
python simons_approach/cycle_008/run_cycle_008.py

cat simons_approach/cycle_008/out/run_cycle_008.exitcode
```

