# EXP-20260119-003 — Behavioral sentiment/stress proxy (price/volume only, NAS100_SB)

Mode: Exploration

## Objective
- Build 3–5 non-leaky “stress/sentiment proxy” features from OHLCV (microstructure-like patterns without external news).
- Diagnose whether the proxy predicts drawdown/slippage regimes and adds information beyond volatility/time-of-day.
- Monetize as a no-trade filter and/or sizing modifier and evaluate net-of-cost.

## Hypothesis (mechanism + falsifier)
- Hypothesis:
  - Latent “stress/sentiment” states manifest as *specific shapes/clustering* of bars (tails, failed breakouts, reversal after range expansion, gap-like discontinuities, volume shocks) that anticipate adverse execution regimes (higher drawdown risk / worse slippage) beyond what realized volatility alone captures.
- Primary falsifier (hard stop):
  - On OOS, after controlling for volatility and time-of-day (bucketed or modeled), the proxy has **no incremental predictive power** for adverse regimes and does not improve net-of-cost outcomes when used as a gate/sizer.

## Proxy feature definitions (past-only)
Compute all features using only information available at bar close \(t\) to affect decisions at \(t+1\) or later.

1) **Range expansion + reversal (REx→Rev)**
   - Signal when current bar range is high relative to recent history *and* close location indicates rejection (e.g., large upper wick then close in bottom quartile, or vice versa).
2) **Tail-bar clustering (TailCluster)**
   - Rolling count/fraction of “tail bars” in the last \(N\) bars (tails defined by wick-to-range ratio threshold).
3) **Gap-like discontinuity (GapLike)**
   - Open-to-previous-close jump normalized by recent ATR/range (works on bar data as a proxy for discontinuous price discovery).
4) **Volume shock + fade (VolShockFade)**
   - Volume z-score spike with low signed progress (large range but small close-to-open), or reversal on the next bar.
5) **Directional churn / fragility (Churn)**
   - High intrabar movement relative to net displacement over a rolling window (range sum / abs net move).

## Data scope
- Instrument(s): `NAS100_SB`
- Timeframe(s): to be declared by the backtest scenario(s) used (likely M1/M5).
- Window:
  - Must include explicit IS/OOS split(s) and at least one additional OOS period before claiming stability.
- Timezone/session assumptions:
  - Use scenario-declared timezone (prefer UTC); time-of-day confounds must use fixed UTC buckets (no within-day percentile lookahead).

## Baselines
- Do nothing (no gating; baseline strategy / baseline exposure)
- Volatility-only gate (explicit confound baseline): gate/sizer using only realized vol (e.g., rolling ATR/range)
- Time-of-day-only gate (explicit confound baseline): fixed UTC bucket rules
- Random gate matched to retention rate (to sanity-check “just trading less”)

## Gates checklist (promote to Validation before claiming “works”)
- Data Window Validity Gate: proxy windows must have sufficient warmup and non-degenerate values.
- Leakage Gate: strict past-only rolling features; no within-day percentiles that peek into future bars.
- OOS discipline: at least 1 held-out OOS split; prefer 2.
- Confounds: demonstrate incremental value beyond vol and time-of-day.
- Costs/execution realism: evaluate net-of-cost; include slippage-regime diagnostic even if slippage modeling is limited.

## Method candidates (ingested)
- `bar_shape_tokenization_market_language` (tokenize bars into a small vocabulary; window-as-document)
- `latent_state_stress_hmm` (HMM/regime-switching to produce P(stress))
- `tail_event_burstiness_hawkes` (tail-event clustering/intensity as stress proxy)

## How to run
- (TBD once the analysis/backtest commands are wired for this track)

