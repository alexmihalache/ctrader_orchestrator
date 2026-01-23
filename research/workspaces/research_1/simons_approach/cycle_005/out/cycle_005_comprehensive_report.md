# cycle_005 — Comprehensive report (decisive head-to-head + “Simons-level” controls)

This report answers what we set out to do in `simons_approach/cycle_005/cycle_005_plan.md` and the pre-registration in `simons_approach/cycle_005/cycle_005_preregistration.md`.

## 1) Objective (decisive fork) — DONE

We ran the head-to-head on NAS100:

- **Option A (Alpha under real execution)**: executed-layer probe runs (`xev_probe_v1`) at pre-registered horizons and direction policies.
- **Option B (Gating deliverable)**: no-trade / size-down gates scored by avoided-loss.

**Final decision**: promote B, do not promote A.
See: `simons_approach/cycle_005/out/decision.md` and `simons_approach/cycle_005/out/head_to_head_comparison.md`.

## 2) What was fixed vs cycles 001–004 — DONE

### 2.1 Microstructure-consistent nulls (mandatory)

Implemented and run:
- **Time-shift (circular shift) null**
- **Timestamp jitter null**

Output: `simons_approach/cycle_005/out/null_tests_microstructure.json`

Key result (summary):
- For the pre-selected contexts (`move_5s_cross` {medium, high}) the observed quoted xEV is **negative** and sits at the **worst extreme vs nulls** (pctl≈1.0), i.e. **no null rejections**.

### 2.2 Quote quality stratification (mandatory)

All xEV reporting is stratified by:
- **quote_quality**: `fresh_fresh` vs `stale_involved`
- **spread_quality**: `spread_ok` vs `spread_wide`

Output: `simons_approach/cycle_005/out/xev_by_fold.csv`

### 2.3 Edge budget / cost-floor math (mandatory)

Outputs:
- `simons_approach/cycle_005/out/cost_floor_by_horizon.csv`
- `simons_approach/cycle_005/out/best_mid_edge_by_horizon.csv`
- `simons_approach/cycle_005/out/edge_budget_by_horizon.csv`

Key result:
- Measured quoted “cost floor” from control is ~**-1.066 bps** per opportunity (flat across horizons in this run’s definition).
- Best mid pockets can be positive; the edge-budget curve is positive in this dataset, meaning “mathematically possible” **if** execution could realize those pockets. Option A shows it does not, under these probe execution regimes.

## 3) Data plan — PARTIALLY DONE

- Stage 1 target in plan: 90 trading days. Tick capture is complete (NAS100 90 trading days) and ingested into the analysis DB `simons_approach/cycle_005/out/cycle_005.duckdb`.

Note: Option A executed-layer probe was run on a **10 trading day** backtest window (for speed + iteration). This was sufficient to get thousands of executed trades for the decisive check; a longer window can be run, but current evidence already fails promotion criteria.

## 4) Implementation workstreams — DONE

### 4.1 Common analysis harness (shared A/B)

Built and run: `simons_approach/cycle_005/run_cycle_005.py` producing `simons_approach/cycle_005/out/cycle_005.duckdb` and the core exports in `out/`:
- xEV by fold with quote-quality stratification: `out/xev_by_fold.csv`
- microstructure-consistent null summaries: `out/null_tests_microstructure.json`
- edge budget components: `out/cost_floor_by_horizon.csv`, `out/best_mid_edge_by_horizon.csv`, `out/edge_budget_by_horizon.csv`

### 4.2 Option A — Executed-layer “execution probe”

Strategy: `strategies/xev_probe_v1/`

Probe mechanics (current):
- detects move over `LookbackSeconds` using tick-time lookup at-or-before `t - LookbackSeconds`
- enters with market order
- exits on the first tick at/after `t0 + HoldSeconds`, with optional spread gate and a max delay

Executed-layer calculation:
- BUY: \(((exit/entry)-1)\times 10000\)
- SELL: \(((entry/exit)-1)\times 10000\)

