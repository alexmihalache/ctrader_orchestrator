PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: ALPHA_SPRINT_M5_NAS100_SB
SCID: 20260119-001
CPID: ALPHA_SPRINT_M5_NAS100_SB-20260119-001-002

# Objective
Generate and rapidly test intraday M5 alpha ideas for `NAS100_SB`: scaffold 3 minimal cBots, run quick backtests with conservative execution assumptions (>=3 cost levels), and promote exactly 1 idea into Validation with a falsifier + next tests.

# Non-negotiables
- execution-first
- minimal diffs
- M5 bars, intraday only; flat by end of chosen day boundary
- Data Window Validity Gate required before trusting any computed window/session feature
- long outputs -> tmp/agent/ALPHA_SPRINT_M5_NAS100_SB/
- summaries -> docs/results/tracks/ALPHA_SPRINT_M5_NAS100_SB/latest.md

# Current status
- Track initialized; task envelope + initial checkpoint created.
- Fanout/fanin complete; top 3 candidates selected (A/B/C).
- Exploration runs complete; C promoted to Validation with a strict plan (see `research/experiments/EXP-20260119-002/plan.md`).

# Next actions
1) Scaffold 3 minimal cBots for A/B/C under `research/shared/strategies/`.
2) Run quick backtests (>=2 time splits, >=3 cost levels) and record logs under `tmp/agent/ALPHA_SPRINT_M5_NAS100_SB/`.
3) Populate `research/experiments/EXP-20260119-002/{sanity.md,results.md,decision.md}` and promote exactly 1 idea into Validation with explicit falsifier + next tests.

# Verification (minimum)
- Command: `python3 run_cli.py report-metrics --job-id 9b74ea6a831357c1`
- Success criteria: prints JSON metrics for the referenced job and exits 0

# Stop criteria
- Stop once we have: 3 minimal cBots + quick backtests with baselines + cost sensitivity, and exactly 1 candidate promoted into Validation with an explicit falsifier and next tests; methods log + scorecard updated; decision + checkpoint written.

# Pointers
- Task folder: tasks/tracks/ALPHA_SPRINT_M5_NAS100_SB/ALPHA_SPRINT_M5_NAS100_SB-20260119-001-m5-intraday-alpha-nas100-sb/
- Active experiment: research/experiments/EXP-20260119-002/
- Latest checkpoint: docs/context/tracks/ALPHA_SPRINT_M5_NAS100_SB/checkpoints/ALPHA_SPRINT_M5_NAS100_SB-20260119-001-002.md
- Latest results: docs/results/tracks/ALPHA_SPRINT_M5_NAS100_SB/latest.md
- Decisions: docs/DECISIONS.MD (filter [TRK: ALPHA_SPRINT_M5_NAS100_SB])
- Tasks: tasks/tracks/ALPHA_SPRINT_M5_NAS100_SB/

