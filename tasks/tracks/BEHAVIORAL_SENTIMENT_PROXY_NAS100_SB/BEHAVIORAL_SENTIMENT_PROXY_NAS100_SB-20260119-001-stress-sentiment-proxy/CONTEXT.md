PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB
TASKID: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB-20260119-001-stress-sentiment-proxy
SCID: 20260119-001
CPID-BASE: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB-20260119-001-001

# Task objective
Build and validate a price/volume-only stress proxy for `NAS100_SB`, then test it as a trade gate / sizing modifier with explicit confound checks.

# Relevant state (only what this task needs)
- Track initialized: `docs/context/tracks/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/`
- Active experiment folder: `research/experiments/EXP-20260119-003/` (Exploration)
- No code runs performed yet for this track (docs scaffolding only so far).

# Inputs
- Files:
  - `research/experiments/EXP-20260119-003/plan.md` (proxy definitions + gates)
  - `research/experiments/EXP-20260119-003/config.json` (data scope / params)
- Assumptions:
  - Only past bars are used to compute proxy (rolling windows with warmup).
  - Any time-of-day features must be fixed and past-known (no within-day percentile lookahead).
- Data window (if relevant):
  - Defined by the chosen backtest scenario(s); must include explicit IS/OOS split(s).

# Outputs expected
- Files to change:
  - `research/experiments/EXP-20260119-003/*` (results + decisions)
  - `research/methods/*` (method cards + usage log + regenerated scorecard)
  - `docs/DECISIONS.MD` (track-tagged decision entry)
  - new checkpoint(s) under `docs/context/tracks/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/checkpoints/`
- Artifacts to produce:
  - small diagnostic tables/plots under `research/experiments/EXP-20260119-003/artifacts/`
  - long logs under `tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/`

# Evidence pointers (paths only)
- Logs: tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/last_cmd.log
- Results: docs/results/tracks/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/latest.md
- Checkpoints: docs/context/tracks/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/checkpoints/...
- Decisions: docs/DECISIONS.MD#... (tagged [TRK: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB])

