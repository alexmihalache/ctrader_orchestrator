# cycle_007 — Plan (entry-only gating + candidate null expansion)

This plan is derived from:
- `simons_approach/cycle_006/out/FINAL_REPORT.md`
- the cycle_006 review notes provided in chat (summary: no promotable directional alpha at quoted costs; gating value exists but currently invalid due to exit-lookahead; promising pockets need implementability + nulls).

---

## 1) Objective (single primary objective)

Deliver a **real-time implementable** gating module by rewriting tradability labels into **entry-only** versions, then re-score:
- avoided-loss mean,
- ES5 improvement,
- retained opportunity fraction,
- day-level stability and fold stability,
and finally re-run microstructure-consistent nulls on a **bounded set of true candidates**.

Cycle_007 is explicitly **not** an executed-layer cycle. If we want execution alpha, that becomes cycle_008 (separate objective).

---

## 2) Constraints (non-negotiable)

- **No lookahead**: any gate intended for production must use only information available at \(t_0\).
  - In particular: no “exit quote quality” in gating predicates.
- **xEV per opportunity** is the metric (mid/quoted; executed only if explicitly run).
- **Multi-track** comparison remains required, but bounded:
  - Track A: regime bins
  - Track B: continuous conditioning (minimal)
  - Track C: sequence diagnostics (minimal)
- **Null models**: time-shift and jitter must be applied to the actual candidate pockets, not only a generic set.
- **Small promotion budget** (≤3); “promote none” is acceptable.

---

## 3) Data scope (fixed)

- DuckDB: `artifacts/results.duckdb`
- Tick table: `plugin__tickcapture__ticks`
- Symbol: `NAS100_SB`
- Manifest: reuse the cycle_006 day selection logic (one job_id per day; min ticks/day), but write a cycle_007 manifest for audit.

---

## 4) Hypotheses to test (cycle_007)

### H_E7 (Entry-only gating viability)
There exists an **entry-only** gating rule that:
- improves **mean quoted xEV** vs baseline (avoided-loss improvement > 0),
- improves **ES5** (tail mean) vs baseline,
- is stable across days (>60% test days improved),
- is stable across walk-forward folds,
- and is robust under threshold perturbations (±10–20%).

### H_B7 (Directional alpha pocket viability under entry-only constraints)
For a pre-selected pocket set (see Section 6), quoted-layer xEV remains \(>0\) on test under:
- entry-only tradability gates,
- and microstructure-consistent nulls (time-shift or jitter) show meaningful separation.

### H_C7 (Microstress pocket viability under entry-only constraints)
Top microstress regime pockets that looked large in cycle_006 remain positive/stable **after removing exit-lookahead**, and survive expanded nulls.

Null remains: H0 = no positive expectancy after realistic costs.

---

## 5) Required code change: entry-only `quote_quality` / `spread_quality`

### Problem in cycle_006
`quote_quality` and `spread_quality` labels used for gating were derived from **entry+exit** conditions (exit staleness/spread). This leaks future information into an entry-time decision.

### Required rewrite in cycle_007
We keep the column names but change semantics to **entry-only** (implementable).

Definitions (for each opportunity row):
- `entry_quote_age_s` := staleness at entry (already available as `staleness_s`)
- `entry_spread_pct` := within-day spread percentile at entry (already available as `spread_pct`)
- `entry_is_fresh` := `entry_quote_age_s <= QFRESH`
- `entry_spread_ok` := `entry_spread_pct <= SPREAD_OK`

Rewrite:
- `quote_quality` := `'fresh_fresh'` if `entry_is_fresh` else `'stale_involved'`
- `spread_quality` := `'spread_ok'` if `entry_spread_ok` else `'spread_wide'`

Diagnostics (not used for gating decisions):
- `exit_quote_age_s` := staleness at exit horizon (`staleness_f_{H}`)
- `exit_spread_pct` := spread percentile at exit horizon (`spread_pct_f_{H}`)
- `exit_quote_quality` := `'fresh'` if `exit_quote_age_s <= QFRESH` else `'stale'`
- `exit_spread_quality` := `'spread_ok'` if `exit_spread_pct <= SPREAD_OK` else `'spread_wide'`

