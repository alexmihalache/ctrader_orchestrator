PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: SIMONS_CYCLE_013_REVIEW
TASKID: SIMONS_CYCLE_013_REVIEW-20260116-001-ytd-2026-policy-backtest
SCID: 20260116-001
CPID-BASE: SIMONS_CYCLE_013_REVIEW-20260116-001-001

# Task objective
Run a “what params today?” YTD-2026 validation (Jan 1 → Jan 16, 2026) by capturing bars, defining a scenario matrix from the session-level findings, and enforcing a no-trade-before boundary to mimic operational decision timing.

# Relevant state (only what this task needs)
- We have robust 2022 evidence that session ROI is regime-modulated primarily via `ShortBias × early_tickvol_30m` and `ShortBias × early_range_pct_30m` (stable across attribution + controls).
- We have `barcapture_v1` for bar capture and an orchestrator CLI (`run_cli.py`) for running scenarios.

# Inputs
- Files:
  - `research/workspaces/research_1/simons_approach/cycle_013/cycle_013_session_level_battery_quant_report.md`
  - `research/workspaces/research_1/simons_approach/cycle_013/session_feature_battery.py`
- Assumptions:
  - YTD-2026 market bars can be captured via existing cTrader harness jobs (same mechanism used for 2022).
  - <removed_strategy> can be minimally modified to suppress entries before a configured session boundary without changing other behavior.
- Data window (if relevant):
  - 2026-01-01 (inclusive) to 2026-01-16 (inclusive; “today” is Fri 2026-01-16)

# Outputs expected
- Files to change:
  - Scenario/params JSONs for YTD-2026 backtests (new files under `research/.../out/...`).
  - Possibly `<removed_strategy>_composite_v1` source to add a time boundary parameter (minimal).
- Artifacts to produce:
  - YTD-2026 bar files (from barcapture jobs).
  - Backtest job outputs and summary report (location TBD; follow existing conventions).

# Evidence pointers (paths only)
- Logs: `tmp/agent/SIMONS_CYCLE_013_REVIEW/...`
- Results: `docs/results/tracks/SIMONS_CYCLE_013_REVIEW/latest.md`
- Checkpoints: `docs/context/tracks/SIMONS_CYCLE_013_REVIEW/checkpoints/SIMONS_CYCLE_013_REVIEW-20260116-001-001.md`
- Decisions: `docs/DECISIONS.MD` (if any; filter [TRK: SIMONS_CYCLE_013_REVIEW])

