PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB
SCID: 20260119-001
CPID: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB-20260119-001-002

# Objective
Build a non-leaky behavioral “sentiment/stress” proxy from price/volume microstructure-like signals (no news) on `NAS100_SB`.
Validate OOS, prove it’s not just a volatility proxy, and monetize as a trade gate or sizing modifier net-of-cost.

# Non-negotiables
- execution-first
- minimal diffs
- long outputs -> tmp/agent/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/
- summaries -> docs/results/tracks/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/latest.md

# Current status
- Stress proxy implemented and A/B tested (base vs stress-block). Current verdict: do not promote yet.

# Next actions
1) If continuing: widen proxy dynamic range and re-run A/B with IS-chosen threshold on >=2 OOS periods.
2) Try a base strategy with higher trade count and/or non-pinned position sizing (to test sizing modifiers).
3) Optional: implement a vol-only baseline gate for retention-matched comparison.

# Verification (minimum)
- Command: (none — docs scaffolding only)
- Success criteria: track/task/experiment pointers exist and are consistent.

# Stop criteria
- If proxies collapse to a pure volatility proxy after confound checks, do not proceed to monetization.

# Pointers
- Active experiment: research/experiments/EXP-20260119-003/
- Latest checkpoint: docs/context/tracks/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/checkpoints/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB-20260119-001-002.md
- Latest results: docs/results/tracks/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/latest.md
- Decisions: docs/DECISIONS.MD (filter [TRK: BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB])
- Tasks: tasks/tracks/BEHAVIORAL_SENTIMENT_PROXY_NAS100_SB/
- Related (optional): docs/context/tracks/ALPHA_SPRINT_M5_NAS100_SB/

