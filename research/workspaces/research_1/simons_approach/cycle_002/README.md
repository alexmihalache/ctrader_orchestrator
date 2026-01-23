# cycle_002 — Expand xEV discovery (multi-scenario ticks + stronger nulls)

Cycle 001 result: **negative quoted-layer xEV across tested skeleton opportunities** on a single NAS100 tick day, with **no null rejection** and a **weak walk-forward** (intraday split only).

Cycle 002 expands the search so that:
- we can actually test stability across **multiple days** (walk-forward),
- we can separate “no-trade zones” (microstructure stress) from “maybe-edges”,
- Track A/B/C compete on a larger sample with **stronger null models**.

All cycle_002 code + outputs live under `simons_approach/cycle_002/`.
Tick capture jobs themselves write to `artifacts/` (engine/plugin runtime artifacts), but all **research artifacts** are written to `simons_approach/cycle_002/out/`.

## Cycle 002 plan (what changes vs cycle_001)

### Data expansion (mandatory)
- Collect **multiple tick days** for `NAS100_SB` using the existing `tickcapture_v0` strategy.
- Use small-but-meaningful windows initially (e.g. 6–12 hours/day) to bound runtime, then scale up.
- Keep a deterministic manifest of scenarios + resulting `job_id`s under this folder.

### Opportunity + evaluation improvements
- Keep the same 4 required skeletons, but:
  - compute thresholds on a **train set across days** (not within-day),
  - add **opportunity density/clustering** metrics (inter-arrival, burstiness),
  - add a **negative-control opportunity stream** (random timestamps) to sanity-check xEV measurement.

### Tracks (A/B/C) improvements
- **Track A (regime/state)**: bins over (vol, spread, tick-rate) and optional trend strength.
- **Track B (continuous)**: replace 1D-only smoothing with a **coarse 2D grid** (feature1×feature2 quantile bins) to detect interactions without discretizing to a single regime label.
- **Track C (sequence)**: expand event alphabet (spread widen, tick-rate collapse, return jump, vol jump) and test sequences of length 2 and 3.

### Null models (stronger)
- permutation null (as before)
- block bootstrap (as before)
- **day-shuffle null**: shuffle outcomes across days but keep within-day structure

### Promotion rules
Promotion budget remains small; in practice, **promotion requires**:
- positive quoted xEV,
- null rejection,
- stability across day-level walk-forward splits,
- robustness to perturbations.

## How to run

### 1) Collect ticks (creates artifacts/ runs + ingests into DuckDB)
Run:

```bash
python3 simons_approach/cycle_002/collect_ticks_cycle_002.py
```

This will:
- create new scenario JSONs under `simons_approach/cycle_002/scenarios/`
- `scenario-add` them into the orchestrator registry
- run `tickcapture_v0` jobs (using cTrader binary path from config)
- ingest `plugin__tickcapture__ticks` into `artifacts/results.duckdb`
- write a manifest under `simons_approach/cycle_002/manifests/`

### 2) Run the analysis

```bash
python3 simons_approach/cycle_002/run_cycle_002.py
```

Outputs land in `simons_approach/cycle_002/out/`.

