CPID: INFO_THEORY_FEATURES_NAS100_SB-20260119-001-003
TRK: INFO_THEORY_FEATURES_NAS100_SB
SCID: 20260119-001
When: 2026-01-19 18:50

# What changed
- Completed MI/VOI screening workflow for NAS100_SB M5 with explicit windows (IS/OOS1/OOS2).
- Generated ranking table (43 features) + stability proxies and recorded Data Window Validity Gate.
- Ran leakage trap shift tests and minimal feature monetization backtests (net-of-cost).
- Logged methods usage + appended track decision entry.

# Files changed
- research/experiments/EXP-20260119-004/{sanity,results,decision}.md
- research/experiments/EXP-20260119-004/{run_screen.py,run_leakage_tests.py,RUN_METADATA.json,code_ref.txt}
- research/experiments/EXP-20260119-004/artifacts/{feature_screen_rankings.csv,run_summary.json,leakage_trap_tests.json}
- research/shared/strategies/info_m5_feature_gate_v1/** (new strategy)
- research/shared/strategies/STRATEGIES.yml
- research/methods/USAGE_LOG.ndjson
- research/methods/METHOD_SCORECARD.csv
- docs/DECISIONS.MD
- docs/results/tracks/INFO_THEORY_FEATURES_NAS100_SB/latest.md
- docs/context/tracks/INFO_THEORY_FEATURES_NAS100_SB/CURRENT.md
- docs/context/tracks/INFO_THEORY_FEATURES_NAS100_SB/checkpoints/INFO_THEORY_FEATURES_NAS100_SB-20260119-001-003.md
- docs/context/INDEX.md

# Evidence / results
Key artifacts:
- Rankings: `research/experiments/EXP-20260119-004/artifacts/feature_screen_rankings.csv`
- Leakage traps: `research/experiments/EXP-20260119-004/artifacts/leakage_trap_tests.json`
- Monetization backtests: job ids listed in `research/experiments/EXP-20260119-004/results.md`

# Decisions
- docs/DECISIONS.MD: 2026-01-19a-D001 [TRK: INFO_THEORY_FEATURES_NAS100_SB]

# Next actions
1) If continuing: evaluate top features as gates/sizers on a chosen base strategy with retention-matched baselines.
2) Otherwise: stop (this iteration meets acceptance; outcome is negative for standalone monetization).

# Verification commands
- `uv run python research/experiments/EXP-20260119-004/run_screen.py` (writes ranking CSV + run_summary JSON)
- `uv run python research/experiments/EXP-20260119-004/run_leakage_tests.py` (writes leakage_trap_tests.json)

