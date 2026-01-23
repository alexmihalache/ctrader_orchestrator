# cycle_005 — Pre-registration (freeze before running)

This is the “frozen” specification for cycle_005 so we can claim a clean hypothesis test.

## 1) Null hypothesis (H0)
Conditional on price-derived information, opportunities have ~0 expected value before costs and negative expected value after realistic costs. Any apparent edge must survive:
- quoted costs,
- microstructure-consistent nulls,
- and walk-forward stability.

## 2) Hypotheses

### H_A (Alpha viability under execution)
There exists at least one opportunity context where **executed-layer** \(xEV(H) > 0\) on out-of-sample and rejects a microstructure-consistent null, with stability across days.

### H_B (Gating viability)
There exists a stress/recovery gating rule that produces a statistically significant reduction in expected loss (avoided-loss xEV) vs baseline trading, stable across days, robust to threshold perturbations.

## 3) Data scope (frozen for the first run)

### Instruments
- Primary: **NAS100** (continuity with cycles 001–004)
- Secondary: **US500** (optional; run only after NAS100 pipeline is verified)

### Sample size targets
- Stage 0: existing **10-day** dataset (for correctness + falsification)
- Stage 1 target: **90 trading days** (if feasible)

## 4) Opportunity families (frozen definitions)

### move_5s_cross
Opportunity triggers when `abs(ret_5s(mid))` crosses a threshold band; buckets are train-quantile bands.

### vol_spike
Opportunity triggers when `rv_short/rv_long` exceeds train threshold.

### microstress
Opportunity triggers on `stress_on` and `stress_off/recovery` based on spread/tick-rate/staleness thresholds (train-derived).

## 5) Horizon ladder (frozen)
\(H\) in seconds:
- 5, 10, 30, 60, 180, 300, 900, 1800, 3600

## 6) Quote quality gates (frozen defaults)

- **QFRESH**: 1 second
- **SPREAD_OK**: within-day spread percentile <= 80

All analysis must be stratified:
- fresh/fresh vs stale-involved
- normal spread vs wide spread

## 7) Null models (frozen set)
We run all 4:
1) permutation null
2) block/bootstrap null
3) **time-shift (circular shift) null**, per day
4) **timestamp jitter null**, per day

### Jitter magnitudes (frozen)
Evaluate jitter with:
- \(J \in \{30s, 60s\}\)

## 8) Walk-forward split (frozen target)
Preferred rolling scheme:
- Train window: 10 days
- Test window: 5 days
- Step: 5 days
- Embargo: max(lookback, 60s), target 5 minutes if feasible
- Final holdout: last 5 days untouched until end

If only 10 days exist, use 5/5 split and treat as falsification.

## 9) Option A (executed-layer) — frozen strategy family

We will implement a minimal “execution probe” strategy that:
- enters on a trigger,
- exits at `t0 + H`,
- uses deterministic sizing (fixed units),
- runs a pre-registered set of direction policies:
  - fade-all baseline
  - hybrid: follow-medium / fade-high+extreme
  - plus a stress gate variant (skip when stress_on)

Note (pre-registered expectation): executed-layer is likely <= quoted unless execution meaningfully avoids worst quotes.

## 10) Option B (gating) — frozen baseline and candidate set

Baseline:
- trade all `move_5s_cross` opportunities under fade-all direction, quoted layer.

Gating candidates (test as a small finite set):
- no-trade when stress_on
- no-trade until stress_off/recovery
- cooldown after stress_on: {60s, 180s}
- quote-quality gate: no-trade if entry or exit is stale OR spread is wide

Primary score:
- avoided-loss mean and ES5 vs baseline
- stability across days/folds
- robustness under threshold perturbation (±10–20% where applicable)

## 11) Promotion / kill criteria (frozen)

### Promote Option A only if ALL hold
- executed-layer xEV > 0 on test for at least one context pocket
- rejects null under block/bootstrap and at least one of (time-shift, jitter)
- stability: >60% test days positive in that pocket
- survives perturbation
- survives quote-quality stratification (not driven by stale quotes)

### Promote Option B only if ALL hold
- avoided-loss mean > 0 AND ES5 improves vs baseline
- stability: >60% test days improved
- robust to perturbation
- not trivially achieved by “never trade” (must preserve minimum opportunity fraction or show a constraint curve)

### Kill thread entirely if
- Option A fails AND Option B fails, OR
- edge-budget math indicates required gross edge is implausible across horizons given measured cost floors.

