Cycle_005 Spec — Comprehensive Head-to-Head: Executed-layer Alpha Retest vs Microstructure Gating Deliverable

Objective (one line):
Run a decisive, evidence-heavy head-to-head comparison between two continuations of the thread:
Option A: build executed-layer xEV and re-test alpha hypotheses under realistic fills;
Option B: reframe outputs into a production-grade “no-trade / size-down” gating system measured by avoided-loss xEV.
Both are evaluated with identical opportunity definitions, horizon grids, nulls, walk-forward, and robustness rules.

Companion docs (added):
- `cycle_005_plan.md` — concrete execution plan
- `cycle_005_preregistration.md` — frozen parameters / criteria (freeze before running)

⸻

0) Pre-registration (freeze this before running)

0.1 Hypotheses

H_A (Alpha viability under execution):
There exists at least one opportunity context where executed-layer xEV(H) > 0 on out-of-sample and rejects a microstructure-consistent null, with stability across days.

H_B (Gating viability):
There exists a stress/recovery gating rule that produces a statistically significant reduction in expected loss (avoided-loss xEV) vs baseline trading, stable across days, robust to threshold perturbations.

0.2 Decisions to make at end of cycle
	•	Promote Option A only if executed-layer clears promotion criteria (Section 10A).
	•	Promote Option B only if avoided-loss scoring clears criteria (Section 10B).
	•	If neither clears: kill the thread entirely for this instrument/opportunity family under current data + platform constraints.

⸻

1) Data and Scoping

1.1 Instruments
	•	Primary: NAS100 (to maintain continuity with cycles 001–004)
	•	Secondary (optional but recommended): US500 (to test whether cost floor differs materially)

1.2 Periods and Walk-forward

Use **90 trading days** if available. If only 10–20 days exist, use them but treat as “falsification only”.
	•	Walk-forward split design (rolling):
	•	Train window: 10 days
	•	Test window: 5 days
	•	Step: 5 days
	•	Embargo: max(lookback used by signals, 60s) at minimum; preferably 5 minutes if feasible
	•	Keep an additional final holdout block (last 5 days) untouched until the end.

1.3 Bar construction
	•	Keep 1-second grid built from ticks with:
	•	forward-filled quotes
	•	staleness metadata retained
	•	quote freshness measures (Section 4)

⸻

2) Common Opportunity Families (shared across Option A and B)

We keep the opportunity families to allow direct comparison, but we formalize them and expand logging.

2.1 Opportunity family: move_5s_cross

Event when absolute mid move over last 5s crosses threshold band.
	•	Input: mid(t), mid(t-5s)
	•	Move = (mid(t) - mid(t-5s)) / mid(t) in bps
	•	Bucket bands (predefined; calibrate with quantiles on train only):
	•	small, medium, high, extreme (e.g., 50/80/95/99 pct)
	•	Direction label variants:
	•	Fade: d = -sign(move)
	•	Follow: d = +sign(move)
	•	Neutral: d = 0 (for gating-only)

Log event with:
	•	timestamp
	•	move_bps
	•	bucket
	•	direction_policy_id (fade/follow/hybrid) (even if not traded)
	•	context vector (Section 3)
	•	quote quality (Section 4)

2.2 Opportunity family: vol_spike

Event when short-term realized vol > baseline vol by ratio threshold.
	•	vol_short = realized vol over last 30s or 60s
	•	vol_long = realized vol over last 10m or 30m
	•	spike = vol_short / vol_long
	•	bucket spike

Direction default: neutral initially.

2.3 Opportunity family: microstress

Event when microstructure deteriorates or recovers:
	•	spread widens beyond percentile threshold
	•	tick-rate collapses below percentile threshold
	•	quote staleness rises beyond threshold
	•	“recovery” event when those normalize

Log both:
	•	stress_on
	•	stress_off / recovery

⸻

3) Context Vector (minimal but complete)

Context must be available at opportunity timestamp and shared by both options.

3.1 Required context features (computed at t0)

Directional structure
	•	trend_strength: ratio of directional movement to total over 1m/5m
	•	return_autocorr proxy: sign persistence over last 30s/60s

Volatility
	•	rv_30s, rv_5m, vol_of_vol proxy (change in rv)

Liquidity / cost state
	•	spread_bps (instant)
	•	spread_percentile (rolling within day)
	•	spread_volatility (rolling)

Participation
	•	tick_rate_10s, tick_rate_60s
	•	volume proxies if available (if not, tick counts)

Stability / transition risk
	•	regime_instability_proxy:
	•	abs(drv_30s) + spread_change_rate + tick_rate_change_rate

