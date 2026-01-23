TRK: SIMONS_CYCLE_013_REVIEW
Last updated: 2026-01-14

Last run:
- When: 2026-01-14
- Command(s):
  - `python3` (parsed `manual_opt_run*.optres` + `cycle_013/out/*rankings*.json` + `cycle_013/out/cycle_013_2022_breakdown.md`)
- Outcome:
  - Compared **H1 2022 vs H2 2022 manual optimizations** vs **cycle_013 full-year 2022 evaluation** and found the dominant driver is **directional exposure**: manual best passes are **SELL-heavy** while cycle_013 candidates are largely **BUY-only** on 2022-full.

Artifacts (paths only):
- tmp/agent/SIMONS_CYCLE_013_REVIEW/manual_opt_top15_passes.json
- tmp/agent/SIMONS_CYCLE_013_REVIEW/comparison_extract.json
- research/workspaces/research_1/simons_approach/cycle_013/cycle_013_manual_opt_comparison_report.md

Related checkpoint:
- docs/context/tracks/SIMONS_CYCLE_013_REVIEW/checkpoints/SIMONS_CYCLE_013_REVIEW-20260114-001-001.md

---

## Executive comparison (what actually differs)

- **cycle_013 evaluation window**: **2022-01-01 → 2022-12-31** (full year) on `NAS100_SB`, starting balance **10000** (`scenario_cycle_013_2022_full.json`).
- **manual optimisation window**: **2022-06-01 → 2022-12-31** (starts mid-year), starting capital **1000** (`<removed_strategy>_composite_v1 - 14.01 1849.optres`).
- **cycle_013** is an *evaluation* of **8 fixed variants** chosen from `cycle_012 atr_gate_opt` winners (strongly influenced by 2024 performance).
- **manual_opt_run** is an *optimization* (Genetic, criterion **NetProfit**) that explores a **much broader parameter space**.

## Key numbers (headline)

- **cycle_013 best 2022-full variant**: `atrgo__minatr_1p5__tshort_0p55__sb_1p1__ta_1`
  - ROI(2022-full): **+3.13%**
  - Trades(2022-full): **72**
  - DD(2022-full): **25.79%**
- **cycle_013 worst 2022-full family** (multiple variants share this outcome):
  - ROI(2022-full): **-97.72%**
  - Trades(2022-full): **1113**
  - DD(2022-full): **98.36%**

- **manual_opt_run top passes** (same best metrics repeated across multiple passIds; e.g. passId 35):
  - NetProfit: **1204.90** on starting capital 1000 ⇒ ROI ≈ **+120.49%**
  - Trades: **126**
  - ProfitFactor: **1.28**

Evidence extract (machine-readable):
- tmp/agent/SIMONS_CYCLE_013_REVIEW/comparison_extract.json

## Why manual top performers beat cycle_013 variants

### 1) Different test window (manual avoids 2022 Q1)

`cycle_013` explicitly notes that the “2024-full ROI monsters” collapse in **Jan/Mar 2022** and are catastrophic on **2022-full**.
Manual optimisation starts at **2022-06-01**, so it simply **doesn’t pay** the early-2022 left-tail that dominates the year-level result.

### 2) Different objective: optimize NetProfit vs evaluate robustness

- Manual run: Genetic optimization with criterion **NetProfit** (single objective).
- cycle_013: evaluates fixed candidates and ranks by medians across multiple scenarios (month-level + year-level), which is closer to a **robustness filter** than an in-sample optimizer.

This is a classic reason top “optimized” runs outperform “frozen candidates”: they are tuned to *that* window’s reward surface.

### 3) Manual search explores parameter regimes cycle_013 never tests

Example: manual best pass (folder `.../35/parameters.cbotset`) includes a regime that does not exist in `cycle_013`’s 8 variants:
- `MinAtrPts = 1.15` (cycle_013 variants only include 0.75 / 1.0 / 1.25 / 1.5)
- `RequireTrendAlign = False` (cycle_013 variants are `True`)
- different `EntryThreshold` / `EntryThresholdShort` region (e.g. 0.15 / 0.25 vs cycle’s 0.1 / 0.55–0.75)
- materially different `ShortBias` regimes (manual includes 0.7 and 1.4 in top pass examples, vs cycle_013’s 1.1–1.3)

Net effect: manual run found a configuration family that is **not in the candidate set**, so it can outperform even if cycle_013 evaluation is correct.

### 4) Directional exposure: manual top runs show meaningful SELL activity; cycle_013 candidates are often BUY-dominant

`cycle_013_2022_detailed_report.md` calls out that the catastrophic variants are effectively **BUY-only** on 2022-full, which is structurally misaligned with the 2022 NAS100 regime.
Manual run logs show heavy **SELL** market orders for at least some passes, consistent with benefiting from the 2022 bear trend.

## Concrete follow-ups (not executed)

- Re-run the **manual best pass** parameters on:
  - full-year 2022 (start Jan 1), and
  - 2024-full,
  to see whether the improvement is true generalization or mostly window selection.
- Add a small controlled sweep into the orchestrator pipeline that explicitly includes:
  - `RequireTrendAlign ∈ {False, True}`
  - `ShortBias` < 1.0 regimes
  - `MinAtrPts` values around **1.1–1.2**
  so the candidate set actually contains the manual-opt regime.

