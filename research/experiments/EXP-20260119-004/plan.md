# EXP-20260119-004 — Info-theory feature screening (NAS100_SB, M5)

Mode: Exploration

## Objective
- Use information-theory / decision-theory intuition to rank candidate features by “information gain per research hour”.
- Produce a 30–50 feature ranking with (a) proxy info score, (b) stability across time buckets, and (c) VOI score.
- Pre-commit multiple-testing controls so screening does not devolve into p-hacking.

## Hypothesis (mechanism + falsifier)
- Hypothesis:
  - A small set of simple, non-leaky features computed from NAS100_SB M5 bars materially reduce uncertainty about a *trade-relevant target* (directional edge, tail-risk regime, or cost regime) in a way that is stable across time buckets and worth monetizing.
- Primary falsifier (hard stop):
  - After applying pre-declared multiple-testing controls, the top-ranked features show **unstable proxy info** (sign flips / rank collapse across time buckets) and **no net-of-cost improvement** in at least one clean OOS split when implemented with minimal cBots.

## Data scope
- Instrument(s): `NAS100_SB`
- Timeframe(s): `M5`
- Window:
  - IS: (TBD — must be a contiguous block)
  - OOS: (TBD — at least one contiguous block; preferably 2)
- Timezone/session assumptions:
  - Use UTC; time-of-day buckets are fixed UTC minutes-of-day.

## Targets (screening labels) — choose 1 primary + 1 secondary
Primary target must be definable without strategy-specific leakage.
- **Primary (suggested)**: Forward return sign or quantile over horizon \(H\) bars (e.g., \(H\in\{3,6,12\}\)), with costs proxy handled later.
- **Secondary (risk)**: Forward drawdown / adverse excursion proxy over horizon \(H\).
- **Secondary (cost)**: “Chop / spread-risk proxy” regime label derived from bar microstructure proxies (if no spreads available).

## Candidate feature set (pre-registered; OHLCV-only; family-capped)
Source data: `barcapture_v1` M5 bars (`open,high,low,close,tick_volume`) from NAS100_SB.

Family caps (multiple-testing control):
- **Returns/momentum**: max 6
- **Range/body/wicks/CLV**: max 12
- **Volatility/ATR**: max 6
- **Volume/intensity**: max 6
- **Gaps**: max 3
- **Trend/levels**: max 8
- **Calendar/time-of-day**: max 2

Feature families (initial list; 30–50 total):
- **Returns/momentum**
  - `logret_1`, `logret_3`, `logret_6`, `logret_12`
  - `mom_20` (close / close.shift(20) - 1)
  - `ret_pos_runlen_20` (rolling run-length proxy: consecutive positive `logret_1`, capped)
- **Range/body/wicks/shape**
  - `range` = high-low
  - `range_norm_close` = (high-low)/close
  - `body` = close-open
  - `body_abs`
  - `body_frac_range` = (close-open)/(high-low+eps)
  - `upper_wick` = high-max(open,close)
  - `lower_wick` = min(open,close)-low
  - `wick_total_frac_range` = (upper_wick+lower_wick)/(range+eps)
  - `wick_imbalance` = (upper_wick-lower_wick)/(range+eps)
  - `clv` = ((close-low)-(high-close))/(range+eps)  (∈[-1,1])
  - `close_to_high_frac` = (high-close)/(range+eps)
  - `close_to_low_frac` = (close-low)/(range+eps)
- **Volatility/ATR**
  - `tr` (true range) = max(high-low, abs(high-prev_close), abs(low-prev_close))
  - `atr_14` (rolling mean of `tr`)
  - `atr_50`
  - `rv_14` (rolling sqrt(sum(logret_1^2)))
  - `ret_std_14` (rolling std of `logret_1`)
  - `range_std_50` (rolling std of `range`)
- **Volume/intensity**
  - `log_vol` = log1p(tick_volume)
  - `vol_z_50` (rolling z-score of `log_vol`)
  - `vol_ratio_14_50` (mean vol 14 / mean vol 50)
  - `vol_per_range` = tick_volume/(range+eps)
  - `range_per_vol` = range/(tick_volume+1)
  - `signed_vol` = sign(body) * tick_volume
- **Gaps**
  - `gap` = open - prev_close
  - `gap_norm_atr14` = gap/(atr_14+eps)
  - `gap_abs_norm_atr14`
- **Trend/levels (keep small; avoid indicator bloat)**
  - `sma_20`, `sma_50`
  - `price_vs_sma20_atr14` = (close-sma_20)/(atr_14+eps)
  - `price_vs_sma50_atr14`
  - `sma20_slope_6_atr14` = (sma_20 - sma_20.shift(6))/(atr_14+eps)
  - `sma50_slope_12_atr14`
  - `roll_high_50_dist_atr14` = (close - rolling_max(high,50))/(atr_14+eps)
  - `roll_low_50_dist_atr14` = (close - rolling_min(low,50))/(atr_14+eps)
- **Calendar/time-of-day**
  - `utc_minute_bucket` (fixed UTC bucket; coarse)
  - `day_of_week` (0–6; coarse)

## Baselines (explicit)
- Do nothing / no feature: random ranking baseline for screening metrics (permutation test).
- Simple engineered baseline set (small): ATR/range, returns, time-of-day bucket.
- Confound baselines:
  - Volatility-only score
  - Time-of-day-only score

