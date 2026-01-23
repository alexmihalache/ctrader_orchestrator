CPID: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB-20260119-001-002
TRK: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB
SCID: 20260119-001
When: 2026-01-19 17:05

# What changed
- Implemented a price/volume-only stress proxy inside `<removed_strategy>_composite_v1` (M5 bar-shape features; past-only).
- Added stress metadata into per-trade `report.json` comments for offline diagnostics.
- Ran IS/OOS A/B on `NAS100_SB` and wrote initial diagnostics + confound checks.
- Logged method usage and appended a track decision (do not promote yet).

# Files changed
- research/shared/strategies/<removed_strategy>_composite_v1/<removed_strategy>_composite_v1/<removed_strategy>_composite_v1.cs
- research/experiments/EXP-20260119-003/results.md
- research/experiments/EXP-20260119-003/sanity.md
- research/experiments/EXP-20260119-003/decision.md
- research/experiments/EXP-20260119-003/artifacts/analyze_<removed_strategy>_stress.py
- research/experiments/EXP-20260119-003/artifacts/stress_proxy_diagnostics.json
- research/methods/METHODS.yml
- research/methods/USAGE_LOG.ndjson
- research/methods/METHOD_SCORECARD.csv
- docs/DECISIONS.MD

# Evidence / results
Commands run:
- `uv run python run_cli.py --artifacts-root research/workspaces/research_1/artifacts build-dotnet ...` → build ids: `a433405d800e`, `6bac07d7e10a`, `c2a6418d82ca`, `5422507c7e70`
- `uv run python run_cli.py --artifacts-root research/workspaces/research_1/artifacts run-job ...` → key jobs:
  - base-log IS: `024febbd2468ba8f`; OOS: `ceb5ef3dce048845`
  - block(th=0.25) IS: `3b11a6097108141b`; OOS: `7ef4655475e231f2`
- `uv run python research/experiments/EXP-20260119-003/artifacts/analyze_<removed_strategy>_stress.py` → wrote `research/experiments/EXP-20260119-003/artifacts/stress_proxy_diagnostics.json`
Logs/artifacts:
- tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/stress_proxy_diagnostics_th025_final.log
- research/experiments/EXP-20260119-003/artifacts/stress_proxy_diagnostics.json

# Decisions
- docs/DECISIONS.MD (2026-01-19c-D001) [TRK: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB]

# Next actions
1) If continuing: rescale proxy to widen dynamic range (avoid “everything ~0.2–0.3”) and re-run A/B with IS-chosen threshold on >=2 OOS periods.
2) Try a base strategy where size can vary (avoid min-volume constraint) or move to a higher-trade-count base to increase power.

# Verification commands
- `python3 research/methods/build_scorecard.py` → rewrites `research/methods/METHOD_SCORECARD.csv`

