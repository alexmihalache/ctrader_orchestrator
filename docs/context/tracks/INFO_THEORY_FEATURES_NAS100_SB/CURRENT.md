PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: INFO_THEORY_FEATURES_NAS100_SB
SCID: 20260119-001
CPID: INFO_THEORY_FEATURES_NAS100_SB-20260119-001-003

# Objective
Import information-theory / VOI thinking to guide feature discovery + prioritization for NAS100_SB (M5), while explicitly controlling multiple testing and preventing holdout exhaustion.

# Non-negotiables
- execution-first
- minimal diffs
- long outputs -> tmp/agent/INFO_THEORY_FEATURES_NAS100_SB/
- summaries -> docs/results/tracks/INFO_THEORY_FEATURES_NAS100_SB/latest.md

# Current status
- Bar exports generated for IS/OOS1/OOS2 (NAS100_SB M5) via `barcapture_v1`.
- Screening script added (`EXP-20260119-004/run_screen.py`) and rankings produced under `EXP-20260119-004/artifacts/`.
- Next: compute and record Data Window Validity Gate stats (counts/coverage) for the exact configured windows.
- Workflow gate: task/CURRENT/checkpoint updated this milestone to allow further runs.
- Completed screening + leakage traps + minimal monetization backtests; see `EXP-20260119-004/results.md` and `decision.md`.

# Next actions
1) If continuing: choose a base strategy and re-test top features as **filters/sizers** (retention-matched baselines), not as standalone strategies.
2) Otherwise: stop and archive this exploration as “screening useful, standalone monetization fails”.

# Verification (minimum)
- Command: (none — documentation scaffolding only)
- Success criteria: track/task/experiment docs exist and are linked from `docs/context/tracks/INFO_THEORY_FEATURES_NAS100_SB/CURRENT.md`.

# Stop criteria
- Stop after experiment scaffold + fanout/fanin + sanity gate drafts are in place (no code changes yet).

# Pointers
- Latest checkpoint: docs/context/tracks/INFO_THEORY_FEATURES_NAS100_SB/checkpoints/INFO_THEORY_FEATURES_NAS100_SB-20260119-001-003.md
- Latest results: docs/results/tracks/INFO_THEORY_FEATURES_NAS100_SB/latest.md
- Decisions: docs/DECISIONS.MD (filter [TRK: INFO_THEORY_FEATURES_NAS100_SB])
- Tasks: tasks/tracks/INFO_THEORY_FEATURES_NAS100_SB/
  - Active task: tasks/tracks/INFO_THEORY_FEATURES_NAS100_SB/INFO_THEORY_FEATURES_NAS100_SB-20260119-001-info-theory-feature-screening/
- Active experiment: research/experiments/EXP-20260119-004/

