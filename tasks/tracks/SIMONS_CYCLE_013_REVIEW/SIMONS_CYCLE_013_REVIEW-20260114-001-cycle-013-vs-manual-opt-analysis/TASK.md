TRK: SIMONS_CYCLE_013_REVIEW
TASKID: SIMONS_CYCLE_013_REVIEW-20260114-001-cycle-013-vs-manual-opt-analysis
SCID: 20260114-001

# Objective
Review results from `research/workspaces/research_1/simons_approach/cycle_013` against the manual optimisation run in `research/workspaces/research_1/simons_approach/cycle_013/manual_opt_run`, and analyze why the top performers in the manual run did much better than the variants in cycle_013.

# Constraints / Non-goals
- Do not re-run large optimizations unless strictly required to explain the delta.
- No parameter-tuning changes yet; this task is analysis + explanation only.

# Touchpoints (files/modules)
- research/workspaces/research_1/simons_approach/cycle_013/
- research/workspaces/research_1/simons_approach/cycle_013/manual_opt_run/
- docs/results/tracks/SIMONS_CYCLE_013_REVIEW/latest.md (to be produced)

# Acceptance criteria
- Produce a clear comparison of performance metrics between cycle_013 variants and manual_opt_run top performers.
- Identify and document the most plausible drivers of the performance gap (e.g., parameter region, constraints, sampling/selection bias, data window, execution differences, fees/slippage assumptions, risk controls).
- Include concrete evidence pointers (file paths) to the artifacts used for the conclusions.

# Verification commands
- `python3 -c "import pathlib; p1=pathlib.Path('research/workspaces/research_1/simons_approach/cycle_013'); p2=p1/'manual_opt_run'; assert p1.exists() and p1.is_dir(); assert p2.exists() and p2.is_dir(); print('OK: cycle_013 + manual_opt_run exist')"`

# Stop criteria
- Stop after producing an evidence-backed explanation and a short list of follow-up experiments (not executed) that would validate the hypotheses.

