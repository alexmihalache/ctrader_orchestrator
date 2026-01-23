# cycle_006 — Decision

## Promotion checklist (per hypothesis)
- [ ] Positive test xEV (or positive avoided-loss improvement)
- [ ] Rejects block/bootstrap and at least one of (time-shift, jitter)
- [ ] Stability: >60% test days positive/improved
- [ ] Robust to ±10–20% perturbation
- [ ] Not driven by stale/wide quotes

## Findings summary

### Data + evaluation setup
- Symbol: `NAS100_SB`
- Input ticks: `artifacts/results.duckdb` → `plugin__tickcapture__ticks`
- Horizons (s): 5, 10, 30, 60, 180, 300, 900, 1800, 3600
- Quote-quality gates used for reporting: `qfresh_s=1`, `spread_ok_pct=80`

### Cost floor
- Quoted cost floor is approximately constant at **-1.068 bps** across horizons (see `out/cost_floor_by_horizon.csv`).

### Branch B/C (quoted-layer alpha)
- Best-looking **test** pocket in quoted layer (fresh quotes + normal spread) was:
  - `move_5s_cross / extreme / follow` @ **3600s**
  - mean test xEV ≈ **+0.486 bps**, \(n=2253\)
  - **fails stability**: day-level fraction positive ≈ **51%** (< 60% threshold)
  - see: `out/alpha_pocket_stability_3600s_extreme_follow.csv` and `out/alpha_pocket_daily_3600s_extreme_follow.csv`
- Nulls (bounded contexts at 60/180/900s for medium/high fade/follow) did **not** reject:
  - block/bootstrap p-values were not small (no strong evidence vs null)
  - time-shift/jitter did not support a positive pocket
  - see: `out/null_tests.json`

### Branch E (gating / avoided-loss)
- Gating based on the “quote_quality/spread_quality” fields shows consistent improvement in mean and ES5 (see `out/gating_stability.csv`, `out/gating_tail.csv`).
- **But** the current `quote_quality` and `spread_quality` definitions include **exit quote conditions**, which are not knowable at entry; using them as a gate is **not implementable** as a real-time rule.
- Stress-only gate (`stress_on`) produces only a small improvement.

## Decision
- Promote: **None** (no hypothesis meets promotion criteria).
- Iterate:
  - Redefine quote-quality gating as **entry-only** (use only entry staleness/spread and stress_at_entry), then re-score avoided-loss + ES5 + stability.
  - If an alpha pocket is still positive after entry-only gating constraints, extend time-shift/jitter nulls to that horizon/context.
- Kill: **Not yet**. Revisit kill after entry-only gating re-evaluation; if results remain negative and nulls do not reject, kill the thread for this dataset.
