# Alpha Research Run Book (Plan + TODO)

This run book is scoped by the rules in `.cursor/rules/alpha_research.mdc` (null-first, xEV-centric, multi-branch + multi-representation, strict promotion/kill).

Data source (given):

- **DuckDB file**: `artifacts/results.duckdb`
- **Ticks table**: `plugin__tickcapture__ticks`
  - schema (from `src/ctrader_orchestrator/plugins/tickcapture.py`):

```text
job_id, ts, bid, ask, spread, raw_line
```

If you’ve run prior Simons-style cycles: this run book intentionally reuses the proven “cycle harness” structure from `simons_approach/cycle_005/run_cycle_005.py` (1s grid, quote-quality stratification, walk-forward folds, cost floor, microstructure-consistent nulls).

---

## Setup (one-time)

- **Python**: project requires `>=3.11` (see `pyproject.toml`).
- **Use the repo virtual environment (recommended)**: there is an existing virtual environment directory at repo root: `.venv/` (already contains the necessary dependencies).

Activate it:

```bash
source <repo_root>/.venv/bin/activate
python -c "import duckdb; print('duckdb ok:', duckdb.__version__)"
```

Fallback (only if the virtual environment is missing/broken): install dependencies into your current environment.

```bash
python -m pip install -e .
```

---

## Research framing (what “done” means)

- **Core metric**: **xEV** = expected value per **opportunity**, computed in DuckDB (NOT strategy PnL summaries).
- **Cost layers**:
  - **mid**: use \(mid=(bid+ask)/2\)
  - **quoted**: enter at ask (long) / bid (short), exit at bid (long) / ask (short)
  - **executed**: only if you run an execution probe strategy and compute xEV from actual fills (see “Option A” below)
- **Horizon ladder** (baseline): `H = {5s, 10s, 30s, 60s, 180s, 300s, 900s, 1800s, 3600s}`  
  (Matches the pre-registered ladder used in `simons_approach/cycle_005/cycle_005_preregistration.md`.)
- **Walk-forward** (baseline): rolling `train=10d, test=5d, step=5d, embargo >= max(lookback, 60s)`
- **Null models (mandatory)**:
  - permutation
  - block/bootstrap
  - time-shift (circular shift per day)
  - timestamp jitter (per day)
- **Promotion budget**: ≤ 3 hypotheses per cycle.

---

## Opportunity skeletons (mandatory “first set”)

These are opportunity generators (not optimized strategies). They map cleanly to what the existing cycle scripts already compute from ticks:

- **mean_reversion_trigger**: sharp move → fade
  - opportunity example: `move_5s_cross` when `abs(ret_5s(mid))` crosses a train-derived threshold band
- **momentum_continuation_trigger**: persistence → follow
  - same opportunity family as above, different direction policy (follow vs fade), possibly conditional
- **volatility_expansion_trigger**: vol spike → conditional outcome / gating
  - opportunity example: `vol_spike` when `rv_short/rv_long` crosses train-derived threshold
- **microstructure_stress_trigger**: spread/tick-rate/staleness stress → “no-trade / size-down” discovery
  - opportunity example: `microstress` stress_on / stress_off transitions

**Decision**: log opportunities even when no trade is taken (store them as a table/view in a cycle DuckDB).

---

## Representation tracks (must compete head-to-head)

Run the same opportunities, horizons, nulls, and walk-forward across:

- **Track A — Regime/state conditioning**
  - coarse bins (quantiles) over a small feature set (trend/vol/spread/tick-rate)
- **Track B — Continuous conditioning**
  - kNN / kernel regression / restrained tree partitions (strict walk-forward only)
- **Track C — Event/sequence structure**
  - event alphabet (e.g., move bucket changes, stress_on/off, vol_spike on/off)
  - short sequences (length 2–3) with support thresholds
  - structure-preserving nulls where applicable

---

## Execution plan (recommended)

### 1) Data audit (fast falsification first)

Goal: verify the tick data is actually usable (fresh quotes, stable spread, enough ticks/day), and quantify the **quoted cost floor**.

Use the orchestrator SQL command (read-only):

```bash
python run_cli.py sql --query "SELECT COUNT(*) AS n FROM plugin__tickcapture__ticks;"
python run_cli.py sql --query "SELECT MIN(ts) AS min_ts, MAX(ts) AS max_ts FROM plugin__tickcapture__ticks;"
python run_cli.py sql --query "SELECT job_id, COUNT(*) AS n, MIN(ts) AS min_ts, MAX(ts) AS max_ts FROM plugin__tickcapture__ticks GROUP BY 1 ORDER BY min_ts LIMIT 50;"
```

**Deliverable**: a short “data sanity” note in your cycle folder stating:

- number of `job_id`s
- approximate trading days covered
- typical spread distribution (at least by percentiles)
- tick density (ticks/sec distribution)

### 2) Create a cycle-local analysis DB + manifest (reproducibility)

Create a dedicated cycle folder and DuckDB output (pattern used by existing cycles):

- **Cycle folder**: `simons_approach/cycle_006/`
  - `config.json` (input db path, symbol, horizons, walk-forward, null settings)
  - `manifests/tick_jobs_cycle_006__<SYMBOL>.json` (list of job_ids/days used)
  - `out/cycle_006.duckdb` (derived tables)
  - `out/report.md` + CSV/JSON artifacts

If you already have 90 tick days ingested, **you don’t need to recapture**—just build the manifest by querying distinct `job_id`s and ordering by `min(ts)`.

**Reuse**:

