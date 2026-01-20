TRK: QUANT_RESEARCH_LOOP_SMOKE
TASKID: QUANT_RESEARCH_LOOP_SMOKE-20260119-001-quant-research-loop-smoke
SCID: 20260119-001

# Objective
Smoke test the repo-wide quant research loop scaffolding (experiments + methods registry) within the existing track/task/checkpoint system.

# Constraints / Non-goals
- No changes to existing research pipelines.
- Keep diffs minimal; only scaffolding + logging.

# Touchpoints (files/modules)
- research/experiments/
- research/methods/
- docs/context/tracks/QUANT_RESEARCH_LOOP_SMOKE/
- docs/results/tracks/QUANT_RESEARCH_LOOP_SMOKE/
- docs/DECISIONS.MD

# Acceptance criteria
- `research/experiments/EXP-20260119-001/` exists with required docs.
- `research/methods/` exists with METHODS + USAGE_LOG + generated scorecard.
- A decision entry exists tagged `[TRK: QUANT_RESEARCH_LOOP_SMOKE]`.
- A checkpoint exists for this track.

# Verification commands
- `python3 research/methods/build_scorecard.py`

# Stop criteria
- Stop once the above is satisfied and pointers are present in track CURRENT + latest results.