Outputs:
- trades DB: `simons_approach/cycle_005/out/optionA_probe.duckdb`
- executed-layer summary: `simons_approach/cycle_005/out/optionA_executed_summary.csv`
- report stub: `simons_approach/cycle_005/out/optionA_executed_layer_report.md`

**Option A decisive results** (executed-layer xEV, larger-sample runs):
- Threshold ≈ **q80** (`thr_bps=0.8`): executed-layer xEV ≈ **-0.90 bps/trade** (thousands of trades).
- Threshold ≈ **q95** (`thr_bps=1.6`): executed-layer xEV ≈ **-0.77 to -0.86 bps/trade** (thousands of trades).
- Quote-quality gated variant (entry+exit spread cap): still negative at `thr_bps=1.6` (see `optionA_executed_summary.csv`).

Conclusion: **Option A fails** — executed-layer xEV is negative in the tested regimes and does not meet prereg promotion criteria.

### 4.3 Option B — Gating deliverable (avoided-loss)

Implemented and run: `simons_approach/cycle_005/run_cycle_005_gating.py`

Outputs:
- `simons_approach/cycle_005/out/gating_overall.csv`
- `simons_approach/cycle_005/out/gating_by_fold.csv`
- `simons_approach/cycle_005/out/gating_day_stability.csv`
- `simons_approach/cycle_005/out/optionB_gating_report.md`

Primary result:
- Several gating rules show **positive avoided-loss** with **non-trivial retained fraction** and strong day-level stability.
- Most consistently: `cooldown_180` (and variants) across buckets/horizons.

Conclusion: **Option B passes** prereg-style checks (avoided-loss>0, ES5 improves, stability>60% days improved, retained fraction non-trivial) per the `passes_prereg` table in `out/head_to_head_comparison.md`.

## 5) End-of-cycle decision — DONE

See: `simons_approach/cycle_005/out/decision.md`

- **Option A**: FAIL (executed-layer xEV negative across sufficiently-sampled probe configs).
- **Option B**: PROMOTE (gating deliverable).

Interpretation:
- This research thread does **not** support “alpha under real execution” for this opportunity family on this instrument under tested execution regimes.
- It **does** support a robust “risk-control / gate” deliverable: identify and avoid loss-heavy microstructure conditions (stress/cooldowns/quote-quality).

## 6) Checklist vs plan deliverables

- Microstructure-consistent nulls: ✅ `out/null_tests_microstructure.json`
- Quote-quality stratification: ✅ `out/xev_by_fold.csv`
- Edge budget / cost floor: ✅ `out/cost_floor_by_horizon.csv`, `out/edge_budget_by_horizon.csv`
- Option A executed-layer: ✅ `out/optionA_executed_summary.csv` (fails promotion)
- Option B avoided-loss + stability: ✅ `out/gating_overall.csv`, `out/gating_day_stability.csv` (promote)
- Head-to-head + decision: ✅ `out/head_to_head_comparison.md`, `out/decision.md`


## Appendix A — Artifact index (audit-ready)

