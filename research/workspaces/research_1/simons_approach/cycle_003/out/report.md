# cycle_003 — Medium continuation variant report

## Hypothesis
- Baseline: mean-reversion fade for all move buckets (medium/high/extreme).
- Variant: medium follows the move; high/extreme fade.

## Data
- job_ids: `['d40e90e769d8026d', 'c503d67e8fc95778', 'd8625a3edad7dc50', 'a392171a1ac985d1', '83ec19660add7eae', 'c795fec97aad84f6', '11eec710ea5bdfa4', '4e42b61c378ddeb8', '2468ccc5bb80af78', 'e15027fb125634eb']`
- train_job_ids: `['d40e90e769d8026d', 'c503d67e8fc95778', 'd8625a3edad7dc50', 'a392171a1ac985d1', '83ec19660add7eae']`
- test_job_ids: `['c795fec97aad84f6', '11eec710ea5bdfa4', '4e42b61c378ddeb8', '2468ccc5bb80af78', 'e15027fb125634eb']`
- horizons_s: [5, 10, 30, 60, 180, 300, 900, 1800, 3600]

## Key outputs
- `out/xev_summary.csv`
- `out/delta_medium.csv` (variant - baseline for medium bucket)
- `out/stability_test.csv`
- `out/null_tests.json`

## Validation checklist
1) Null: no conditional edge after costs.
2) Opportunities: threshold-crossing events; logged regardless of trade.
3) Representation: direction-rule variant (continuation vs fade by bucket).
4) Justification: cycle_002 mid-vs-long evidence suggested fade cancels drift in medium bucket.
5) Peak/decay: inspect xEV vs horizon in xev_summary/delta_medium.
6) vs null: see null_tests.json (perm + block).
7) After costs: quoted layer.
8) Walk-forward: day-level split.
9) Failure: no quoted improvement, no stability, no null rejection.
10) Turn-off: reject if unstable or negative quoted xEV.
