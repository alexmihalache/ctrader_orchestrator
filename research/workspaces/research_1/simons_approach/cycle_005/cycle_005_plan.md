# cycle_005 — Plan (decisive head-to-head + missing “Simons-level” controls)

This plan operationalizes:
- feedback in `simons_approach/progress_report_001_004_feedback.md`, and
- the spec in `simons_approach/cycle_005/readme.md`.

## 1) Objective (decisive fork)

Run a head-to-head that forces a final decision for this thread on NAS100:

- **Option A (Alpha under real execution)**: add **executed-layer xEV** via a minimal “execution probe” strategy; re-test a tightly pre-registered hypothesis set.
- **Option B (Gating deliverable)**: treat negative-xEV zones as first-class; build a robust **no-trade / size-down** gate scored by **avoided-loss**.

Both options share the **same opportunity definitions, horizons, contexts, walk-forward, and null models**.

**End-of-cycle decision**:
- Promote A only if executed-layer clears criteria.
- Promote B only if avoided-loss clears criteria.
- If neither clears: **kill this thread entirely** (for this instrument/opportunity family under current data/platform constraints).

## 2) What must be fixed vs cycles 001–004 (from feedback)

### 2.1 Add microstructure-consistent nulls (mandatory)
In addition to permutation + block bootstrap:
- **Time-shift (circular shift) null** (per day): shift the entire outcomes/return series by a random offset, preserving autocorrelation and microstructure distribution but breaking alignment to opportunities.
- **Timestamp jitter null**: jitter each opportunity time by ±J seconds within the same day (constraints: stay in-session bounds, preserve time-of-day neighborhood), then recompute outcomes.

Deliverables:
- `out/null_tests_time_shift.json`
- `out/null_tests_jitter.json`
- combined summary table: observed xEV vs null percentiles/p-values.

### 2.2 Quote quality stratification (mandatory)
Forward-fill + 1s grid is acceptable only if we explicitly segment tradability:
- **Entry quote age** (`entry_quote_age_s`) and **exit quote age** (`exit_quote_age_s`)
- **Freshness gate**: `entry_is_fresh` and `exit_is_fresh` where freshness threshold `QFRESH` is pre-registered (default 1s)
- **Spread quality**: `spread_percentile` (within-day) and `spread_is_normal` where `SPREAD_OK` is pre-registered (default 80th pct)

All xEV reporting must be stratified by:
- **fresh/fresh vs stale-involved**
- **normal-spread vs wide-spread**

Deliverables:
- `out/xev_summary__fresh_fresh.csv`
- `out/xev_summary__stale_involved.csv`
- `out/xev_summary__spread_ok.csv`
- `out/xev_summary__spread_wide.csv`

### 2.3 Add “edge budget” / cost-floor math (mandatory)
Compute the **cost floor curve** from `control_random`:
- \(cost\_floor(H) := xEV_{quoted}(control\_random, H)\)

Compute the **best plausible mid edge** from the best mid-layer pockets (same horizons, same opportunity family):
- \(best\_mid\_edge(H) := \max_{context} xEV_{mid}(context, H)\)

Then report a simple feasibility test:
- \(edge\_budget(H) := best\_mid\_edge(H) + cost\_floor(H)\)

Interpretation:
- if `edge_budget(H)` is strongly negative across H, the thread is mathematically dead without execution advantage (limits/timing).

Deliverables:
- `out/cost_floor_by_horizon.csv`
- `out/best_mid_edge_by_horizon.csv`
- `out/edge_budget_by_horizon.csv`

## 3) Data plan (practical, staged)

### Stage 0 (smoke test)
Use the existing 10-day NAS100 tick dataset (cycle_002 manifest) to:
- validate new null models,
- validate quote-quality stratification,
- validate cost-floor/edge-budget reporting.

### Stage 1 (decisive evidence)
Collect **90 trading days** (full-day scenarios) for NAS100:
- NAS100 (continuity)
- optionally US500 (to test whether the cost floor is materially different)

**Efficiency/safety decisions for 90-day tick capture**:
- Run jobs **sequentially** (avoid DuckDB config/locking conflicts).
- Make the collector **resumable** by using deterministic `scenario_id`/`job_id` and writing an incremental manifest after each day.
- After verifying ingestion, **gzip and delete** the raw `.txt` tick file (keep `.txt.gz`) to control disk usage.
- Always verify a minimum tick count post-ingest to catch partial/bad days early.

Note: if only 10–20 days can be collected, treat Stage 1 as **falsification only** and be stricter on promotion.

Deliverable:
- `manifests/tick_jobs_cycle_005_{NAS100,US500}.json`

## 4) Implementation workstreams (what we will build)

### 4.1 Common analysis harness (shared A/B)
Build `simons_approach/cycle_005/run_cycle_005.py` to:
- construct 1s bars (forward-fill) with staleness and spread-percentile,
- compute opportunity events for:
  - `move_5s_cross` (plus buckets),
  - `vol_spike`,
  - `microstress` (stress_on/stress_off),
- compute outcomes across horizon ladder,
- compute xEV tables for:
  - mid, quoted (and executed where available),
  - quote-quality strata,
  - per-day stability,
