TRK: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB
TASKID: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB-20260119-001-stress-sentiment-proxy
SCID: 20260119-001

# Objective
Import behavioral/NLP-style thinking by building a non-leaky sentiment/stress proxy from price/volume microstructure-like signals (no external news) on `NAS100_SB`, and use it to gate trades or size risk net-of-cost.

# Constraints / Non-goals
- No external data feeds.
- Proxy must be non-leaky (past-only) and validated OOS.
- Must prove it’s not just a volatility proxy (explicit confounding checks).
- Minimal diffs; no repo-wide refactors.

# Touchpoints (files/modules)
- `docs/context/tracks/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/CURRENT.md`
- `docs/context/tracks/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/checkpoints/*`
- `research/experiments/EXP-20260119-003/*`
- `research/methods/METHODS.yml`, `research/methods/USAGE_LOG.ndjson`, `research/methods/METHOD_SCORECARD.csv`
- `docs/DECISIONS.MD`

# Acceptance criteria
- Define 3–5 stress/sentiment proxy features based on OHLCV patterns (e.g., range expansion + reversal, gap-like moves, tail-bar clustering).
- Show whether the proxy predicts drawdown risk or slippage regimes (diagnostics + OOS).
- Confounding checks: show proxy retains signal after controlling for volatility and time-of-day.
- Monetize: backtest base strategy vs base+proxy filter/sizer net-of-cost.

# Verification commands
- (to be filled after first backtest/diagnostics run; all long outputs go to `tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/`)

# Stop criteria
- If proxy adds no incremental information beyond volatility/time-of-day on OOS, stop (no monetization iteration).

