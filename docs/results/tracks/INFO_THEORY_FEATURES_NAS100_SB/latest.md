TRK: INFO_THEORY_FEATURES_NAS100_SB
Last updated: 2026-01-19

Last run:
- When: 2026-01-19
- Command(s):
  - `uv run python run_cli.py --artifacts-root "$PWD/research/workspaces/research_1/artifacts" build-dotnet --strategy-id barcapture_v1 --csproj "research/shared/strategies/barcapture_v1/barcapture_v1/barcapture_v1.csproj" --configuration Release --tfm net6.0 --output-name "barcapture_v1.algo"`
  - `uv run python run_cli.py --artifacts-root "$PWD/research/workspaces/research_1/artifacts" run-job --strategy-id barcapture_v1 --build-id 4c07c088ec44 --params-id 2f88f681323d --scenario-id 7c5d2afe7af1 --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac --algo "$PWD/research/workspaces/research_1/artifacts/builds/barcapture_v1/4c07c088ec44/barcapture_v1.algo"`
  - `uv run python run_cli.py --artifacts-root "$PWD/research/workspaces/research_1/artifacts" run-job --strategy-id barcapture_v1 --build-id 4c07c088ec44 --params-id 3277e23e51f2 --scenario-id 8240721668de --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac --algo "$PWD/research/workspaces/research_1/artifacts/builds/barcapture_v1/4c07c088ec44/barcapture_v1.algo"`
  - `uv run python run_cli.py --artifacts-root "$PWD/research/workspaces/research_1/artifacts" run-job --strategy-id barcapture_v1 --build-id 4c07c088ec44 --params-id 31a9d4d04726 --scenario-id 315177f171d6 --ctrader-bin /Applications/cTrader.app/Contents/MacOS/cTrader.Mac --algo "$PWD/research/workspaces/research_1/artifacts/builds/barcapture_v1/4c07c088ec44/barcapture_v1.algo"`
  - `uv run python research/experiments/EXP-20260119-004/run_screen.py`
- Outcome:
  - Exported bar files (IS/OOS1/OOS2): `research/workspaces/research_1/info_theory_features_nas100_sb/bars/NAS100_SB_bars__m5__EXP-20260119-004_{IS,OOS1,OOS2}.csv.gz`
  - Produced ranking artifacts: `research/experiments/EXP-20260119-004/artifacts/feature_screen_rankings.csv` and `research/experiments/EXP-20260119-004/artifacts/run_summary.json`
  - Ran leakage trap tests: `research/experiments/EXP-20260119-004/artifacts/leakage_trap_tests.json`
  - Ran minimal monetization backtests (info_m5_feature_gate_v1): jobs `1d9851013b846f72, 68c04cc9cc1ac70f, 0ddcdccba40fd35b, 3acdb473b2811b47, 208d1a7ed18ac59b, 0daceb2fbe351936, 042db89f88976b0b, 74cb3653ee98eae4, 716e583ad9fa70b9` (see experiment results.md)

Artifacts (paths only):
- tmp/agent/INFO_THEORY_FEATURES_NAS100_SB/last_cmd.log

Related checkpoint:
- docs/context/tracks/INFO_THEORY_FEATURES_NAS100_SB/checkpoints/INFO_THEORY_FEATURES_NAS100_SB-20260119-001-002.md

