# Progress Report (Cycles 001–004) — Simons-style xEV Discovery Thread

Audience: Senior Research Lead  
Date: 2026-01-06  
Repo: `ctrader_orchestrator` (research outputs scoped to `simons_approach/`)

## Executive summary

Across **4 cycles** we implemented a Simons-style, **null-first** discovery loop using the orchestrator + DuckDB, with:
- explicit **opportunity logging** (event timestamps precede outcomes),
- **xEV** measured per opportunity across a **horizon spectrum**,
- multiple **cost layers** (mid, quoted; executed unavailable in tickcapture),
- competing **representations** (regime bins, continuous conditioning, event sequences),
- **null models** (permutation + block/bootstrap),
- and **walk-forward** (progressed from weak intraday split to 5-day train / 5-day test over 10 days).

**Result**: For this thread’s opportunity family (5s move threshold crossings + related microstructure/vol triggers on NAS100 tick days), we observed:
- **Quoted-layer xEV is consistently negative** across cycles and contexts.
- **No null tests reject** (across cycles, including larger samples in cycle_002+).
- “Improvements” from follow-up ideas are either **small and horizon-fragile** (help at ~60–180s but harm at 900s+), or achieved by **no-trade** (zero spread paid), not by positive expectancy.

**Recommendation**: **Kill this thread as an “alpha discovery” line** in its current form (opportunity family + quoted-cost evaluation).  
**Continue only as a different objective**: (A) build an executed-layer measurement capability and re-run, or (B) reframe the output as **risk gating / no-trade zones** (microstructure stress) rather than alpha.

## Scope and what was built

### Data & infrastructure used
- Tick source: orchestrator DuckDB `artifacts/results.duckdb`, table `plugin__tickcapture__ticks`.
- Research DBs and artifacts: stored under each cycle’s `simons_approach/cycle_00x/out/`.
- Bars: **1-second** grid built from ticks with forward-filled quotes; cycle_002+ included staleness tracking and horizon-aligned outcomes.

### xEV measurement (consistent throughout)
For each opportunity \(i\) at timestamp \(t_i\), horizon \(H\), and direction \(d_i \in \{-1,0,+1\}\):
- **mid layer**: \( \mathrm{pnl}_{i,H}^{mid} = d_i \cdot (mid_{t_i+H}/mid_{t_i} - 1)\cdot 10^4 \)
- **quoted layer**:
  - long: enter at ask\(_{t_i}\), exit at bid\(_{t_i+H}\)
  - short: enter at bid\(_{t_i}\), exit at ask\(_{t_i+H}\)
  - expressed in bps, normalized by entry mid.

Then \(xEV(H, context) = \mathbb{E}[\mathrm{pnl}_{i,H} \mid context]\) estimated as the sample mean across opportunities.

### Validation implemented
- **Null models**: permutation (shuffle outcomes), block/bootstrap (resample contiguous opportunity blocks).
- **Walk-forward**:
  - cycle_001: intraday split (weak).
  - cycle_002+: **5-day train / 5-day test** across 10 tick days.
- **Controls**: cycle_002+ added `control_random` (direction-symmetric random timestamps) to sanity-check cost drag.

## What we did and what happened (by cycle)

### cycle_001 — Baseline pipeline + representation competition (1 day)
Location: `simons_approach/cycle_001/`

**Design**
- 1 NAS100 tick day (`job_id=58095f1167912c56`), 1s bars.
- Horizons: 5,10,30,60,180,300,900 seconds.
- Skeleton opportunities:
  - mean reversion trigger (5s move threshold; fade),
  - momentum continuation (30s persistence; follow),
  - volatility expansion (vol spike),
  - microstructure stress (spread widen / tick-rate collapse).
- Tracks A/B/C: regime bins, continuous kernel, event sequences.

**Results**
- Quoted-layer xEV was **negative** for the most salient contexts (e.g., mean-reversion medium/high were negative at longer horizons).
- **No null rejections** (permutation or block bootstrap).
- Momentum opportunities were effectively absent (0 logged in that day’s conditions).

**Conclusion**
Baseline framework worked; evidence consistent with null + spread drag. Needed more days + stronger stability tests.

