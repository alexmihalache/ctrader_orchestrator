PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: SIMONS_CYCLE_013_REVIEW
TASKID: SIMONS_CYCLE_013_REVIEW-20260114-001-cycle-013-vs-manual-opt-analysis
SCID: 20260114-001
CPID-BASE: SIMONS_CYCLE_013_REVIEW-20260114-001-001

# Task objective
Explain why `cycle_013/manual_opt_run` top performers materially outperform the `cycle_013` variants, using evidence from artifacts in the workspace.

# Relevant state (only what this task needs)
- The two sources to compare live under:
  - `research/workspaces/research_1/simons_approach/cycle_013/`
  - `research/workspaces/research_1/simons_approach/cycle_013/manual_opt_run/`

# Inputs
- Files:
  - `research/workspaces/research_1/simons_approach/cycle_013/**`
  - `research/workspaces/research_1/simons_approach/cycle_013/manual_opt_run/**`
- Assumptions:
  - Both runs are comparable (same instrument universe, data window, cost model) unless artifacts indicate otherwise.
  - “Top performers” is defined by the primary metric used in the run artifacts (to be confirmed from files).
- Data window (if relevant):
  - To be read from run metadata/artifacts.

# Outputs expected
- Files to change:
  - `docs/context/tracks/SIMONS_CYCLE_013_REVIEW/CURRENT.md`
  - `docs/context/tracks/SIMONS_CYCLE_013_REVIEW/checkpoints/SIMONS_CYCLE_013_REVIEW-20260114-001-001.md`
  - `docs/context/INDEX.md`
- Artifacts to produce:
  - `docs/results/tracks/SIMONS_CYCLE_013_REVIEW/latest.md`
  - Optional: supporting extracts under `tmp/agent/SIMONS_CYCLE_013_REVIEW/`

# Evidence pointers (paths only)
- Logs: `tmp/agent/SIMONS_CYCLE_013_REVIEW/...`
- Results: `docs/results/tracks/SIMONS_CYCLE_013_REVIEW/latest.md`
- Checkpoints: `docs/context/tracks/SIMONS_CYCLE_013_REVIEW/checkpoints/...`
- Decisions: `docs/DECISIONS.MD` (filter `[TRK: SIMONS_CYCLE_013_REVIEW]`)

