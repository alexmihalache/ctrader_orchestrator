# cycle_005 — Option B (gating) results

Baseline: trade all `move_5s_cross` opportunities with fade direction (quoted layer).

Gates evaluated (pre-registered): `stress_on`, `cooldown_60`, `cooldown_180`, `quote_quality`.

Outputs:
- `out/gating_overall.csv`
- `out/gating_by_fold.csv`
- `out/gating_day_stability.csv`

Notes:
- `avoided_loss_mean_bps = gated_mean_bps - baseline_mean_bps` (positive means gating improves PnL), where gated PnL is 0 when a trade is skipped.
- ES5 is computed as mean of PnL values below the 5% quantile (per fold).
