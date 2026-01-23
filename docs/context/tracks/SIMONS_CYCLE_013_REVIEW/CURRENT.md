PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: SIMONS_CYCLE_013_REVIEW
SCID: 20260116-001
CPID: SIMONS_CYCLE_013_REVIEW-20260116-001-001

# Objective
Run a live-like YTD-2026 validation (2026-01-01 → 2026-01-16) using the session-level findings to define a small scenario matrix and a “no trades before” boundary that mimics real operational decision timing.

# Non-negotiables
- execution-first
- minimal diffs
- long outputs -> tmp/agent/SIMONS_CYCLE_013_REVIEW/
- summaries -> docs/results/tracks/SIMONS_CYCLE_013_REVIEW/latest.md

# Current status
- Session-level battery completed (2022) with a robust `ShortBias × early_tickvol_30m` / `× early_range_pct_30m` ROI signal across multiple robustness slices.

# Next actions
1) Capture YTD-2026 bars for the test window (timeframes required for early-session features).
2) Define a small set of backtest scenarios (baseline + ShortBias-profile variants + gating policy).
3) Add minimal `no-trade-before` boundary to `<removed_strategy>_composite_v1` (if needed to mimic “decide after first N minutes”).
4) Run the YTD-2026 backtests and summarize results + any deviations from 2022 expectations.

# Verification (minimum)
- Command: `python3 run_cli.py --help`
- Success criteria: prints CLI usage/help with exit code 0

# Stop criteria
- Stop once the YTD-2026 scenario set is runnable end-to-end and produces comparable artifacts for analysis (iteration can continue in later tasks).

# Pointers
- Latest checkpoint: docs/context/tracks/SIMONS_CYCLE_013_REVIEW/checkpoints/SIMONS_CYCLE_013_REVIEW-20260116-001-001.md
- Latest results: docs/results/tracks/SIMONS_CYCLE_013_REVIEW/latest.md
- Decisions: docs/DECISIONS.MD (filter [TRK: SIMONS_CYCLE_013_REVIEW])
- Tasks: tasks/tracks/SIMONS_CYCLE_013_REVIEW/