### cycle_002 — Scale to 10 days + walk-forward + control stream
Location: `simons_approach/cycle_002/`

**Design upgrades**
- **10 tick job_ids** total; **5 train** + **5 test** (day-level split).
- Horizons: 5,10,30,60,180,300,900,1800,3600 seconds.
- Added:
  - full 1s grid with forward-filled quotes,
  - day-level stability summaries,
  - `control_random` negative control on test,
  - regime “pocket search” (Track A) for conditional pockets.

**Key sanity check (negative control)**
- `control_random` @60s quoted (test): **xEV ≈ -1.134 bps** (n≈6524).  
Interpretation: this is consistent with “paying spread costs” at these horizons even under direction symmetry.

**Results**
- Across tested skeletons/contexts: quoted xEV remained **negative**; no robust positive pockets survived stability + null checks.
- **No null rejections** in `out/null_tests.json`.
- Momentum continuation remained unsupported (opportunity count too low; reported as n=2 in cycle_002 report).

**Conclusion**
With multi-day data and a control stream, the evidence strengthened: we are not seeing a cost-surviving edge for this opportunity family.

### cycle_003 — Pre-registered “medium continuation” hypothesis test
Location: `simons_approach/cycle_003/`

**Motivation (from cycle_002 decomposition)**
- At “medium move” timestamps, simple long mid returns looked drift-like over longer horizons, suggesting “fade” might be directionally mis-specified for medium moves.

**Hypothesis**
- medium bucket: **follow**; high/extreme: **fade** (hybrid).

**Results (test, quoted, medium bucket; from `cycle_003/outcome_and_plan.md`)**
- Small improvements at 60/180/900 seconds (e.g. +0.051 bps @60s; +0.156 bps @180s; +0.065 bps @900s),
- but **large degradation** at 1800/3600 seconds (e.g. -0.468 bps @1800s; -0.904 bps @3600s).
- **No null rejection** for the variant under permutation or block bootstrap.

**Conclusion**
The “medium follow” mechanism is **horizon-fragile** and does not produce a stable quoted-layer edge.

### cycle_004 — “Do all 3” follow-ups in one comparison run
Location: `simons_approach/cycle_004/`

We implemented three follow-ups simultaneously and compared them:
- **Two-horizon policy**: `medium_follow_short_only` (follow ≤900s; no-trade >900s)
- **One-axis conditioning**: `medium_follow_if_trend_high` (follow only when trend regime is high)
- **Delta vs control**: compare to direction-symmetric `control_random`

**Headline results (test, medium bucket, quoted; from `cycle_004/out/report.md`)**
- No policy achieved positive quoted xEV; **no null tests reject**.
- `medium_follow_all` helped at ~60–180s vs baseline but **worsened sharply** at 900s+.
- `medium_follow_short_only` “improves” at long horizons by being **no-trade** (xEV=0 by construction), i.e., avoided spread, not alpha.

**Conclusion**
All three variants fail the promotion criteria; the most useful output is diagnostic: medium-follow is actively harmful at longer horizons for this dataset/execution regime.

## Synthesis: what the evidence is telling us

1) **This opportunity family does not beat the quoted-cost baseline.**  
Across cycles and across multiple representations, quoted-layer xEV stays negative and does not reject null.

2) **Spread drag is real and measurable in our own control stream.**  
The `control_random` stream is consistently around \(-1.13\) bps at 60s quoted in cycle_002, providing a concrete “cost floor” for frequent trading on this feed/broker regime.

3) **Direction tweaks do not rescue the thesis; they introduce horizon instability.**  
Cycle_003/004 showed that “medium continuation” can look better at some horizons and materially worse later—classic horizon-dependent behavior that fails stability requirements.

4) **We cannot claim “executed-layer positivity” because we do not have executed fills.**  
This blocks promotion by design. Even if mid-layer hinted at something, the decision rule requires cost survival in a realistic layer; quoted is our best available proxy right now.

## Recommendation: kill as alpha thread; pivot the objective

