# barcapture_v2 feature audit (quant research)

Goal: evaluate which `barcapture_v2` features are **signal** (predictive or diagnostically useful) vs **noise/low-value**, across multiple bar intervals.

## Inputs required
One or more CSV/CSV.GZ files produced by `barcapture_v2` (ideally with **all features enabled**, i.e. quote movement decomposition enabled).

### How to generate the sample (recommended)
In cTrader, run the `BarCaptureV2` robot with:
- **Enable Quote Movement Decomp (optional)**: `true`
- **Timeframes CSV (optional)**: include multiple intervals, e.g. `s5,m1,m5,h1`
- **File Name Suffix**: something unique like `audit_20260116`
- **Flush Interval Seconds**: `5` (default)
- **Max Buffered Lines**: `5000` (default)
- **Write Partial Bar On Stop**: `false` (so analysis uses only closed bars)

Then copy the output files into:
- `research/workspaces/research_1/barcapture_v2_feature_audit/data/`

Expected columns (core):
- `tf, open_time, close_time, is_partial`
- Bid/Ask/Mid OHLC: `bid_*`, `ask_*`, `mid_*`
- Mid shape: `mid_range, mid_body, clv_mid`
- Counts: `tick_count, bid_up_ticks, bid_down_ticks, ask_up_ticks, ask_down_ticks, bid_change_count, ask_change_count`
- Spread: `spread_*`, `spread_mean, spread_std, spread_change_count, spread_twap`
- Path moments: `sum_abs_dmid, sum_sq_dmid, zero_dmid_count, sign_change_count, max_run_len`
- Timing: `t_of_high_sec, t_of_low_sec`
- Intensity: `update_count, gap_mean_ms, gap_max_ms, first_update_ms, last_update_ms`

Optional appended columns (when enabled in the robot):
- `qm_both_up, qm_both_down, qm_bid_only_up, qm_bid_only_down, qm_ask_only_up, qm_ask_only_down, sum_pos_dmid, sum_neg_dmid`

## How to run
From repo root:

```bash
uv run python research/workspaces/research_1/barcapture_v2_feature_audit/run_audit.py \
  --inputs "research/workspaces/research_1/barcapture_v2_feature_audit/data/*_bars__*__*.csv*" \
  --outdir research/workspaces/research_1/barcapture_v2_feature_audit/out \
  --horizons 1 2 5
```

## Outputs
Written to `out/`:
- `feature_qc.csv`: missingness/variance/outlier diagnostics
- `ic_summary.csv`: Spearman IC vs forward returns by horizon and timeframe
- `reg_summary.csv`: HAC-tstat regression summaries per feature
- `redundancy_top_pairs.csv`: highest correlated feature pairs (redundancy)
- `REPORT.md`: investigation report (technical + plain-language summary + recommendations)

