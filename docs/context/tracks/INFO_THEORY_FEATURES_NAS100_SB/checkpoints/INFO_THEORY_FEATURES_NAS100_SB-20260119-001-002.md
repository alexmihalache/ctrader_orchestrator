CPID: INFO_THEORY_FEATURES_NAS100_SB-20260119-001-002
TRK: INFO_THEORY_FEATURES_NAS100_SB
SCID: 20260119-001
When: 2026-01-19 18:00

# What changed
- Exported NAS100_SB M5 bars for IS/OOS1/OOS2 via `barcapture_v1` (3 successful jobs).
- Added MI/VOI screening script and generated an initial ranking CSV under the experiment artifacts folder.

# Files changed
- research/experiments/EXP-20260119-004/plan.md
- research/experiments/EXP-20260119-004/config.json
- research/experiments/EXP-20260119-004/run_screen.py
- research/experiments/EXP-20260119-004/artifacts/feature_screen_rankings.csv
- research/experiments/EXP-20260119-004/artifacts/run_summary.json
- research/experiments/EXP-20260119-004/artifacts/{params_barcapture_v1_m5_*.json,scenario_*}.json
- docs/context/tracks/INFO_THEORY_FEATURES_NAS100_SB/CURRENT.md
- docs/results/tracks/INFO_THEORY_FEATURES_NAS100_SB/latest.md
- docs/context/INDEX.md

# Evidence / results
Commands run:
- `uv run python run_cli.py --artifacts-root "$PWD/research/workspaces/research_1/artifacts" build-dotnet ...` → build_id `4c07c088ec44`
- `uv run python run_cli.py --artifacts-root ... run-job ...` → jobs: IS `f7f5429246b80539`, OOS1 `97341afe19031a21`, OOS2 `9f70baee1f1fd703` (exit_code=0)
- `uv run python research/experiments/EXP-20260119-004/run_screen.py` → wrote ranking CSV + summary JSON
Logs/artifacts:
- Bars: `research/workspaces/research_1/info_theory_features_nas100_sb/bars/NAS100_SB_bars__m5__EXP-20260119-004_{IS,OOS1,OOS2}.csv.gz`
- Ranking: `research/experiments/EXP-20260119-004/artifacts/feature_screen_rankings.csv`
- Summary: `research/experiments/EXP-20260119-004/artifacts/run_summary.json`

# Decisions
- (pending) Whether to drop `gap`-family features due to poor OOS1 behavior.

# Next actions
1) Complete `EXP-20260119-004/sanity.md` (Data Window Validity Gate) using the exported bars + ranking artifacts.
2) Populate `EXP-20260119-004/results.md` with 30–50 ranked features (include stability + VOI).
3) If OOS1 confirmation looks strong for top features: run leakage trap tests; then build minimal cBots for top 3 and backtest net-of-cost.

# Verification commands
- `uv run python research/experiments/EXP-20260119-004/run_screen.py` (success: writes ranking CSV + run_summary JSON)
- (next) Compute windowed bar coverage stats and fill `research/experiments/EXP-20260119-004/sanity.md`

