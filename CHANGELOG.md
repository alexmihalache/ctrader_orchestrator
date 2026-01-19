# Changelog

All notable changes to this project will be documented in this file.

Format: based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- **Plugin job-specific param overlays** via `StrategyPlugin.prepare_params(...)` to support run-only wiring (e.g. output paths/filenames) without changing `params_id`.
- **Per-job effective params persistence**: `artifacts/jobs/<job_id>/raw/resolved_params.json` written by `run-job` and `run-sweep` (no secrets).
- **Plugin-owned artifact namespace**: strategy-specific runtime outputs can live under `artifacts/plugins/<plugin_id>/...`.
- **Cleanup/linking options** in `clean`:
  - `--prune-orphan-job-registry`: remove `artifacts/registry/jobs/*.json` entries with no matching `artifacts/jobs/<job_id>/`.
  - `--prune-orphan-job-dirs`: remove `artifacts/jobs/<job_id>/` directories that have no matching registry entry.

### Changed

- **Tickcapture plugin output linking**:
  - Now uses job-specific output wiring (via `prepare_params`) so tick files are uniquely tied to a `job_id`.
  - Output path is plugin-owned: `artifacts/plugins/tickcapture/outputs/<strategy_id>/`.
  - Filename suffix includes `job_id` (prevents overwrites across runs).
- **Tickcapture plugin ingest/inspect** now prefers `resolved_params.json` (effective per-job params) rather than relying on persisted ParameterSet fields for output file location.
- **`run-job` / `run-sweep`** now materialize `.cbotset` using the **effective params** (persisted params + plugin overlays), ensuring engine inputs match the job-linked output wiring.

### Fixed

- **Core↔plugin separation leak** where plugin-owned outputs were effectively global and not reliably traceable back to a specific `job_id`.

### Documentation

- **`documentation/ARTIFACTS_AND_DATAFLOW.md`**
  - Documented `artifacts/plugins/<plugin_id>/...`.
  - Documented `resolved_params.json` under job raw outputs.
  - Updated cleanup guidance to reference the `clean` CLI help.
- **`documentation/LIBRARY.md`**
  - Cookbook updated with orphan-pruning clean options.
  - Plugin best practices updated to include plugin-owned artifacts and `prepare_params` + `resolved_params.json` linkage.
- **`documentation/CTRADER_ORCHESTRATOR_LIBRARY_GUIDE.md`**
  - Updated plugin capabilities to include `prepare_params`.
  - Documented `artifacts/plugins/<plugin_id>/...` as the recommended location for plugin outputs.

### Tests

- Updated `tests/test_tickcapture_plugin_ingest.py` to validate tickcapture ingest with:
  - persisted params containing only “research knobs” (no output path wiring)
  - per-job `resolved_params.json` supplying output wiring (FilePath/FileNameSuffix)


