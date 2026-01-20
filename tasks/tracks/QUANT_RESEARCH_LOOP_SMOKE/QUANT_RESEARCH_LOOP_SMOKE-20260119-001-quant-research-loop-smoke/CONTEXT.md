PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: QUANT_RESEARCH_LOOP_SMOKE
TASKID: QUANT_RESEARCH_LOOP_SMOKE-20260119-001-quant-research-loop-smoke
SCID: 20260119-001
CPID-BASE: QUANT_RESEARCH_LOOP_SMOKE-20260119-001-001

# Task objective
Validate the new repo-wide quant research artifacts integrate cleanly with tracks, decisions, and workflow gate discipline.

# Relevant state (only what this task needs)
- New experiment folder created: `research/experiments/EXP-20260119-001/`
- New methods registry created: `research/methods/`
- Track CURRENT: `docs/context/tracks/QUANT_RESEARCH_LOOP_SMOKE/CURRENT.md`

# Inputs
- Files:
  - `research/experiments/EXP-20260119-001/`
  - `research/methods/`
- Assumptions:
  - This is a dry-run; no strategy backtest is executed.
- Data window (if relevant):
  - N/A

# Outputs expected
- Files to change:
  - `docs/context/INDEX.md`
  - `docs/DECISIONS.MD`
  - `docs/results/tracks/QUANT_RESEARCH_LOOP_SMOKE/latest.md`
  - `docs/context/tracks/QUANT_RESEARCH_LOOP_SMOKE/checkpoints/QUANT_RESEARCH_LOOP_SMOKE-20260119-001-001.md`
- Artifacts to produce:
  - `tmp/agent/QUANT_RESEARCH_LOOP_SMOKE/last_cmd.log`
  - `research/methods/METHOD_SCORECARD.csv` (generated)

# Evidence pointers (paths only)
- Logs: tmp/agent/QUANT_RESEARCH_LOOP_SMOKE/last_cmd.log
- Results: docs/results/tracks/QUANT_RESEARCH_LOOP_SMOKE/latest.md
- Checkpoints: docs/context/tracks/QUANT_RESEARCH_LOOP_SMOKE/checkpoints/QUANT_RESEARCH_LOOP_SMOKE-20260119-001-001.md
- Decisions: docs/DECISIONS.MD (filter [TRK: QUANT_RESEARCH_LOOP_SMOKE])

