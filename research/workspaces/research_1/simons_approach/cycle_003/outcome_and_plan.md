## cycle_003 — Findings + next plan (medium continuation variant)

### What we observed in cycle_002 (evidence recap)

We decomposed outcomes at the same opportunity timestamps into:
- **xEV(mid)**: strategy-direction mid→mid return (edge without spread)
- **xEV(quoted)**: strategy-direction ask/bid entry/exit (spread-aware)
- **Long(mid)**: simple long mid return (drift at those timestamps)

Key evidence (TEST):
- `mean_reversion_trigger/medium`:
  - **Long(mid)** rises strongly with horizon (e.g. positive drift at 900s..3600s)
  - **xEV(mid)** under fade-direction was near 0 / slightly negative at short horizons and only modestly positive later
  - This suggests the **fade direction cancels drift** for medium moves.
- `mean_reversion_trigger/high`:
  - **Long(mid)** was often negative while **xEV(mid)** was positive
  - This suggests fade-direction aligns with conditional drift for high moves.

Interpretation:
- The price process at “medium move” timestamps looks closer to “small drift / mild continuation” than “mean reversion.”
- The price process at “high move” timestamps looks closer to “reversion” (directionally).
- Quoted layer is mostly mid-edge ± ~1bp spread drag; if mid-edge ≈ 0, quoted becomes negative.

### cycle_003 hypothesis (pre-registered)

Keep the same event definition and thresholds; change only the **direction rule** for the `medium` bucket:

- Baseline: fade for all buckets (medium/high/extreme).
- Variant: **medium follows**, high/extreme fade.

This is implemented as:
- `mean_reversion_trigger` (baseline)
- `mean_reversion_medium_continuation` (variant)

### Results (cycle_003)

We evaluated both streams on the same 10-day dataset with a 5-day train / 5-day test split.

Key output: `simons_approach/cycle_003/out/delta_medium.csv`
- `delta_bps = xEV_variant - xEV_baseline` for the **medium bucket**.

On **TEST / quoted**:
- Small improvement at 60s/180s/900s (e.g. +0.051 bps @60s, +0.156 bps @180s, +0.065 bps @900s)
- Major degradation at 1800s/3600s (e.g. -0.468 bps @1800s, -0.904 bps @3600s)

Null tests (TEST, medium bucket):
- `out/null_tests.json` shows no null rejection for the variant at 60s/900s/3600s under permutation or block bootstrap.

### Interpretation (what it’s telling us)

1) The “medium continuation” rule **does not produce a stable quoted-layer edge**; the gains at some horizons are small and the longer-horizon degradation is large.
2) The response is **horizon-dependent** (sign/size changes by horizon), suggesting:
   - the market response after a medium move is not a single mechanism,
   - or our opportunity timestamping groups multiple micro-regimes together.
3) Even when the variant improves quoted xEV at 60–900s, it’s **not enough** to overcome costs robustly, and it does not reject null.

### Next ideas (careful, evidence-driven)

If we want to keep exploring this direction without overfitting:

1) **Two-horizon policy** (explicitly):
   - allow medium continuation at very short horizons (e.g., 60–300s),
   - force flat / no-trade at 1800–3600s (avoid the regime where it flips negative).
   - This matches the observed horizon dependence and avoids “one rule for all horizons.”

2) **Add a second conditioning axis to medium** (without optimizing):
   - gate medium continuation by a single extra variable with train-derived bins:
     - `regime_trend` (trend strength) or
     - `regime_spread` / `regime_liq` (execution quality).
   - This is motivated by cycle_002’s regime pocket for extreme @900s quoted (some pockets positive, some very negative).

3) **Focus on delta-vs-control instead of raw quoted xEV**:
   - if `control_random` (direction-symmetric) is around -spread, compare hypothesis streams against that baseline.
   - This is a cleaner way to detect “beats spread” effects.

Promotion rule remains unchanged:
- require positive quoted xEV **and** null rejection **and** stability across days.

