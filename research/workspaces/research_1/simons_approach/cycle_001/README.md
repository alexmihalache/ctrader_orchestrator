# cycle_001 — Simons-style xEV discovery (tick data, representation competition)

This cycle is a **research-only** workflow that:

- defines **opportunities** (signal events) on tick-derived 1s bars,
- measures **xEV** across a **horizon spectrum** and **cost layers** (mid, quoted),
- runs three competing discovery tracks:
  - **Track A (regime/state)**: coarse quantile bins,
  - **Track B (continuous)**: 1D kernel regression (no state labels),
  - **Track C (event sequence)**: short event strings as context,
- runs two null models:
  - **permutation** (shuffle outcomes across opportunities),
  - **block bootstrap** (resample contiguous opportunity blocks).

All outputs are written under `simons_approach/cycle_001/out/`.

## Inputs

- Tick data is read from the orchestrator DuckDB: `artifacts/results.duckdb`
  - table: `plugin__tickcapture__ticks`
  - fields used: `ts`, `bid`, `ask`, `spread`

No modifications are made to the orchestrator DB; cycle artifacts are stored in a local research DB under this folder.

## Run

From repo root:

```bash
python3 simons_approach/cycle_001/run_cycle_001.py
```

Configuration lives in `simons_approach/cycle_001/config.json`.

## Outputs

- `out/cycle_001.duckdb`: derived bars/opportunities/outcomes tables
- `out/xev_summary.csv`: xEV by skeleton × bucket × horizon × cost layer
- `out/xev_by_regime.csv`: Track A regime-conditioned xEV slices
- `out/trackB_kernel_curves.json`: Track B kernel-smoothed curves
- `out/null_tests.json`: null distributions + p-values for top contexts
- `out/report.md`: representation-comparison report (cycle deliverable)