- compute and export:
  - cost floor curve,
  - best mid edge curve,
  - edge budget curve,
  - all null model results.

### 4.2 Option A — Executed-layer “execution probe” strategy
We already have infrastructure to store trades (`src/ctrader_orchestrator/store/schema.sql` includes `trades`).

Plan:
- Add a minimal cTrader strategy (new `strategies/xev_probe_v1/` or equivalent) that:
  - detects the same opportunity family in-strategy (move_5s_cross, optional microstress),
  - enters deterministically (market order) on trigger,
  - exits deterministically at `t0 + H` (H is a parameter),
  - logs minimal metadata in `context_json` so DuckDB can align trades to contexts.

Run set:
- small set of horizons (pre-registered): e.g. {60s, 180s, 900s, 1800s}
- small set of direction policies:
  - fade-all baseline,
  - hybrid: follow-medium/fade-high-extreme,
  - plus microstress gate variant (skip when stress_on).

Output:
- executed-layer xEV computed from `trades` table:
  - entry/exit prices and times,
  - direction and size,
  - pnl in bps normalized by mid at entry (pre-registered).

### 4.3 Option B — Gating deliverable (avoided-loss)
Define baseline policy: “trade all move_5s_cross opportunities under baseline direction”.

Define gating candidates:
- skip when `stress_on`
- skip until `stress_off` / recovery
- cooldown windows after stress_on (pre-registered set)
- (optional) skip when quote-quality fails (stale/wide)

Score with avoided-loss:
- \(AvoidedLoss(H) = E[PnL_{baseline}(H) - PnL_{gated}(H)]\)
- require not-trivial: enforce a minimum retained opportunity fraction or include an explicit constraint curve (retained% vs avoided-loss).

Deliverables:
- `out/gating_candidates_summary.csv`
- `out/avoided_loss_by_horizon.csv`
- `out/gating_robustness.md`

## 5) Walk-forward design (rolling, pre-registered)

Preferred:
- Train: 10 days
- Test: 5 days
- Step: 5 days
- Embargo: >= max(lookback, 60s), preferably 5 minutes
- Final holdout: last 5 days untouched until the end.

If only 10 days exist:
- maintain 5/5 split; treat as falsification.

## 6) Deliverables (cycle_005 folder)

Under `simons_approach/cycle_005/`:
- `cycle_005_preregistration.md` (frozen parameters + hypotheses + decisions)
- `cycle_005_plan.md` (this file)
- `run_cycle_005.py` (+ `config.json`)
- `out/` with:
  - `cost_floor_by_horizon.csv`
  - `edge_budget_by_horizon.csv`
  - quote-quality stratified xEV tables
  - null tests for 4 null models
  - `optionA_executed_layer_report.md`
  - `optionB_gating_report.md`
  - `head_to_head_comparison.md`
  - `decision.md`

## 6.1 Runbook (concrete steps)

### Step 0 — Use existing 10-day dataset (NAS100) as a correctness baseline
Inputs:
- `artifacts/results.duckdb`
- `simons_approach/cycle_002/manifests/tick_jobs_cycle_002.json`

Actions:
- Implement `simons_approach/cycle_005/run_cycle_005.py` with:
  - cost_floor(H) from `control_random`
  - quote-quality stratification (fresh/stale, spread ok/wide)
  - time-shift null + jitter null

Expected outputs:
- cost floor curve across H (quoted)
- xEV tables stratified by quote quality
- null distributions for time-shift/jitter (in addition to permutation/bootstrap)

### Step 1 — Expand ticks to 90 days (NAS100)
Actions:
- Reuse/adapt `simons_approach/cycle_002/collect_ticks_cycle_002.py` into a `collect_ticks_cycle_005.py` that:
  - registers scenarios for the desired date set
  - runs `tickcapture_v0`
  - writes a manifest JSON under `simons_approach/cycle_005/manifests/`

### Step 2 — Option A (executed-layer) probe runs
Actions:
- Add a minimal strategy `xev_probe_v1` (project-level strategy code) whose job is deterministic entry/exit.
- Run orchestrator jobs for a small parameter grid:
  - horizon H in {60, 180, 900, 1800}
  - direction_policy_id in {fade_all, hybrid_medium_follow, hybrid_medium_follow_with_stress_gate}

Outputs:
- DuckDB `trades` table populated for those jobs
- executed-layer xEV computed in cycle_005 analysis DB and exported.

### Step 3 — Option B (gating) scoring
Actions:
- Compute avoided-loss curves:
  - baseline = trade all opportunities
  - gated = skip under stress/quote-quality/cooldown
- Produce constraint curve: retained_opportunity_fraction vs avoided-loss (so “never trade” can’t win trivially).

### Step 4 — Final decision artifact
Actions:
- Produce `out/decision.md` explicitly checking promotion criteria for Option A and Option B.

## 7) Kill criteria (explicit, enforced)

Kill the thread entirely if:
- no executed-layer pocket clears Option A promotion criteria, AND
- no avoided-loss gate clears Option B promotion criteria, OR
- edge-budget math shows required gross edge is implausible across horizons (given measured cost floors).

