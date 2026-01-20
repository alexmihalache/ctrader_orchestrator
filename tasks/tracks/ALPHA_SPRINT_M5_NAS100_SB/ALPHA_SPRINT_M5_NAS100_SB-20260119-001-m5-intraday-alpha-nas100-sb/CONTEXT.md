PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: ALPHA_SPRINT_M5_NAS100_SB
TASKID: ALPHA_SPRINT_M5_NAS100_SB-20260119-001-m5-intraday-alpha-nas100-sb
SCID: 20260119-001
CPID-BASE: ALPHA_SPRINT_M5_NAS100_SB-20260119-001-001

# Task objective
Intraday M5 alpha sprint on `NAS100_SB`: prototype 3 minimal cBots, run quick backtests with conservative execution assumptions and cost sensitivity, then promote exactly 1 idea into Validation with a tight falsifier-driven plan.

# Relevant state (only what this task needs)
- Build/backtest harness entrypoint: `python3 run_cli.py` (build-dotnet + run-job/sweep).
- Existing cBot examples live under `research/shared/strategies/`.
- Experiments are repo-wide under `research/experiments/` and are linked from track CURRENT.

# Inputs
- Files:
  - `run_cli.py`
  - `core/src/ctrader_orchestrator/cli.py`
  - `core/src/ctrader_orchestrator/adapters/ctrader/direct_runner.py`
- Assumptions:
  - `NAS100_SB` data is available to cTrader CLI on this machine/account.
  - We will define an explicit “day boundary” (e.g., 22:00 UTC) inside the experiment config and enforce flat-at-boundary in each cBot.
- Data window (if relevant):
  - M5 bars; intraday-only windows/session features gated by Data Window Validity Gate.

# Outputs expected
- Files to change:
  - `docs/context/tracks/ALPHA_SPRINT_M5_NAS100_SB/CURRENT.md` (pointers as we progress)
  - `docs/results/tracks/ALPHA_SPRINT_M5_NAS100_SB/latest.md`
  - `research/experiments/EXP-20260119-00N/*`
  - `research/methods/{METHODS.yml,USAGE_LOG.ndjson,METHOD_SCORECARD.csv}`
  - `docs/DECISIONS.MD`
- Artifacts to produce:
  - `tmp/agent/ALPHA_SPRINT_M5_NAS100_SB/last_cmd.log` (backtest/build logs; no large logs pasted into markdown)

# Evidence pointers (paths only)
- Logs: tmp/agent/ALPHA_SPRINT_M5_NAS100_SB/...
- Results: docs/results/tracks/ALPHA_SPRINT_M5_NAS100_SB/latest.md
- Checkpoints: docs/context/tracks/ALPHA_SPRINT_M5_NAS100_SB/checkpoints/...
- Decisions: docs/DECISIONS.MD#... (tagged [TRK: ALPHA_SPRINT_M5_NAS100_SB])

