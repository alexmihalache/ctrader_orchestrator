TRK: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB
Last updated: 2026-01-19

Last run:
- When: 2026-01-19
- Command(s):
  - `uv run python run_cli.py --artifacts-root research/workspaces/research_1/artifacts build-dotnet ...`
  - `uv run python run_cli.py --artifacts-root research/workspaces/research_1/artifacts run-job ...`
  - `uv run python research/experiments/EXP-20260119-003/artifacts/analyze_<removed_strategy>_stress.py`
- Outcome:
  - Implemented a bar-shape stress proxy and tested as a no-trade filter on `<removed_strategy>_composite_v1` for `NAS100_SB`.
  - Current verdict: do not promote yet (filter reduced netProfit and did not improve drawdown in IS/OOS).

Artifacts (paths only):
- tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/last_cmd.log
- tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/stress_proxy_diagnostics_th025_final.log
- tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/build_<removed_strategy>_stress_v3.log
- tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/run3_IS_base.log
- tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/run4_IS_block_th025.log

Related checkpoint:
- docs/context/tracks/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/checkpoints/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB-20260119-001-002.md

