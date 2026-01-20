# Decision

Decision type: Promote (exactly 1)

## Evidence
- Link results: `research/experiments/EXP-20260119-002/results.md`
- Key metric deltas vs baseline:
  - On IS (mid): C is the only candidate with positive netProfit (175.82) and it is not dominated by baselines.
  - On OOS (mid): C is still negative (-225.50) but materially better than both baselines; A/B are clearly negative on IS and not worth promoting.

## What would change this decision (falsifier)
- If the promoted candidate (C) cannot achieve \(>0\) netProfit after mid costs on a pre-registered OOS split while keeping trade count bounded (no “hyperactive” trading), it is killed (no further iteration beyond a small pre-declared bucket grid).

## Next actions
1) Promote C into Validation: freeze a small, pre-declared bucket grid + direction set, select on IS only, evaluate on OOS (no re-tuning on OOS).
2) Re-run with >=3 cost levels on both IS and OOS for the chosen config; add a second OOS period to reduce non-stationarity risk.

