# cycle_007 — Decision (fill after reading outputs)

## Promotion checklist (per hypothesis)
- [x] Positive test xEV (or positive avoided-loss improvement)
- [ ] Rejects block/bootstrap and at least one of (time-shift, jitter)
- [x] Stability: >60% test days positive/improved
- [ ] Robust to ±10–20% perturbation
- [ ] Implementable: entry-only (no exit-lookahead)

## Findings summary
- **Run**: `run_cycle_007.py` completed successfully (`out/run_cycle_007.exitcode=0`).
- **Entry-only exit-lookahead fix**: `quote_quality` and `spread_quality` are entry-only in `opp_outcomes_long` and all gating outputs.

### H_E7 (entry-only gating)
Baseline: `move_5s_cross/fade`, quoted layer.

Entry-only gates (test) show consistent avoided-loss and tail improvements:
- `entry_spread_wide` (entry-only): mean improvement ≈ **+0.098 to +0.121 bps** across horizons; ES5 improvement grows with horizon:
  - 900s: **+1.068 bps**
  - 1800s: **+1.781 bps**
  - 3600s: **+2.883 bps**
- `entry_combo` (stress OR stale OR wide) is similar: 3600s ES5 improvement **+2.889 bps**.
- Stability (test): **high** (e.g. `entry_combo` frac_days_improved ≈ 0.825 @ 3600s, and ≥0.91 @ 1800s; most shorter horizons near 1.0).
- Retained fraction: `entry_spread_wide` / `entry_combo` keep ~**0.90** of opportunities; `entry_stress_on` keeps ~**0.98** but smaller improvement.

**Critical caveat (implementability)**:
- `entry_spread_pct` is computed as a **within-day percentile** (uses the full day’s spread distribution) → this is still **lookahead** unless replaced by a past-only estimator (rolling percentile) or a fixed threshold learned from train/prior days.
- Therefore, the strongest gates (`entry_spread_wide`, `entry_combo`, and stress gates that use spread percentiles) are **not yet production-implementable** as written.

### H_B7 / H_C7 (directional candidate pockets)
- `move_5s_cross/extreme/follow @ 3600s` is modestly positive on test quoted under entry-only labels: **+0.175 bps** (n=2592), but not clearly promotable.
- `microstress/stress_off/short` regime pockets show large positive means on test (e.g. ~**+2.86 bps** @ 3600s in `xev_by_regime`), but:
  - expanded nulls need a second pass: the current null machinery conditions differently than the observed sample set (must align opportunity selection and tradability filtering).

## Decision
- Promote: **None yet** (promotion requires implementable gating + null rejection + robustness).
- Iterate:
  1) Replace within-day `spread_pct` gating with a **train-derived spread_bps threshold** or **rolling percentile** (past-only), then rerun gating tables.
  2) Re-run expanded nulls with **matched conditioning** (same opportunity subset + same entry-only filters).
- Kill: **Not yet** (gating signal appears real, but must be made implementable; null validation is incomplete).