## Multiple-testing and holdout discipline (non-negotiable)
- **Three-way split**:
  - Train/IS for feature engineering decisions
  - Dev/OOS1 for ranking confirmation (one-time read)
  - Final/OOS2 for monetization confirmation (one-time read)
- **Family definition** (pre-register):
  - Each “feature family” is a group of closely related features (e.g., same base signal with different lookbacks).
- **Guardrails**:
  - Limit candidates per family (cap) and horizon count (cap).
  - Use permutation-based null to calibrate expected top-k scores under no signal.
  - Use FDR-style thresholding or “top-k with null-calibrated cutoff” (details in Selected approach below).

## Fanout — candidate scoring approaches (no leakage)

### Option A — Null-calibrated Mutual-Information proxy via discretization (recommended)
Summary:
- Compute a discretized MI proxy \( \widehat{I}(X;Y) \) using only past-only features, with permutation-based null calibration and time-blocked resampling for stability.
Pros:
- Intuitive “entropy reduction” framing; handles non-linear dependence; cheap enough for 30–50 features.
Cons:
- Sensitive to discretization choice; MI estimates can be biased in finite samples; does not encode decision impact directly.
Failure modes:
- MI inflated by non-stationarity, time-of-day confounds, or leakage; discretization artifacts; unstable ranks due to sample noise.
Verification cost: low/med (offline analysis; no cBots required).
When to choose:
- When you want a pragmatic screening score that is robust-ish and easy to null-calibrate.

### Option B — Predictive information / entropy-reduction proxy via cross-entropy improvement
Summary:
- Fit a simple model \(p(y|x)\) (e.g., logistic for sign; quantile reg for tails) and score features by out-of-sample log-loss improvement vs baselines.
Pros:
- Directly tied to predictive performance; easy to include confounds as covariates; naturally supports OOS scoring.
Cons:
- Model choice matters; risk of overfitting if you tune too much; less “pure MI” framing.
Failure modes:
- Hyperparameter/feature leakage; “model learns ToD/vol” and attributes gain to feature; unstable in small sample regimes.
Verification cost: med.
When to choose:
- When you can keep models very simple and want a score aligned with downstream predictiveness.

### Option C — MDL-style compression: “bits saved” in a simple coder
Summary:
- Treat the future label sequence as data; a feature is good if it reduces code length (description length) of \(Y\) under a simple, fixed coding scheme.
Pros:
- Built-in simplicity bias; aligns with “don’t add feature bloat”; conceptually strong.
Cons:
- Harder to implement cleanly; easy to accidentally smuggle modeling choices; still needs null calibration.
Failure modes:
- Compression gain dominated by regime shifts/ToD; coding scheme mismatch; unstable.
Verification cost: med/high.
When to choose:
- When you want a strong bias toward small/simple features and are willing to pay implementation cost.

## Fanin — Selected approach
Selected: **Option A (Null-calibrated MI proxy via discretization)**.

Rationale:
- Minimal complexity, non-parametric dependence capture, and null-calibration directly supports multiple-testing control while keeping engineering effort low.

What we are not doing (explicitly)
- Not doing complex regime models (HMM, Hawkes) in this experiment’s first pass.
- Not tuning discretization/lookbacks on OOS; discretization will be pre-declared and stress-tested only via stability diagnostics.
- Not claiming profitability from screening metrics alone.

## Selected approach details (operational)
- Feature computation: all features computed at bar close \(t\); any decisions/predictions apply to \(t+1\) or later.
- Discretization:
  - \(X\): quantile bins (e.g., 10 bins), computed using *past-only* rolling quantiles within each split.
  - \(Y\): binary (sign) or 3-bin (down/flat/up) using thresholds pre-declared.
- Proxy info score:
  - \( \widehat{I}(X;Y) \) computed on each split and time bucket.
  - Null calibration: permute \(Y\) in blocks (to preserve autocorrelation) to estimate null distribution; report z-score or p-value and “expected top-k under null”.
- Stability:
  - Bucket stability: monthly and “regime” buckets (e.g., vol terciles; ToD buckets) with rank correlation + sign stability.
- VOI score:
  - VOI \(=\Pr(\Delta a \neq 0)\times \mathbb{E}[\Delta U \mid \text{signal true}]\).
  - Proxy in screening: \(\Pr(\Delta a \neq 0)\) approximated by how often feature crosses an action threshold; \(\Delta U\) approximated by spread between conditional outcomes (top vs bottom bin) net-of-cost proxy.

## Predefined falsifiers (how this can mislead)
- **Leakage trap**: any feature uses same-bar information that is not available at decision time (e.g., high/low of bar used for entry inside the bar) → hard fail.
- **Confound dominance**: feature score collapses after controlling for volatility + time-of-day (e.g., partial-out or stratified) → treat as confound proxy, not a new signal.
- **Non-stationarity**: high MI in one period but rank collapses in the next (low rank correlation; sign flips) → do not monetize.
- **Multiple-testing illusion**: top scores are consistent with null “best-of-many” once calibrated (top-k expected under null is similar) → do not proceed.

## How to run (placeholder)
- (TBD once analysis script exists for this track)