Time
	•	time_of_day bucket (session segmentation)

⸻

4) Quote Quality & Tradability Layer (new, mandatory)

This is critical for both options.

For every opportunity and every exit time:
	•	entry_quote_age_s
	•	exit_quote_age_s
	•	entry_is_fresh = entry_quote_age_s <= QFRESH
	•	exit_is_fresh = exit_quote_age_s <= QFRESH
	•	spread_is_normal = spread_percentile <= SPREAD_OK

Where:
	•	QFRESH defaults to 1s (tune as sensitivity)
	•	SPREAD_OK defaults to 80th percentile (tune as sensitivity)

All reporting must be stratified by:
	•	fresh/fresh vs stale-involved
	•	normal spread vs wide spread

This prevents forward-fill artifacts from polluting conclusions.

⸻

5) Outcome Definition and Horizon Grid

5.1 Horizon grid (keep and extend)

Use a log-spaced ladder:

H = {5s, 10s, 30s, 60s, 180s, 300s, 900s, 1800s, 3600s}

Optional extension: 7200s (2h) if data supports.

5.2 Outcome metrics (per opportunity, per horizon)

Compute:
	•	mid PnL (bps)
	•	quoted PnL (bps)
	•	executed PnL (bps) — Option A only, but log placeholders for Option B too
	•	distribution metrics:
	•	mean
	•	median
	•	win-rate (PnL>0)
	•	ES5 (expected shortfall 5%)
	•	fraction of extreme losses (PnL < -X bps)

⸻

6) Cost Layers (A & B share these, but A adds executed)

6.1 Mid layer

As before.

6.2 Quoted layer

As before, but must enforce quote-quality stratification.

6.3 Executed layer (Option A)

Requires a real executed strategy run, not inferred.

⸻

7) Null Models (expanded; microstructure-consistent required)

You must run all four null models across hypotheses:
	1.	Permutation null (sanity, weak)
	2.	Block/bootstrap null (dependence-aware)
	3.	Time-shift null (per day)
Shift the return series/outcomes by random offset within day; preserves microstructure/auto-corr but breaks alignment.
	4.	Timestamp jitter null
Jitter opportunity timestamps ±J seconds (e.g., 30s/60s) with constraints; preserves time-of-day and local conditions.

Null evaluation must produce:
	•	empirical percentile of observed xEV relative to null distribution per (context, horizon)
	•	p-value style summaries (empirical)

⸻

8) Representations (head-to-head across A/B)

All representations must run for both options, with identical configs:

Track A: Regime bins (non-Markov default)
	•	quantile bins on key axes (trend_strength, rv_5m, spread_percentile, tick_rate)
	•	Markov transitions allowed only as diagnostics

Track B: Continuous conditioning
	•	kNN with k in {50, 100, 200}
	•	kernel regression optional
	•	tree partitions allowed only with strict walk-forward + permutation importance sanity checks

Track C: Event sequences
	•	event alphabet built from:
	•	move bucket changes
	•	stress_on/off
	•	vol_spike on/off
	•	sequence lengths 2 and 3
	•	minimum support thresholds pre-registered

⸻

9) Option A — Executed-layer Measurement & Alpha Retest

9.1 Implement “execution probe strategies” (not alpha strategies)

Create minimal cTrader strategies whose only job is to:
	•	listen for opportunity events (as defined)
	•	enter/exit deterministically relative to t0
	•	record actual fills and slippage

Required variants:
	•	Market entry, market exit at t0+H
	•	Limit entry (at bid/ask midpoint offsets), market exit
	•	Market entry, limit exit
	•	(Optional) limit-limit

For each, record:
	•	requested price
	•	filled price
	•	timestamp
	•	slippage vs quote at decision time
	•	partial fills (if possible)
	•	missed fills (if possible)

9.2 Executed xEV computation

Compute executed-layer xEV:
	•	same horizons
	•	same contexts
	•	same stratification by quote quality

9.3 Alpha candidates to test (pre-registered family, not a single rule)

Test a family but keep it bounded:
	•	Fade for high/extreme
	•	Follow for medium (only if context filters say so)
	•	No-trade under stress states (gating interaction)
	•	Direction-neutral for vol_spike (tails)

Crucially: show whether executed-layer changes the conclusion vs quoted.

⸻

10) Option B — Microstructure Gating Deliverable

10.1 Baseline and gating policies

Define baseline policy:
	•	trade all opportunities from move_5s_cross with baseline direction rule (e.g., fade for all non-small)

