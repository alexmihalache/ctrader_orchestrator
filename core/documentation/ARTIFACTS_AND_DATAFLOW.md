# Artifacts + dataflow (audit + how it all fits together)

This repo writes all runtime outputs under an **artifacts root** directory (it is expected to grow over time).

- **Default artifacts root**: `research/workspaces/research_1/artifacts/` (see `core/src/ctrader_orchestrator/core/artifacts.py`)
- **Override per command**: pass `--artifacts-root <path>`

In this document, paths are written as `<ARTIFACTS_ROOT>/...` to emphasize that they are relative to the configured artifacts root.

This document explains:
- what each folder means
- why you saw duplication
- what is canonical vs optional compatibility output
- how Strategy/Build/Params/Scenario/Job link together

---

## Canonical vs compatibility outputs (important)

### Canonical locations (this implementation)

These are the canonical sources of truth for this harness:

- `<ARTIFACTS_ROOT>/registry/`
  - JSON registry for Strategy/Build/Params/Scenario/Job metadata
- `<ARTIFACTS_ROOT>/builds/<strategy_id>/<build_id>/<artifact>.algo`
  - build artifacts used for runs (immutable per `build_id`)
- `<ARTIFACTS_ROOT>/materialized_cbotsets/<strategy_id>/<build_id>/<params_id>.cbotset`
  - **canonical** `.cbotset` cache (engine-required artifact)
- `<ARTIFACTS_ROOT>/jobs/<job_id>/raw/`
  - per-job engine outputs (`report.html`, `report.json`, logs, `.RUN.OK`)
- `<ARTIFACTS_ROOT>/results.duckdb`
  - normalized results store:
    - core tables: `runs`, `daily_metrics`, `trades`
    - plugin tables: `plugin__<plugin_id>__...`
- `<ARTIFACTS_ROOT>/plugins/<plugin_id>/...`
  - plugin-owned, strategy-specific runtime outputs (optional)
  - example: `<ARTIFACTS_ROOT>/plugins/tickcapture/outputs/<strategy_id>/...`

### Compatibility locations (legacy harness interop)

These exist only to interoperate with older harness workflows that expect a flat directory of `.cbotset` files:

- `<ARTIFACTS_ROOT>/cbot_root_*/*.cbotset`

**Important**: these are now treated as a **mirror**, not a separate store:
- the harness writes `.cbotset` once to `<ARTIFACTS_ROOT>/materialized_cbotsets/...`
- then creates a **symlink** under `CBOT_ROOT` if requested (or copies if symlinks aren’t possible)

This removes “double-write” duplication.

---

## Why you saw duplication (audit)

You observed that a `.cbotset` existed in both:
- `<ARTIFACTS_ROOT>/materialized_cbotsets/...`
- `<ARTIFACTS_ROOT>/cbot_root_*/*.cbotset`

That happened because earlier code paths wrote `.cbotset` twice when `CBOT_ROOT` was supplied.
This has been corrected: `CBOT_ROOT` is now a mirror.

You also saw build outputs under strategy folders (`bin/`, `obj/`).
Those are normal `.NET` build outputs and are not used by the harness for runs.
The harness copies the `.algo` into `artifacts/builds/...` and uses that path for backtests.
The harness copies the `.algo` into `<ARTIFACTS_ROOT>/builds/...` and uses that path for backtests.

---

## Terminology + linking

### Strategy
- What: the source code folder for a cBot
- Registry: `<ARTIFACTS_ROOT>/registry/strategies/<strategy_id>.json`

### Build
- What: an immutable compiled artifact for a particular source revision/config
- Registry: `<ARTIFACTS_ROOT>/registry/builds/<build_id>.json`
- Artifact: `<ARTIFACTS_ROOT>/builds/<strategy_id>/<build_id>/*.algo`

### ParameterSet (`params_id`)
- What: JSON parameters (engine-agnostic)
- Registry: `<ARTIFACTS_ROOT>/registry/params/<params_id>.json`

### Scenario (`scenario_id`)
- What: symbol/period/start/end/balance/commission/profile
- Registry: `<ARTIFACTS_ROOT>/registry/scenarios/<scenario_id>.json`

### Job (`job_id`)
- What: one execution = (build_id, params_id, scenario_id)
- Registry: `<ARTIFACTS_ROOT>/registry/jobs/<job_id>.json`
- Outputs: `<ARTIFACTS_ROOT>/jobs/<job_id>/raw/`
  - `resolved_params.json`: the **effective params used for this run** (persisted params + job-specific plugin overlays; no secrets)

### `.cbotset`
- What: engine-required artifact (cTrader CLI requires it)
- Canonical cache: `<ARTIFACTS_ROOT>/materialized_cbotsets/<strategy_id>/<build_id>/<params_id>.cbotset`
- Optional mirror: `CBOT_ROOT/<params_id>.cbotset`

---

## What should be cleaned up

Recommended cleanup options:

- Remove `.NET` build outputs from strategy folders:
  - `strategies/**/bin/` and `strategies/**/obj/` (if you use a root `strategies/` layout)
  - `research/shared/strategies/**/bin/` and `research/shared/strategies/**/obj/` (this repo’s default layout)
  (safe; they can always be rebuilt)

- Remove incomplete job directories created by aborted runs:
  - `<ARTIFACTS_ROOT>/jobs/<job_id>/raw/` missing `report.html` and missing `.RUN.OK`

- Optionally remove `<ARTIFACTS_ROOT>/cbot_root_*` mirrors (they can be re-created on demand).

Use the `clean` CLI command to do this safely and deterministically:

```bash
python run_cli.py clean --help
```