**Rule**: Any gating table used for promotion must depend only on `entry_*` fields.

---

## 6) Candidate sets for expanded nulls (bounded, pre-registered)

### Candidate set A — “best pocket” retest under entry-only constraints
- `move_5s_cross / extreme / follow` at horizons: **1800s, 3600s**
- quoted layer
- gating/filters: entry-only `quote_quality='fresh_fresh'` and `spread_quality='spread_ok'`

### Candidate set B — microstress regime pockets (top-K from TRAIN only)
Select **K=10** pockets using only TRAIN data:
- family: `microstress`
- buckets: `stress_on`, `stress_off`
- direction: long/short
- horizons: **900s, 1800s, 3600s**
- conditioning: Track A bins (persist_bin × rv_bin)
- selection criterion (train only): highest mean quoted xEV with min support `n>=500`

Then evaluate those same pockets on TEST, and run microstructure-consistent nulls for each.

### Candidate set C — sanity controls
Include 1–2 known-bad contexts (train-ranked low xEV) to ensure null machinery behaves sensibly.

Nulls to run on A/B/C:
- time-shift (per day)
- timestamp jitter (±30s, ±60s)

---

## 7) Re-scoring outputs to produce (cycle_007 must write these)

### Core xEV tables (entry-only stratification)
- `out/xev_by_fold.csv` (same shape as cycle_006, but quote/spread quality are entry-only)
- `out/xev_by_regime.csv` (Track A)
- `out/trackB_continuous_kernel.json` (Track B minimal)
- `out/xev_by_seq3_top300_test_60s_quoted.csv` (Track C diagnostic)

### Entry-only gating deliverable tables
Baseline: `move_5s_cross / fade`, quoted layer.

1) **Per-opportunity gating evaluation** (entry-only gates):
- `gating_eval_entry` (in DuckDB): includes baseline pnl and gate flags computed from entry-only fields:
  - `gate_entry_quote_bad`
  - `gate_entry_spread_wide`
  - `gate_entry_stress_on`
  - `gate_entry_combo` (e.g., quote OR spread OR stress)

2) **Fold-level summary**:
- `out/gating_entry_summary.csv`
  - baseline mean, gated mean, avoided-loss improvement, retained fraction per (fold, split, horizon, gate_id)

3) **Day-level stability**:
- `out/gating_entry_stability.csv`
  - fraction of days improved per (split, horizon, gate_id)

4) **Tail risk (ES5) improvement**:
- `out/gating_entry_tail.csv`
  - baseline ES5, gated ES5, ES5 improvement per (split, horizon, gate_id)

### Expanded null outputs (candidate pockets)
- `out/candidate_set.json` (lists candidate pockets selected, with selection criteria)
- `out/null_tests_expanded.json` (time-shift + jitter results for all candidates)

### Final cycle artifacts
- `out/report.md`
- `out/decision.md` (promotion checklist filled)
- `out/FINAL_REPORT.md`

---

## 8) Acceptance criteria (cycle_007)

### Promote gating if:
- entry-only gating shows **positive avoided-loss mean** and **ES5 improvement** on test,
- stability: >60% test days improved,
- robust under threshold perturbation,
- retained fraction is non-trivial (report the trade-off curve if needed).

### Promote directional pocket only if:
- positive quoted xEV on test under entry-only constraints,
- null rejection: block/bootstrap + at least one of (time-shift, jitter),
- stability >60% test days positive,
- robustness under perturbation.

Otherwise: do not promote.

---

## 9) Verification (exact commands)

```bash
source .venv/bin/activate

# Build 90-day manifest (cycle_007)
python simons_approach/cycle_007/build_manifest_cycle_007.py

# Run the full cycle in one go
python simons_approach/cycle_007/run_cycle_007.py
```

Success signal: cycle_007 writes all required `out/*` artifacts above and exits 0.

---

## 10) Stop criteria

Stop after one cycle_007 run when we can make a strict, evidence-based decision:
- **Promote gating**, or
- **Kill tick-only alpha thread** for this feed/opportunity family, or
- **Escalate to execution alpha** (separate cycle) because quoted costs dominate.

