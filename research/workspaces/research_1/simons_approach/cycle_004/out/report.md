# cycle_004 — Comparison of 3 follow-ups

## What was tested
- Same opportunity timestamps and buckets (5s move threshold crossings).
- Compared policies: baseline_fade, medium_follow_all, medium_follow_short_only, medium_follow_if_trend_high.
- Evaluated both cost layers: mid + quoted.
- Evaluated delta vs direction-symmetric control_random (quoted).

## Headline results (test split, bucket=medium, quoted)

**None of the policies produced positive quoted-layer xEV** on medium bucket opportunities, and **no null tests reject**.

- **baseline_fade**: steadily improves with horizon (still negative), reaching roughly near-flat by 3600s.
- **medium_follow_all**: helps at ~60–180s relative to baseline, but **blows up** badly at 900s+ (worse than baseline).
- **medium_follow_short_only**: identical to follow_all for <=900s; for 1800s/3600s it is **no-trade** (xEV=0 by construction). This “improves” vs baseline at long horizons by avoiding trades, not by finding alpha.
- **medium_follow_if_trend_high** (extra conditioning axis): slightly helps at ~60–180s vs baseline, but does **not** fix the long-horizon degradation seen in follow_all.

## Interpreting delta vs control

The direction-symmetric control stream is strongly negative (spread drag). Therefore:
- A positive `xEV(policy) - xEV(control)` mostly means “less bad than random crossing”, not “positive expectancy”.
- Any policy that chooses **no-trade** will look very good vs control at that horizon (because it pays zero spread).

## Null tests

See `out/null_tests.json`. Pre-selected contexts (quoted, medium bucket) do not reject under:
- permutation null, and
- block-bootstrap null (blocks of 50 opportunities).

## Where to look
- `out/xev_policy_summary.csv`
- `out/stability_policy_test.csv`
- `out/delta_policy_vs_baseline.csv`
- `out/delta_policy_vs_control.csv`
- `out/null_tests.json`

## Decision (Simons-style)

- **Promotion**: none.
- **Reject**: all “medium-follow” variants as standalone alpha (reason: negative quoted xEV, no null rejection, unstable at longer horizons).
- **Useful artifact**: evidence that “medium-follow” is horizon-fragile and can be actively harmful at 900s+ on this dataset/execution model.

## Validation checklist
1) Null: no conditional edge after costs.
2) Opportunities: threshold crossings.
3) Representation: policy comparison + trend conditioning.
4) Justification: cycle_003 showed horizon-dependent sign flip; cycle_002 showed regime pockets.
5) Peak/decay: compare across horizons.
6) xEV vs null: `null_tests.json`.
7) After costs: quoted + delta-vs-control.
8) Walk-forward: 5-day train / 5-day test.
9) Failure: no stable positive quoted xEV and no null rejection.
10) Turn-off: reject policies that degrade long horizons or fail stability.
