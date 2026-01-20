PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: QUANT_RESEARCH_LOOP_SMOKE
SCID: 20260119-001
CPID: QUANT_RESEARCH_LOOP_SMOKE-20260119-001-001

# Objective
Validate the repo-wide quant research loop scaffolding end-to-end (tracks + experiments + methods registry + decisions + evidence pointers).

# Non-negotiables
- execution-first
- minimal diffs
- long outputs -> tmp/agent/QUANT_RESEARCH_LOOP_SMOKE/
- summaries -> docs/results/tracks/QUANT_RESEARCH_LOOP_SMOKE/latest.md

# Current status
- Experiment scaffold exists: `research/experiments/EXP-20260119-001/`
- Methods registry exists: `research/methods/`

# Next actions
1) Run the scorecard generator and capture logs.
2) Append a smoke decision entry and checkpoint.

# Verification (minimum)
- Command: `python3 research/methods/build_scorecard.py`
- Success criteria: writes `research/methods/METHOD_SCORECARD.csv` and exits 0

# Stop criteria
- Stop once the smoke track has: a linked EXP folder, a method usage record, a generated scorecard, a decision entry, and a checkpoint.

# Pointers
- Task folder: tasks/tracks/QUANT_RESEARCH_LOOP_SMOKE/QUANT_RESEARCH_LOOP_SMOKE-20260119-001-quant-research-loop-smoke/
- Active experiment: research/experiments/EXP-20260119-001/
- Latest checkpoint: docs/context/tracks/QUANT_RESEARCH_LOOP_SMOKE/checkpoints/QUANT_RESEARCH_LOOP_SMOKE-20260119-001-001.md
- Latest results: docs/results/tracks/QUANT_RESEARCH_LOOP_SMOKE/latest.md
- Decisions: docs/DECISIONS.MD (filter [TRK: QUANT_RESEARCH_LOOP_SMOKE])
- Tasks: tasks/tracks/QUANT_RESEARCH_LOOP_SMOKE/

