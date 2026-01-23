# cycle_007 — Run report (auto)

- symbol: `NAS100_SB`
- manifest: `<repo_root>/simons_approach/cycle_007/manifests/tick_jobs_cycle_007__NAS100_SB.json`
- horizons: [5, 10, 30, 60, 180, 300, 900, 1800, 3600]
- entry-only labels: qfresh_s=1, spread_ok_pct=80

## Outputs
- `out/xev_by_fold.csv`
- `out/xev_by_regime.csv`
- `out/trackB_continuous_kernel.json`
- `out/xev_by_seq3_top300_test_60s_quoted.csv`
- `out/gating_entry_summary.csv`
- `out/gating_entry_stability.csv`
- `out/gating_entry_tail.csv`
- `out/candidate_set.json`
- `out/null_tests_expanded.json`
