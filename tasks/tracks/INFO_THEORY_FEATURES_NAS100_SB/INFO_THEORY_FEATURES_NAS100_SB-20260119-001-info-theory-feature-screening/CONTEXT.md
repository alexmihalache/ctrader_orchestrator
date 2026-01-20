PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: INFO_THEORY_FEATURES_NAS100_SB
TASKID: INFO_THEORY_FEATURES_NAS100_SB-20260119-001-info-theory-feature-screening
SCID: 20260119-001
CPID-BASE: INFO_THEORY_FEATURES_NAS100_SB-20260119-001-001

# Task objective
Information-theory / VOI-guided feature discovery and prioritization for NAS100_SB M5, with explicit multiple-testing and holdout exhaustion controls.

# Relevant state (only what this task needs)
- Existing experiment templates: `research/experiments/EXP-20260119-001/` and prior research patterns in `research/experiments/EXP-20260119-003/`.
- Track scaffolding created under `docs/context/tracks/INFO_THEORY_FEATURES_NAS100_SB/`.

# Inputs
- Files:
  - `docs/context/tracks/INFO_THEORY_FEATURES_NAS100_SB/CURRENT.md`
  - `research/experiments/EXP-20260119-004/` (to be created)
- Assumptions:
  - Screening uses only information available at bar-close \(t\) to predict outcomes defined on \(t+1...\).
  - Multiple-testing guardrails will be baked into the screening plan before ranking.
- Data window (if relevant):
  - Instrument: NAS100_SB
  - Timeframe: M5
  - Window: to be specified in experiment config after gates are defined (IS/OOS split required).

# Outputs expected
- Files to change:
  - `research/experiments/EXP-20260119-004/{plan,sanity,results,decision}.md`
  - `docs/context/tracks/INFO_THEORY_FEATURES_NAS100_SB/CURRENT.md` (pointer)
- Artifacts to produce:
  - Ranking table + stability/decay analysis (durable small artifact under experiment folder; raw logs under tmp).

# Evidence pointers (paths only)
- Logs: tmp/agent/INFO_THEORY_FEATURES_NAS100_SB/...
- Results: docs/results/tracks/INFO_THEORY_FEATURES_NAS100_SB/latest.md
- Checkpoints: docs/context/tracks/INFO_THEORY_FEATURES_NAS100_SB/checkpoints/...
- Decisions: docs/DECISIONS.MD#... (later)
- Experiment artifacts: research/experiments/EXP-20260119-004/artifacts/feature_screen_rankings.csv

