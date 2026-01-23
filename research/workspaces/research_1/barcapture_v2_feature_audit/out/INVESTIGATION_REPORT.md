# barcapture_v2 feature audit — investigation report

## Executive summary (plain language)
We ran the new `barcapture_v2` robot and collected detailed “inside-the-bar” features at **m1**, **m5**, and **h1** resolution. We then tested which features appear to relate to **future** short-horizon price moves and which are mostly redundant or unstable.

Key takeaways:
- **Many “features” are duplicates** (e.g. `tick_count` vs `update_count`; bid vs ask variants). These should be **collapsed** to reduce payload with almost no information loss.
- **Raw OHLC is still core bar data** and should remain in the default output for bar reconstruction/compatibility. However, raw OHLC is **not** a robust standalone *predictive* feature because it is **non-stationary**; treat it as “core data” rather than “alpha signal”.
- We should keep **mid OHLC** as the default bar core, and move **bid/ask OHLC** behind an optional parameter (payload + redundancy control).
- The most defensible “must keep” defaults are the **diagnostic microstructure measures** that help characterize regime/liquidity/volatility even when they are not strongly predictive:
  - **spread** dynamics (`spread_std`, `spread_twap`, `spread_change_count`)
  - **activity** (`tick_count` (or `update_count`, but not both), `gap_mean_ms`, `gap_max_ms`)
  - **shape/path** (`mid_range`, `mid_body`, `clv_mid`, and optionally `sign_change_count`)
- Some “micro-dynamics” features (quote movement decomposition, run-length/sign change features) show **small** but sometimes **consistent** effects at specific horizons/intervals; treat these as **optional** toggles, not defaults.

## Scope / what was evaluated
### Data generation (robot runs)
Robot: `BarCaptureV2` (`research/shared/strategies/barcapture_v2/`)

We ran two backtests (tick period):
- **2-day smoke** (m1/m5/h1): job `3b54011cd3aa02be` → `research/workspaces/research_1/barcapture_v2_feature_audit/data/*.csv`
- **30-day sample** (m1/m5/h1): job `6b5461af0d4cfdbc` → `research/workspaces/research_1/barcapture_v2_feature_audit/data/2022jan_30d/*.csv`

Evidence pointers (artifacts):
- `research/workspaces/research_1/artifacts/jobs/6b5461af0d4cfdbc/raw/report.json`
- `research/workspaces/research_1/artifacts/jobs/6b5461af0d4cfdbc/raw/resolved_params.json`
- `research/workspaces/research_1/artifacts/jobs/6b5461af0d4cfdbc/raw/stdout.log`

### What “signal” means here
We used a **predictive** definition of signal:
- \(y_{t+h} = \log(\text{mid\_close}_{t+h}) - \log(\text{mid\_close}_t)\) for horizons \(h \in \{1,2,5\}\) **bars**.

And we also used a **diagnostic** definition:
- features that capture volatility/liquidity/activity in a compact way are valuable even if they do not predict returns directly.

## Quant methodology (tests)
The analysis pipeline (Python) lives at:
- `research/workspaces/research_1/barcapture_v2_feature_audit/run_audit.py`

For each timeframe (`tf`) and horizon:
1) **Feature QC**:
   - missingness, variance, and percentiles (flags near-constant or sparse features)
2) **Spearman IC**:
   - rank correlation between feature and forward return, robust to nonlinearity
   - BH-FDR (`spearman_q_bh`) to control multiple testing within each (`tf`, `horizon`)
3) **HAC (Newey–West) regression**:
   - \(y \sim \alpha + \beta \cdot z(\text{feature})\) with HAC standard errors (maxlags = horizon)
4) **Stability check**:
   - IC in first half vs second half of the time series (sign consistency)
5) **Monotonicity proxy**:
   - top-vs-bottom decile spread in forward returns (simple portfolio proxy)
6) **Redundancy**:
   - highest correlated feature pairs (to identify deletions/merges)