- `simons_approach/cycle_005/collect_ticks_cycle_005.py` (manifest pattern)
- `simons_approach/cycle_005/run_cycle_005.py` (attach `artifacts/results.duckdb` as `src`, build 1s grid, folds, thresholds, opportunities, xEV tables, nulls)

### 3) Compute xEV (mid + quoted) across horizons + contexts

Implement as derived tables in cycle DuckDB (the `cycle_005` script is a strong template):

- **1s bars**: last quote per second, then full 1s grid + forward-fill
- **Quote quality**:
  - staleness at entry and exit
  - spread percentile buckets within day
  - stratify xEV by `fresh_fresh vs stale_involved` and `spread_ok vs spread_wide`
- **Opportunities**:
  - `move_5s_cross` (threshold crossing, train-derived bands)
  - `vol_spike` (train-derived vol_ratio threshold)
  - `microstress` (stress_on/off based on spread/tick-rate/staleness thresholds)
- **Outcomes**: per opportunity × horizon × cost_layer (mid/quoted)

### 4) Null testing (mandatory, microstructure-consistent)

Run and report at least:

- permutation null
- block/bootstrap null
- time-shift per day
- timestamp jitter per day (e.g., ±30s, ±60s)

**Reuse**: `simons_approach/cycle_005/run_cycle_005.py` already implements time-shift and jitter nulls for a bounded context set.

### 5) Walk-forward validation + perturbation

For each hypothesis/context pocket:

- confirm results are not driven by a single day/fold
- perturb thresholds ±10–20% and verify sign/stability doesn’t collapse

### 6) Branch comparison + decision

You must explicitly compare:

- **Branch A (execution alpha)**: only if executed-layer is available (Option A below)
- **Branch B (longer-horizon conditional alpha)**: look for quoted-layer pockets where costs are diluted
- **Branch C (post-stress/recovery)**: measure xEV conditional on stress_on → cooldown → recovery windows
- **Branch D (interaction alpha)**: combinations of weak signals; check incremental value
- **Branch E (negative alpha / gating)**: conditions where trading is predictably bad; score avoided-loss

**Deliverable**: a “representation comparison report” that answers (required by the rules):

- which track had strongest null-rejected xEV?
- which track had most stable executed-layer xEV (if applicable)?
- which track failed fastest and why?
- do tracks converge on the same structure?
- if disagreement, which representation generalizes best?

---

## Option A (Branch A) — executed-layer xEV (only if you run probe jobs)

Tick-only analysis cannot produce executed-layer results. For executed-layer xEV you must run a minimal “execution probe” strategy and compute xEV from actual fills in the core `trades` table.

**Existing artifacts** suggest this is already available:

- `strategies/xev_probe_v1/` and `artifacts/builds/xev_probe_v1/`

Plan:

- run a small pre-registered set of horizons (e.g. `60s, 180s, 900s, 1800s`)
- run a bounded set of direction policies (fade / follow / hybrid; optionally stress-gated)
- compute executed-layer xEV per opportunity/context/horizon

Promotion requires (strict):

- executed-layer xEV > 0 on test in at least one context pocket
- rejects block/bootstrap and at least one of (time-shift, jitter)
- stable across days (>60% positive test days)
- robust to perturbation
- not an artifact of stale quotes / wide spreads

---

## Option B (Branch E) — gating deliverable (avoided-loss xEV)

Define a baseline policy (“trade all opportunities” under a fixed direction rule), then score gating candidates:

- skip when `stress_on`
- skip until `stress_off/recovery`
- cooldown after stress_on (e.g. 60s/180s)
- quote-quality gate (skip if stale or spread_wide at entry/exit)

Primary score:

- **avoided-loss mean and ES5** vs baseline
- stability across days/folds
- robustness under perturbations
- must not be “never trade” (report retained opportunity fraction curve)

---

## TODO (checkbox list)

### Pre-flight

- [ ] Ensure Python >= 3.11
- [ ] Activate the repo virtual environment (`.venv/`) and verify `duckdb` imports
- [ ] Confirm `artifacts/results.duckdb` exists and contains `plugin__tickcapture__ticks`

### Data audit + manifest

- [ ] Audit tick coverage (job_ids, min/max timestamp, tick counts/day)
- [ ] Build a reproducible manifest: `manifests/tick_jobs_cycle_006__<SYMBOL>.json`
- [ ] Decide instrument(s): primary + optional secondary

### Common harness (all branches/tracks)

- [ ] Build 1s bars + forward-fill + staleness + spread percentiles
- [ ] Implement opportunity logging tables (move / vol / stress transitions)
- [ ] Compute xEV (mid + quoted) across full horizon ladder
- [ ] Stratify by quote quality (fresh vs stale, spread_ok vs spread_wide)

### Nulls + validation

- [ ] Run permutation null
- [ ] Run block/bootstrap null
- [ ] Run time-shift null (per day)
- [ ] Run timestamp jitter null (per day)
- [ ] Walk-forward evaluation + embargo
- [ ] Perturb thresholds ±10–20% and re-evaluate

### Track competition

- [ ] Track A: regime bins
- [ ] Track B: continuous conditioning
- [ ] Track C: event/sequence structure
- [ ] Produce required track comparison report + rank candidates

### Branch outcomes + decision

- [ ] Branch B/C: identify any quoted-layer positive pockets (or kill)
- [ ] Branch E: evaluate gating candidates via avoided-loss
- [ ] (Optional) Branch A: run execution probe + compute executed-layer xEV
- [ ] Decide: Promote (≤3) / Iterate / Kill; update `simons_approach/graveyard.md` for rejects
