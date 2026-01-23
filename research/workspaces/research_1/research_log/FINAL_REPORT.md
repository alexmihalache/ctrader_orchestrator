# Final report — TSMOM v1 portfolio (Jan 2024 → Dec 2024)

This document is the end-of-run summary for implementing and evaluating a **time-series momentum (TSMOM)** strategy (`tsmom_v1`) using the repo’s cTrader orchestrator harness.

---

## Scope (what was tested)

- **Period**: 2024-01-02 → 2024-12-31 (full-year)
- **Timeframe**: `d1`
- **Data mode**: tick-based backtests (`--data-mode=Ticks`)
- **Capital allocation**: **£1000 per market** (independent jobs)
- **Markets**:
  - `NAS100_SB`
  - `XAUUSD_SB`
  - `EURUSD_SB`
  - `USDCHF_SB`
  - `USDJPY_SB`
  - `Crude_SB` (case-sensitive symbol name on this cTrader install)
- **Optimization constraint**: **max 5 iterations per market**
  - We implemented this as 5 discrete parameter sets (baseline + 4 variants).

---

## What was built (deliverables)

### Strategy (C#)

- **New strategy project**:
  - `strategies/tsmom_v1/tsmom_v1/tsmom_v1.cs`
  - `strategies/tsmom_v1/tsmom_v1/tsmom_v1.csproj`

**Core logic (high-level):**

- Momentum signal: sign of return over `LookbackBars` bars, with optional dead-zone via `SignalThresholdPct`.
- Risk:
  - Stop-loss distance = ATR-based (`StopAtrMult * ATR`)
  - Position sizing targets `RiskPerTradePct` of balance per trade
  - Optional trailing stop
- Safety controls:
  - Spread filter
  - Volume normalization + caps

### Research + tooling

- Research log directory: `research_log/`
  - `PLAN.md`, `JOURNAL.md`, `RESULTS_2024.md`, `PORTFOLIO_CHART.md`, `TECHNICAL_ISSUES.md`
- Helper tools:
  - `research_log/tools/report_metrics.py`: standardizes metric extraction from each job’s `report.json`
  - `research_log/tools/run_remaining_jobs.sh`: sequential runner that treats each job as an independent unit (resume-capable, retry-once, logs failures)
  - `research_log/tools/portfolio_curve.py`: builds a portfolio curve from cTrader report equity points (dependency-free CSV + SVG)
- Generated portfolio artifacts:
  - `research_log/results/portfolio_curve.csv`
  - `research_log/results/portfolio_curve.svg`

---

## Key issues encountered (and how we fixed them)

### 1) FX sizing blow-up (critical)

**Symptom**: EURUSD opened a massively oversized position (millions of units) and cTrader aborted immediately (“equity dropped to 0”).  
**Root cause**: an incorrect pip-value-per-unit assumption in sizing.

**Fix** (strategy-only, no library architecture changes):

- Updated sizing to use **`Symbol.PipValue` directly** (as per cTrader API docs) and clamp to:
  - `Symbol.VolumeInUnitsMax`
  - optional `MaxVolumeInUnits` cap
- Created a new build artifact for runs after the fix.

**Result**: EURUSD/USDCHF/USDJPY behave plausibly (no immediate equity-zero aborts).

### 2) “Stuck” jobs that were actually interrupted (`exit_code=-2`)

**Symptom**: job directories had `.RUN.START` but no `.RUN.OK` and missing `report.html/report.json`.  
**Root cause**: cTrader was interrupted (SIGINT) / run canceled or timed out; harness reports `exit_code=-2`.

**Fix**:

- The reliable recovery is deterministic:
  - delete `artifacts/jobs/<job_id>` and rerun (same inputs → same job_id)
- The runner script was improved to:
  - resume completed jobs
  - retry once on failure
  - log failures rather than hard-stop

### 3) CRUDE symbol case mismatch (case-sensitive)

**Symptom**: cTrader CLI returned “Unknown symbol name” for `CRUDE_SB`.  
**Root cause**: in this cTrader environment the symbol is **`Crude_SB`** (case-sensitive).

**Fix**:

- Updated scenario file to `symbol: "Crude_SB"` and registered a new `scenario_id`.
- Updated runner script to use the corrected scenario id for CRUDE.

---

## Builds used (important for reproducibility)

- **Fixed-sizing build**: `build_id = 262c7f4ed8e7`
  - Used for: NAS100, EURUSD, USDCHF, USDJPY, CRUDE (Crude_SB)
- **Earlier build**: `build_id = 15017f9f6fe7`
  - Used for: XAUUSD results currently referenced in `research_log/RESULTS_2024.md`
  - Note: XAUUSD was positive under this build; for strict apples-to-apples you may rerun XAUUSD on the fixed-sizing build.

---

## Results snapshot (best-per-market selections)

The current best picks were written into:

- `research_log/RESULTS_2024.md`

And a portfolio curve was produced from these best-job `report.json` equity points:

- `research_log/results/portfolio_curve.csv`
- `research_log/results/portfolio_curve.svg`

### Important caveat: “0 closed trades” runs

Some parameter sets can end the year with **open positions**. In those cases:

- DuckDB `trades` can show **0 closed trades**
- but cTrader `report.json` can still show **ending equity** and **netProfit**

For portfolio charting, we intentionally used cTrader report equity points to avoid relying on closed-trade-only accounting.

---

## What we learned (high signal)

- **Symbol lists are environment-specific and case-sensitive** in cTrader CLI. A preflight “symbol exists” check saves a lot of time.
- **Sizing math is the #1 reliability risk** across instruments. What works on indices/metals can break hard on FX unless you use the platform’s own pip/tick value semantics correctly.
- **A robust runner must be interruption-tolerant**:
  - treat each job as an independent unit
  - resume completed jobs
  - retry transient failures once
  - log and continue
- **Closed-trade PnL alone is not enough** for portfolio aggregation if runs can finish with open exposure; use report equity series or enforce a “flat by end” rule.

---

## What could be improved next (prioritized)

### Strategy improvements (most impactful)

- **Force-flat at end of scenario** (or add a “close positions N bars before end” parameter) so results are less dependent on open PnL.
- **More explicit exits**:
  - time-based exit default (instead of optional)
  - “neutral regime” exit rules that are consistent across markets
- **Per-asset-class risk caps**:
  - default conservative `MaxVolumeInUnits` per market to avoid broker quirks
  - optional “max leverage” guard if your symbol metadata supports it

### Research methodology improvements (reduce overfitting)

- Add **walk-forward validation**:
  - optimize on a subperiod (e.g., 2024 H1) and evaluate on 2024 H2
  - or optimize on 2023 and evaluate on 2024
- Calibrate **commission/spread/slippage** to real conditions per symbol.

### Tooling improvements (reduce manual work)

- Add a simple “results summarizer” that reads `research_log/results/*.json` and auto-populates:
  - `research_log/JOURNAL.md`
  - `research_log/RESULTS_2024.md`
- Add a **symbol preflight** step:
  - run cTrader `symbols` once and cache the list
  - validate scenarios before launching long backtests

---

## Files to look at (quick index)

- **Strategy code**: `strategies/tsmom_v1/tsmom_v1/tsmom_v1.cs`
- **Runner**: `research_log/tools/run_remaining_jobs.sh`
- **Per-job metrics**: `research_log/results/*.json`
- **Portfolio curve**: `research_log/results/portfolio_curve.csv` and `research_log/results/portfolio_curve.svg`
- **Journal**: `research_log/JOURNAL.md`
- **Final picks**: `research_log/RESULTS_2024.md`


