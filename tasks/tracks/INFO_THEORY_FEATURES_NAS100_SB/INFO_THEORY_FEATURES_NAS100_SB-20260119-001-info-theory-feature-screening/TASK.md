TRK: INFO_THEORY_FEATURES_NAS100_SB
TASKID: INFO_THEORY_FEATURES_NAS100_SB-20260119-001-info-theory-feature-screening
SCID: 20260119-001

# Objective
Create an information-theory-inspired screening workflow to rank 30–50 candidate features for NAS100_SB M5, with stability + VOI scoring, while controlling multiple testing and holdout exhaustion.

# Constraints / Non-goals
- Screening only: must still validate with baselines + OOS/walk-forward before claiming “works”.
- No leakage: feature construction and scoring must be past-only; no same-bar execution.
- Explicit multiple-testing controls; avoid holdout exhaustion.
- Minimal diffs; no repo-wide refactors.
- No cBot implementation yet in this task step (docs/scaffold only).

# Touchpoints (files/modules)
- docs/context/tracks/INFO_THEORY_FEATURES_NAS100_SB/CURRENT.md
- research/experiments/EXP-20260119-004/{plan,sanity,results,decision}.md
- research/experiments/EXP-20260119-004/{config.json,RUN_METADATA.json,code_ref.txt}
- research/methods/{METHODS.yml,USAGE_LOG.ndjson,METHOD_SCORECARD.csv} (later, when logging methods)
- tmp/agent/INFO_THEORY_FEATURES_NAS100_SB/ (logs; later)

# Acceptance criteria
- Ranked list of 30–50 candidate features with:
  - proxy info score (MI-style / entropy-reduction proxy; limitations stated)
  - stability across time buckets
  - VOI score (P(action changes) × impact if true)
- Top 3 features monetized with minimal cBots and net-of-cost backtests (later step; not in scaffold).
- Methods logged (new cards for VOI and MI-style screening).

# Verification commands
- (none — documentation scaffolding only)

# Stop criteria
- Stop after task envelope + track + experiment scaffold + fanout/fanin + sanity gate draft are created and linked.

