# cycle_008 — Decision

## Outcome

- **Promote**: entry-only, past-only **gating** as a reusable “tradability gate” concept (risk/cost reduction layer).
- **Do not promote**: any directional alpha pocket (matched nulls do not support).

## Why

- Cycle_007 blocker is resolved: spread gating is no longer a within-day percentile (lookahead). Cycle_008 uses:
  - **Abs threshold** gate (train-derived spread_bps quantile)
  - **Rolling quantile** gate (past-only within-day, warmup)
- Gating improvements persist on test and are stable day-to-day at long horizons.
- Candidate pockets do not show convincing matched-null evidence.

## Recommended default gate for production experiments

- Start with **`entry_combo_abs`** (higher retention ~0.87, strong tail lift, stable).
- Keep **`entry_combo_roll`** as a more aggressive “risk-off” mode (lower retention ~0.65, larger ES5 lift).

## Key artifacts

- `out/gating_entry_tail.csv`
- `out/gating_entry_stability.csv`
- `out/null_tests_matched.json`

