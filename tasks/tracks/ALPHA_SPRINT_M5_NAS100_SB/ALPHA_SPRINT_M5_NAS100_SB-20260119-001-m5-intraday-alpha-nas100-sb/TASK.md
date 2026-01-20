TRK: ALPHA_SPRINT_M5_NAS100_SB
TASKID: ALPHA_SPRINT_M5_NAS100_SB-20260119-001-m5-intraday-alpha-nas100-sb
SCID: 20260119-001

# Objective
Generate and rapidly test intraday M5 alpha ideas for `NAS100_SB` and promote exactly 1 idea into Validation with an explicit falsifier + next tests.

# Constraints / Non-goals
- M5 bars only.
- Intraday only; strategy must be flat by end of chosen day boundary (to be defined in experiment config).
- Conservative execution assumptions; include >=3 cost levels sensitivity.
- Must run Data Window Validity Gate before trusting any computed window/session feature.
- Minimal diffs; no repo-wide refactors.

# Touchpoints (files/modules)
- docs/context/tracks/ALPHA_SPRINT_M5_NAS100_SB/CURRENT.md
- research/experiments/EXP-20260119-*/ (new experiment folder)
- research/shared/strategies/ (3 new minimal cBots + csproj)
- docs/results/tracks/ALPHA_SPRINT_M5_NAS100_SB/latest.md
- research/methods/{METHODS.yml,USAGE_LOG.ndjson,METHOD_SCORECARD.csv}
- docs/DECISIONS.MD

# Acceptance criteria
- Task envelope exists under `tasks/tracks/ALPHA_SPRINT_M5_NAS100_SB/ALPHA_SPRINT_M5_NAS100_SB-20260119-001-m5-intraday-alpha-nas100-sb/`.
- One exploration EXP folder created and linked from `docs/context/tracks/ALPHA_SPRINT_M5_NAS100_SB/CURRENT.md`.
- 3 minimal cBots scaffolded, built, backtested; results summarized vs baselines and with cost sensitivity.
- Exactly 1 candidate promoted to Validation with explicit falsifier + next tests in `plan.md`.
- Method usage logged; scorecard regenerated.

# Verification commands
- CLI available (no creds required):
  - `python3 run_cli.py --help`
- Methods scorecard generation:
  - `python3 research/methods/build_scorecard.py`
- Backtest evidence (read-only metric extraction):
  - `python3 run_cli.py report-metrics --job-id 9b74ea6a831357c1`

# Stop criteria
- Stop after: 3 prototypes tested + 1 promoted to Validation (and 2 explicitly not promoted), with methods log + decision + checkpoint written.