### Decision
**Kill this research thread as an alpha discovery line** in its current form (NAS100 tickcapture, frequent opportunities, quoted-cost evaluation). We have repeated failures against the explicit success criteria:
- **No null rejection** across cycles (including 10-day walk-forward).
- **Negative quoted-layer xEV** across opportunities/contexts and across representations.
- **Horizon instability** for the most promising directional tweak (medium-follow).
- **No executed-layer evidence** (a hard block on promotion).

### What “kill” means operationally
Stop spending iteration budget on:
- more direction rules on the same 5s threshold-crossing opportunity family, and
- more regime bucketing / sequence conditioning on the same triggers,
until we materially change either the **execution realism** (executed-layer) or the **opportunity definition**.

## Evidence-backed options from here (continue vs pivot)

### Option A — Continue, but only if we add executed-layer measurement (recommended if we keep any budget here)
**Rationale (evidence-based)**: quoted-layer is already negative; without executed fills we cannot promote anything anyway. If the goal is genuine alpha, we need to measure what survives realistic execution.

What this would look like:
- Run a minimal executing strategy (via orchestrator) that:
  - enters/exits at deterministic times relative to the opportunity timestamp,
  - logs fills and realized slippage (or uses the orchestrator’s `trades` table if available),
  - allows computing **executed-layer xEV** aligned to opportunity timestamps.
- Re-run only a small set of hypotheses with pre-registered rules:
  - baseline fade for high/extreme,
  - a single candidate for medium (or no-trade),
  - and microstructure stress as gating (below).

Success criteria to continue past one more cycle:
- executed-layer xEV > 0 on test,
- rejects null under block bootstrap,
- stable across test days (high frac_pos_days), and
- remains positive under modest perturbations.

If those do not hold, kill the line entirely.

### Option B — Continue, but reframe as “risk gating / no-trade zones” (recommended if the business value is risk reduction)
**Rationale (evidence-based)**: cycles repeatedly show negative xEV around microstructure-related triggers; that is a **valuable output** per the starting brief (Skeleton 4 explicitly expects no-trade discoveries).

What this would look like:
- Define microstructure “stress” and “recovery” as opportunities.
- Quantify **expected loss** (negative xEV) as a function of horizon + context.
- Treat the deliverable as a gating rule: “when stress state = X, do not trade / size down.”

How to score it:
- avoided-loss xEV (delta in expected loss vs baseline trading),
- stability across days, and
- robustness to threshold perturbations.

This does not require a positive alpha signal; it requires reliable identification of **bad trading conditions**.

### Option C — Kill this thread and pivot to a different opportunity family / market regime (recommended if the goal is alpha)
**Rationale (evidence-based)**: the current opportunity family + instrument/feed has not produced a cost-surviving edge after 10 days and multiple representation tracks.

Evidence-backed pivot directions (tests, not narratives):
- **Longer-horizon opportunities** (minutes→hours) where spread is a smaller fraction of expected move:
  - define opportunities on 1m or 5m bars (still via orchestrator pipeline),
  - run the same xEV + null + walk-forward harness,
  - keep strict pre-registration and avoid parameter tuning.
- **Instrument shift** aligned to the original example manifest (e.g., `US500`):
  - repeat the framework on an index with different microstructure characteristics,
  - compare control_random quoted xEV (spread drag baseline) across instruments.
- **Volatility expansion as a gating/conditional family**:
  - treat vol-expansion as direction-neutral “opportunity” and measure asymmetry/tails,
  - evaluate whether it creates pockets where any directional signal survives costs.

## Risks / limitations to call out explicitly
- Executed-layer xEV is missing in tickcapture-only runs; any “edge” is non-promotable by design.
- Overlapping horizons and clustered opportunities mean naive significance is overstated; block/bootstrap is required (and used).
- 10 days is enough to falsify many weak hypotheses quickly, but not enough to certify small edges; hence the emphasis on **null rejection + stability** over PnL narratives.

## Recommendation summary (one line)
**Kill as alpha discovery for this opportunity family; pivot to either (A) executed-layer measurement + a narrow retest, or (B) formalize microstructure gating as a risk-reduction deliverable; otherwise redirect budget to a new opportunity family/instrument where spread drag is demonstrably smaller relative to horizon.**

