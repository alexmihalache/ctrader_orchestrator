# cycle_007 — Final Research Report (entry-only gating + candidate null expansion)

## Executive summary

Cycle_007 is the “make gating real” iteration after cycle_006. It:

- rewrote `quote_quality` and `spread_quality` to be **entry-only** (removing exit-lookahead),
- re-scored **entry-only gating** (avoided-loss mean + ES5 + stability),
- expanded microstructure-consistent null testing to a **bounded candidate set**.

**Key result**: entry-only gating still shows **strong, stable tail improvements** (ES5) and consistent mean improvement, but the current implementation still contains a remaining lookahead: `entry_spread_pct` is computed as a within-day percentile (future information unless replaced by a past-only estimator). Directional alpha remains **not promotable** under quoted costs, and candidate nulls require a matched-conditioning rerun.

## Plain-terms “so what”

- **What we got that’s real**: When market conditions are “worse to trade” (wider spreads / stress), **skipping trades materially reduces bad-tail outcomes** (ES5 improves a lot, especially at 15–60 minute horizons). This is the most valuable deliverable so far: a risk-control / trade-quality gate, not a prediction signal.
- **What we did NOT get**: A reliable, repeatable “buy/sell” edge that clears quoted costs. The best directional pocket is still small and doesn’t meet promotion standards.
- **What changed vs cycle_006**: We removed the obvious “cheat” (exit lookahead) from quote-quality gating. The improvements largely survived, which is encouraging.
- **What’s still blocking promotion**: The strongest gate uses `entry_spread_pct`, which is computed as a **within-day percentile** (you don’t know that percentile at the time of trade). Until we replace it with a past-only measure, we can’t ship/promote it as a real-time rule.
- **Business implication**: This work is trending toward a **“don’t trade in bad microstructure” module** that improves downside risk and expected costs. That’s immediately useful to improve real strategies—even if we never find a directional edge in this feed.
- **Next concrete step**: Replace within-day spread percentiles with a past-only gate (train-derived spread_bps threshold or rolling percentile), rerun gating + matched nulls. If the improvements persist, we can **promote gating** as a production module.

## Run details (repro)

- Output DB: `simons_approach/cycle_007/out/cycle_007.duckdb`
- Exit code: `out/run_cycle_007.exitcode = 0`
- Manifest: `simons_approach/cycle_007/manifests/tick_jobs_cycle_007__NAS100_SB.json` (90 days: 2024-01-02..2024-05-09)

## Entry-only gating results (H_E7)

Baseline: `move_5s_cross / fade`, quoted layer.

From `out/gating_entry_tail.csv` (TEST):

- `entry_spread_wide`:
  - mean improvement ≈ **+0.098 to +0.120 bps** across horizons
  - ES5 improvement grows strongly with horizon:
    - 900s: **+1.068 bps**
    - 1800s: **+1.781 bps**
    - 3600s: **+2.883 bps**
- `entry_combo` is similar:
  - 3600s ES5 improvement **+2.889 bps**
- `entry_stress_on` is smaller but highly retained (~0.98 of opportunities) and improves ES5 by **+0.878 bps** at 3600s.

From `out/gating_entry_stability.csv` (TEST):

- Stability is strong: e.g. `entry_combo` improves on **82.5%** of test days at 3600s and **91.25%** at 1800s; many shorter horizons are ~100% days improved.

### Implementability caveat (must fix before promotion)

`entry_spread_pct` is computed as a **within-day percentile** using the full day’s spread distribution. This is not available at entry time unless replaced by:

- a rolling percentile computed from past-only data, or
- an absolute spread threshold learned from train/prior days.

Therefore, the strongest gates (`entry_spread_wide`, `entry_combo`, stress if defined via spread percentiles) are **not yet promotable as production rules** until this is corrected.

## Directional pockets + candidates (H_B7 / H_C7)

From `opp_outcomes_long` (TEST, quoted, entry-only `fresh_fresh`+`spread_ok`):

- `move_5s_cross / extreme / follow / 3600s`: **+0.175 bps** (n=2592) — small and not clearly stable/promotable.
- Many shorter horizons remain negative under quoted costs.

From `xev_by_regime` (TEST, quoted, `microstress/stress_off/short`):

- large positive mean pockets exist (e.g. persist/volatility bins at 3600s around **+2–3 bps**), but they still require strict null validation under matched conditioning.

## Expanded null tests (candidate set A/B/C)

`out/null_tests_expanded.json` ran time-shift and jitter nulls per fold on the candidate sets.

**Important caveat**: the current expanded-null implementation does not perfectly match the conditioning of the observed samples (opportunity subset and tradability filters), which can distort percentiles.

## Decision

- Promote: **None yet**
- Iterate next:
  1) Replace within-day spread percentiles with a **past-only** spread gate (train-derived spread_bps threshold or rolling percentile).
  2) Re-run expanded nulls with **matched conditioning** to validate candidate pockets honestly.
- Kill: not yet (gating structure appears strong, but must be made fully implementable).

## Artifacts

- `out/gating_entry_summary.csv`
- `out/gating_entry_stability.csv`
- `out/gating_entry_tail.csv`
- `out/null_tests_expanded.json`
- `out/xev_by_fold.csv`
- `out/xev_by_regime.csv`
- `out/trackB_continuous_kernel.json`
- `out/xev_by_seq3_top300_test_60s_quoted.csv`
