# cycle_003 — Medium-move continuation variant (hypothesis test)

Cycle 003 is a **pre-registered** experiment motivated by the mid-vs-quoted decomposition from cycle_002.

## What cycle_002 told us (key evidence)

We compared (A) **xEV** at opportunity timestamps vs (B) **simple long returns** over the same windows and horizons.

Observed in TEST:
- For `mean_reversion_trigger/medium`, **long mid returns are increasingly positive with horizon** (drift-like),
  but **mid xEV under the fade-direction rule is near-zero / slightly negative** at short horizons and only
  modestly positive at longer horizons.
- For `mean_reversion_trigger/high`, **long mid returns are negative** for many horizons, while **mid xEV is positive**
  under fade-direction. This suggests the fade-direction is aligned with the conditional drift for “high” moves.

Interpretation:
- The **direction rule** (fade) may be *mis-specified for medium moves* (it cancels drift),
  while being *correct for high moves*.
- Quoted-layer xEV is negative largely due to spread, but mid-layer indicates where edge might exist.

## Hypothesis (cycle_003)

We test a **continuation variant** for medium moves:
- If a move is classified as `medium`: **follow** the move (continuation).
- If a move is `high` or `extreme`: **fade** the move (reversion).

This produces a new opportunity stream:
- `mean_reversion_medium_continuation` (hybrid directional rule)

## Statistical and trading considerations

- **Pre-registration**: the rule is fixed before measurement in this cycle (no threshold tuning beyond train-derived quantiles).
- **Multiple testing**: we will compare baseline vs variant across the same horizon set; we will avoid searching new buckets.
- **Dependence/overlap**: opportunities are clustered and outcomes overlap across horizons; we use block bootstrap nulls.
- **Stability**: we require day-level stability on the test set (fraction of positive days, mean/std).
- **Costs**: we track both mid and quoted layers; promotion requires quoted positivity and null rejection.
- **Execution realism**: we still lack executed fills; results remain diagnostic.

## How to run

```bash
python3 simons_approach/cycle_003/run_cycle_003.py
```

Outputs are written under `simons_approach/cycle_003/out/`.

