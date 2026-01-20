CPID: QUANT_RESEARCH_LOOP_SMOKE-20260119-001-001
TRK: QUANT_RESEARCH_LOOP_SMOKE
SCID: 20260119-001
When: 2026-01-19 00:00

# What changed
- Added repo-wide quant research loop scaffolding (experiments + methods registry + Cursor commands/rule).

# Files changed
- research/experiments/README.md
- research/experiments/EXP-20260119-001/*
- research/methods/*
- research/ASSUMPTIONS.md
- .cursor/commands/research/experiment_scaffold.md
- .cursor/commands/research/methods_log.md
- .cursor/commands/research/mode_switch.md
- .cursor/rules/quant_research_loop.mdc

# Evidence / results
Commands run:
- `python3 research/methods/build_scorecard.py 2>&1 | tee tmp/agent/QUANT_RESEARCH_LOOP_SMOKE/last_cmd.log` → pending
Logs/artifacts:
- tmp/agent/QUANT_RESEARCH_LOOP_SMOKE/last_cmd.log

# Decisions
- docs/DECISIONS.MD (entry to be appended) [TRK: QUANT_RESEARCH_LOOP_SMOKE]

# Next actions
1) Run the scorecard generator and update latest.md outcome.
2) Append a smoke decision entry and update INDEX last touched track.

# Verification commands
- `python3 research/methods/build_scorecard.py` (writes `research/methods/METHOD_SCORECARD.csv`)