Define gating candidates (multiple):
	•	no-trade when stress_on
	•	size-down when stress_on
	•	no-trade until stress_off (recovery)
	•	“cooldown” timer after stress_on (e.g., 60s/180s)

Define stress score:
	•	composite of spread_percentile, tick_rate collapse, staleness
	•	allow multiple thresholds

10.2 Avoided-loss scoring (core deliverable)

Primary metric:

AvoidedLoss(H) = E[PnL_{baseline}(H) - PnL_{gated}(H)]
	•	If gating skips trades, PnL for those is 0 (or “not taken”)—report both raw avoided loss and opportunity-cost adjusted versions.

Report:
	•	avoided-loss mean and ES5
	•	fraction of days improved
	•	stability across walk-forward folds
	•	robustness across threshold perturbations

This is a risk product, not alpha.

⸻

11) Comprehensive Head-to-Head Comparison Framework

You must produce a single comparative report with:

11.1 Common summary tables

For each option (A, B), per track (A/B/C), per horizon, report:
	•	opportunity count
	•	xEV_mid, xEV_quoted, xEV_executed (A only)
	•	null percentiles for each null model
	•	stability:
	•	fraction positive days
	•	fold-to-fold variance
	•	quote-quality stratified results:
	•	fresh/fresh vs stale-involved
	•	normal-spread vs wide-spread

11.2 Model selection criteria (same for both)

Rank hypotheses/policies by:

Score = ExecutedOrQuoted_xEV * Stability * NullDistance * IncrementalValue

For Option B, replace xEV with AvoidedLoss.

11.3 Direct comparison questions (must answer)
	1.	Does Option A produce any executed-layer positive xEV pocket that rejects microstructure-consistent nulls?
	2.	If quoted-layer is negative, is executed-layer materially different? Why?
	3.	Does Option B reduce expected loss in a stable way?
	4.	Which representation (regime, continuous, sequence) generalizes best and why?
	5.	Is “quote quality gating” the dominant factor explaining failures/success?
	6.	What is the cost floor curve vs horizon for this feed/instrument?
	7.	What is the minimum gross edge required to beat costs at each horizon?

⸻

12) Promotion / Kill Criteria (explicit)

12A) Promote Option A only if ALL hold:
	•	executed-layer xEV > 0 on test for at least one context-pocket
	•	rejects null under block/bootstrap and at least one microstructure-consistent null (time-shift or jitter)
	•	stability: >60% test days positive in that pocket, and no fold collapse
	•	survives perturbation (threshold ±10–20% doesn’t flip sign)
	•	quote-quality stratification shows effect is not an artifact of stale quotes

If not met: Option A rejected for this thread.

12B) Promote Option B only if ALL hold:
	•	avoided-loss mean > 0 and ES5 improves (less tail loss) vs baseline
	•	stability: >60% test days improved, no fold collapse
	•	robust to threshold perturbation
	•	not trivially achieved by “never trade” (must preserve a minimum fraction of opportunities OR show strong utility under an explicit business constraint)

If not met: Option B rejected.

12C) Kill thread entirely if:
	•	Option A fails promotion AND
	•	Option B fails promotion
	•	OR the required gross edge to beat cost floor is implausible across all tested horizons.

⸻

13) Deliverables (files + artifacts)

Under simons_approach/cycle_005/:
	1.	cycle_005_preregistration.md (frozen before run)
	2.	out/cost_floor_by_horizon.csv (from control_random)
	3.	out/quote_quality_stratification.md (fresh vs stale)
	4.	out/null_tests/ with results for 4 null models
	5.	out/optionA_executed_layer_report.md
	6.	out/optionB_gating_report.md
	7.	out/head_to_head_comparison.md (single decisive doc)
	8.	out/decision.md (promote A/B/kill, with criteria checklist)

⸻

14) Implementation Notes for Orchestrator Integration (practical)
	•	Backtests and executing probe runs must be orchestrator-native:
	•	strategies registered + built via orchestrator CLI
	•	parameter sets materialized via .cbotset
	•	results ingested into DuckDB
	•	Add/extend a plugin to write:
	•	opportunities table (events)
	•	quote quality fields
	•	(Option A) fill logs if trades table isn’t sufficient
	•	All analysis must be reproducible:
	•	SQL queries saved
	•	command lines captured
	•	outputs deterministic given inputs

⸻

Bottom line

Cycle_005 is a decisive fork:
	•	Option A answers: “Is there any tradeable executed-layer alpha here at all?”
	•	Option B answers: “If not, can we productize this into robust risk gating?”

The head-to-head design ensures you don’t keep iterating blindly.