Outputs:
- `feature_qc.csv`, `ic_summary.csv`, `reg_summary.csv`, `redundancy_top_pairs.csv`, `recommendations.csv`, `REPORT.md`

## Findings (technical)
### 1) Raw OHLC: keep as bar core, not as “alpha feature”
Raw price levels (`*_open/high/low/close`) can appear to have non-trivial IC/t-stats, especially at longer horizons. This is expected in trending/non-stationary series and **does not imply a robust predictive feature**.

**Decision**:
- **Keep raw OHLC in the default output** because it’s the bar’s core makeup and supports downstream reconstruction and interoperability.
- For “feature value” tests, interpret raw OHLC as **context/core data** rather than as a robust stationary predictor.

**Recommended structure**:
- Default: **mid OHLC** (`mid_open/mid_high/mid_low/mid_close`)
- Optional: **bid/ask OHLC** (bid/ask breakdown is useful for microstructure studies but high payload + redundant on many symbols).

### 2) Redundancy is very high in tick-count and quote-move features
From `redundancy_top_pairs.csv`:
- `tick_count` and `update_count` are **perfectly correlated** (they are the same concept in this robot).
- `bid_change_count` ≈ `ask_change_count` (near-identical on this symbol)
- bid vs ask tick direction counts are near-identical
- several `qm_*` counts are near-identical to the tick direction counts

**Recommendation**:
- Keep only **one** of (`tick_count`, `update_count`) as default.
- Keep only **one** of (`bid_change_count`, `ask_change_count`) if payload matters.
- Keep either bid-side or ask-side direction counts, not both, unless your downstream logic explicitly needs both.

### 3) Interval dependence (m1 vs m5 vs h1)
Some features only “show up” at certain bar resolutions:
- **`zero_dmid_count`** is nearly constant at **m1** (very low uniqueness) but shows stronger effects at **m5**.
  - Interpretation: at very short intervals, mid changes almost every tick; zeros become rare and uninformative.

In general:
- Shorter bars (m1) amplify microstructure noise and very small effects; you see many tiny ICs.
- Longer bars (h1) have fewer samples; effects can look larger but need extra validation across symbols/regimes.

### 4) Most effects are small (but some are consistent)
Across m1/m5, the largest absolute ICs (excluding raw price) are still modest. This suggests:
- These features are better viewed as **filters/regime descriptors** or as inputs to **multivariate** models, rather than standalone trading signals.

## Recommendations (actionable)
### Must-keep defaults (diagnostic value; broadly useful)
Keep these on by default because they cheaply summarize regime/liquidity/activity:
- **spread**: `spread_std`, `spread_twap`, `spread_change_count`
- **activity**: `tick_count` *(or `update_count`, but not both)*, `gap_mean_ms`, `gap_max_ms`
- **shape**: `mid_range`, `mid_body`, `clv_mid`

### Optional (enable when needed; scenario-dependent)
Enable these when you specifically study micro-dynamics or short-horizon behavior:
- **quote movement decomposition**: `qm_*`, `sum_pos_dmid`, `sum_neg_dmid`
  - More useful at shorter bars (m1/m5) and when modeling microstructure.
- **path moments**: `sign_change_count`, `max_run_len`, `sum_abs_dmid`, `sum_sq_dmid`
  - Good “chop vs trend” descriptors; may matter more at m5/h1 than at m1.
- **extrema timing**: `t_of_high_sec`, `t_of_low_sec`
  - Useful for “where in the bar did the move happen”; consider normalizing by bar length for cross-interval comparability.

### Modify (keep concept, change representation)
- **Raw price levels as predictors**: treat as **core output** but **do not rely on raw levels as predictive features** without normalization.
  - Prefer already-emitted stationary-ish summaries: `mid_body`, `mid_range`, `clv_mid`.
  - If you need level features for a model, normalize offline (rolling z-score / deviations / returns).