| Artifact | What it is | Path | How to reproduce (command) |
|---|---|---|---|
| Main analysis DB | All bars/features/opps/outcomes/xEV tables for cycle_005 | `simons_approach/cycle_005/out/cycle_005.duckdb` | `python3 simons_approach/cycle_005/run_cycle_005.py` |
| Microstructure nulls | Time-shift + jitter null summaries | `simons_approach/cycle_005/out/null_tests_microstructure.json` | `python3 simons_approach/cycle_005/run_cycle_005_nulls_fast.py` |
| Quote-quality xEV | xEV by fold/split with quote-quality and spread-quality strata | `simons_approach/cycle_005/out/xev_by_fold.csv` | `python3 simons_approach/cycle_005/run_cycle_005.py` |
| Cost floor | Quoted xEV of `control_random` per horizon | `simons_approach/cycle_005/out/cost_floor_by_horizon.csv` | `python3 simons_approach/cycle_005/run_cycle_005.py` |
| Best mid edge | Best mid-layer pocket per horizon | `simons_approach/cycle_005/out/best_mid_edge_by_horizon.csv` | `python3 simons_approach/cycle_005/run_cycle_005.py` |
| Edge budget | `best_mid_edge + cost_floor` | `simons_approach/cycle_005/out/edge_budget_by_horizon.csv` | `python3 simons_approach/cycle_005/run_cycle_005.py` |
| Option B gating outputs | avoided-loss, ES5, retained fraction (overall + per-fold + day-stability) | `simons_approach/cycle_005/out/gating_overall.csv`, `.../gating_by_fold.csv`, `.../gating_day_stability.csv` | `python3 simons_approach/cycle_005/run_cycle_005_gating.py` |
| Option B report | Short description of gating artifacts | `simons_approach/cycle_005/out/optionB_gating_report.md` | `python3 simons_approach/cycle_005/run_cycle_005_gating.py` |
| Option A probe DB | Executed trades for probe runs | `simons_approach/cycle_005/out/optionA_probe.duckdb` | `python3 run_cli.py --db-path simons_approach/cycle_005/out/optionA_probe.duckdb run-job ...` |
| Option A executed summary | Executed-layer xEV summary per params | `simons_approach/cycle_005/out/optionA_executed_summary.csv` | `OPTIONA_SCENARIO_ID=<scenario_id> python3 simons_approach/cycle_005/run_cycle_005_optionA_executed.py` |
| Head-to-head | Consolidated A vs B table with pass/fail | `simons_approach/cycle_005/out/head_to_head_comparison.md` | `python3 simons_approach/cycle_005/finalize_cycle_005.py` |
| Decision | Final promote/kill call | `simons_approach/cycle_005/out/decision.md` | `python3 simons_approach/cycle_005/finalize_cycle_005.py` |

## Appendix B — Key rows (copy/paste)

### B.1 Option A (executed-layer) — decisive rows

Source: `simons_approach/cycle_005/out/optionA_executed_summary.csv`

Key rows (large-sample, q95-ish threshold):
- `thr_bps=1.6`, `hold_s=60`: xEV_executed ≈ -0.77 to -0.81 bps/trade, n≈3310
- `thr_bps=1.6`, `hold_s=180`: xEV_executed ≈ -0.81 to -0.86 bps/trade, n≈1694

Interpretation: even with (a) larger thresholds, (b) quote-quality gating at entry/exit, and (c) exit-on-tick, executed-layer xEV remains negative.

### B.2 Option B (gating) — “best gates” that pass prereg checks

Source: `simons_approach/cycle_005/out/head_to_head_comparison.md` (table “passes_prereg”)

Representative passing gates:
- **`cooldown_180`** is the dominant winner across `medium/high/extreme` and across many horizons, with:
  - avoided_loss_mean_bps > 0
  - ES5 improves
  - day-level stability often >= 0.60
  - retained_frac non-trivial

### B.3 Microstructure-consistent nulls — sanity check row pattern

Source: `simons_approach/cycle_005/out/null_tests_microstructure.json`

Pattern:
- `move_5s_cross` buckets `{medium, high}` show `observed_xev_bps < 0` with `pctl ≈ 1.0` under jitter/time-shift (worst-tail vs nulls), i.e. **no null rejections**.

### B.4 Cost floor / edge budget — headline numbers

Source: `simons_approach/cycle_005/out/cost_floor_by_horizon.csv`, `.../edge_budget_by_horizon.csv`

Headline:
- `cost_floor_bps ≈ -1.0658` per opportunity (quoted control), flat across horizons in this run.
- `edge_budget_bps` is positive (mathematically possible in mid-layer pockets), but Option A shows realized executed-layer is still negative under tested regimes.
