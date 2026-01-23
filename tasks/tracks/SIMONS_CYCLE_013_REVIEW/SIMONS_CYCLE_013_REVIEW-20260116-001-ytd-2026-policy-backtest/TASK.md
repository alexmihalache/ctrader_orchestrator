TRK: SIMONS_CYCLE_013_REVIEW
TASKID: SIMONS_CYCLE_013_REVIEW-20260116-001-ytd-2026-policy-backtest
SCID: 20260116-001

# Objective
Design (and then execute) a live-like YTD-2026 backtest testbed (2026-01-01 → 2026-01-16) that uses the session-level findings to choose parameters “today”, including a no-trade-before boundary to avoid trades before the early-session decision window.

# Constraints / Non-goals
- Use only YTD 2026 market data for the test window (no look-ahead).
- Prefer minimal diffs; strategy tweak should be small and easily removable.
- No re-optimisation; only compare a small scenario matrix derived from prior findings.

# Touchpoints (files/modules)
- `run_cli.py` / `core/src/ctrader_orchestrator/` (scenario execution)
- YTD 2026 bar capture artifacts under `research/.../out/...` (new)
- cTrader scenario JSON(s) under `research/.../out/...` (new)
- `<removed_strategy>_composite_v1` strategy source (locate + minimal tweak; path TBD)

# Acceptance criteria
- YTD 2026 bar data captured for the required timeframes covering `2026-01-01`..`2026-01-16`.
- A small, explicit set of cTrader backtest scenarios is defined for YTD 2026, reflecting the session-level policy findings (ShortBias regime choice).
- If needed, `<removed_strategy>_composite_v1` supports “no trades before <boundary>” to mimic real usage (decision after first N minutes).
- Backtests run and produce artifacts suitable for comparing scenario performance over the YTD window.

# Verification commands
- `python3 run_cli.py --help`
- `python3 -c "from pathlib import Path; assert Path('research/workspaces/research_1/simons_approach/cycle_013').exists(); print('OK: research workspace present')"`

# Stop criteria
- Stop once the YTD-2026 scenarios are defined and runnable, and the first complete run produces comparable artifacts (we can iterate later, but the harness is working).

