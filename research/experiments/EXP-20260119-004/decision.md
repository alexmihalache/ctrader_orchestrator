# Decision

Decision type: Do not promote (yet)

## Evidence
- Link results: `research/experiments/EXP-20260119-004/results.md`
- Key metric deltas vs baseline:
  - Ranked 43 OHLCV-derived candidates with MI-z (block-permutation null) + monthly stability CV + VOI proxy.
  - Leakage trap shift tests behave as expected (future-shift explodes scores).
  - Minimal standalone monetization cBots for top-3 OOS1-confirming features are strongly negative net-of-cost across IS/OOS1/OOS2.

## What would change this decision (falsifier)
- Revisit only if we can show (on OOS1, then OOS2 one-time read):
  - A *pre-registered* mapping from feature → action that survives costs, **or**
  - The feature improves a known baseline strategy as a gate/sizer at matched retention and net-of-cost.

## Next actions
1) If continuing this track: switch monetization framing from “standalone” to “conditional filter/sizer” on a chosen base strategy, with retention-matched random baseline.
2) Tighten multiple-testing discipline: freeze feature→action policies on IS only (no threshold tuning on OOS1).