- **Bid/ask OHLC breakdown**:
  - Keep **optional** (enable when bid/ask dynamics are needed; disable by default to reduce payload).
- **Duplicate counters**:
  - Remove one of (`tick_count`, `update_count`) in the capture output.
  - Consider dropping either bid-side or ask-side directional counts if not needed.

### Clear deletes (in the capture output)
These are deletions from the *capture payload* (not from research datasets):
- **`update_count`** (duplicate of `tick_count` in this implementation)
- Any feature found to be **near-constant** for your symbol/universe (QC will show extremely low `unique_frac`)

## Next validation steps (recommended)
To make the keep/optional/delete decisions robust:
1) Repeat the 30d run across **multiple symbols** (FX, indices, commodities) and multiple months.
2) Add **cost-adjusted targets** (spread/fees) and optionally event filters (e.g. exclude illiquid hours).
3) Evaluate **multivariate** models (elastic net / tree) to test whether a feature adds incremental value beyond a small baseline set.

---

## Feature action matrix (per output column)
Actions:
- **KEEP (default)**: always include in default output
- **OPTIONAL**: include only when the scenario needs it
- **MODIFY**: keep concept, but change output representation or downstream usage
- **DELETE**: remove from capture output (usually redundancy)

| Feature | Group | Action | Why |
|---|---|---|---|
| `tf` | Core | KEEP (default) | Identifies interval/file context (required for multi-tf runs). |
| `open_time` | Core | KEEP (default) | Bar alignment/join key. |
| `close_time` | Core | KEEP (default) | Needed for duration-aligned joins and to support partial-bar conventions. |
| `is_partial` | Core | KEEP (default) | Ensures downstream analysis can exclude partial bars safely. |
| `mid_open` | Core: Mid OHLC | KEEP (default) | Core bar definition (mid price). |
| `mid_high` | Core: Mid OHLC | KEEP (default) | Core bar definition (mid price). |
| `mid_low` | Core: Mid OHLC | KEEP (default) | Core bar definition (mid price). |
| `mid_close` | Core: Mid OHLC | KEEP (default) | Core bar definition (mid price). |
| `bid_open` | Optional: Bid/Ask OHLC | OPTIONAL | Bid/ask breakdown is valuable for microstructure, but increases payload and is often redundant with mid + spread. |
| `bid_high` | Optional: Bid/Ask OHLC | OPTIONAL | Same rationale as `bid_open`. |
| `bid_low` | Optional: Bid/Ask OHLC | OPTIONAL | Same rationale as `bid_open`. |
| `bid_close` | Optional: Bid/Ask OHLC | OPTIONAL | Same rationale as `bid_open`. |
| `ask_open` | Optional: Bid/Ask OHLC | OPTIONAL | Bid/ask breakdown is optional by default. |
| `ask_high` | Optional: Bid/Ask OHLC | OPTIONAL | Same rationale as `ask_open`. |
| `ask_low` | Optional: Bid/Ask OHLC | OPTIONAL | Same rationale as `ask_open`. |
| `ask_close` | Optional: Bid/Ask OHLC | OPTIONAL | Same rationale as `ask_open`. |
| `mid_range` | Core: Shape | KEEP (default) | Scale/volatility proxy inside bar; more stationary than price level. |
| `mid_body` | Core: Shape | KEEP (default) | Directional move inside bar; stationary-ish summary. |
| `clv_mid` | Core: Shape | KEEP (default) | Normalized close-location within bar; cheap microstructure/shape signal. |
| `tick_count` | Core: Activity | KEEP (default) | Core activity proxy; strongly diagnostic; used for filtering regimes. |
| `update_count` | Delete | DELETE | Duplicate of `tick_count` in current implementation (perfectly correlated). |
| `bid_up_ticks` | Optional: Bid/Ask counts | OPTIONAL | Often redundant with ask-side and `qm_*`; keep only if modeling bid-side specifically. |
| `bid_down_ticks` | Optional: Bid/Ask counts | OPTIONAL | Same rationale as `bid_up_ticks`. |
| `ask_up_ticks` | Optional: Bid/Ask counts | OPTIONAL | Optional; can also be inferred/approximated from other counts. |
| `ask_down_ticks` | Optional: Bid/Ask counts | OPTIONAL | Optional; can also be inferred/approximated from other counts. |
| `bid_change_count` | Optional: Bid/Ask counts | OPTIONAL | Highly redundant with `ask_change_count` on many symbols; keep one or make optional. |
| `ask_change_count` | Optional: Bid/Ask counts | OPTIONAL | Highly redundant with `bid_change_count`; keep one or make optional. |
| `spread_open` | Core: Spread | KEEP (default) | Spread context for each bar (execution quality proxy). |
| `spread_high` | Optional: Spread extremes | OPTIONAL | Adds payload; can be useful in stress/liquidity diagnostics. |
| `spread_low` | Optional: Spread extremes | OPTIONAL | Adds payload; can be useful in stress/liquidity diagnostics. |
| `spread_close` | Core: Spread | KEEP (default) | Spread at bar end; useful alongside mid close. |
| `spread_mean` | Core: Spread | KEEP (default) | Online average spread; diagnostic. |
| `spread_std` | Core: Spread | KEEP (default) | Spread variability within bar; diagnostic. |
| `spread_change_count` | Core: Spread | KEEP (default) | Spread regime/jumpiness proxy; diagnostic. |
| `spread_twap` | Core: Spread | KEEP (default) | Time-weighted spread average; more meaningful under irregular ticks. |
| `sum_abs_dmid` | Optional: Path moments | OPTIONAL | Path activity proxy; useful for microstructure/regime; modest predictive value. |
| `sum_sq_dmid` | Optional: Path moments | OPTIONAL | Realized variance proxy; useful for volatility/regime; modest predictive value. |
| `zero_dmid_count` | Optional: Path moments | OPTIONAL | Interval-dependent usefulness (near-constant at m1 on some symbols). |
| `sign_change_count` | Optional: Path moments | OPTIONAL | “Chop vs trend” proxy; sometimes useful depending on interval/horizon. |
| `max_run_len` | Optional: Path moments | OPTIONAL | Similar to `sign_change_count`; keep optional due to redundancy/instability. |
| `t_of_high_sec` | Optional: Timing | OPTIONAL | Time-of-extrema can be informative; interval-dependent and not always stable. |
| `t_of_low_sec` | Optional: Timing | OPTIONAL | Same as `t_of_high_sec`. |
| `gap_mean_ms` | Core: Activity | KEEP (default) | Activity/staleness proxy; diagnostic. |
| `gap_max_ms` | Core: Activity | KEEP (default) | Captures worst staleness in bar; diagnostic. |
| `first_update_ms` | Optional: Timing | OPTIONAL | Useful for “bar participation timing”; more niche; keep optional. |
| `last_update_ms` | Optional: Timing | OPTIONAL | Same rationale as `first_update_ms`. |
| `qm_both_up` | Optional: Quote movement | OPTIONAL | Quote-move decomposition is niche; enable when studying micro-dynamics. |
| `qm_both_down` | Optional: Quote movement | OPTIONAL | Same as `qm_both_up`. |
| `qm_bid_only_up` | Optional: Quote movement | OPTIONAL | Same as `qm_both_up`. |
| `qm_bid_only_down` | Optional: Quote movement | OPTIONAL | Same as `qm_both_up`. |
| `qm_ask_only_up` | Optional: Quote movement | OPTIONAL | Same as `qm_both_up`. |
| `qm_ask_only_down` | Optional: Quote movement | OPTIONAL | Same as `qm_both_up`. |
| `sum_pos_dmid` | Optional: Quote movement | OPTIONAL | Directional decomposition of mid path; useful for microstructure studies. |
| `sum_neg_dmid` | Optional: Quote movement | OPTIONAL | Same as `sum_pos_dmid`. |

