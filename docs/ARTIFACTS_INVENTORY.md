# Artifact inventory (what gets created, where, and why)

This repo produces artifacts in multiple layers (agent workflow, research system-of-record, generated run outputs). This document is a **single index** of where files come from and how to keep them organized without losing detail.

## 1) Canonical “agent workflow” artifacts (durable)

### 1.1 Track system (per-track, durable)

Created/updated by slash commands and enforced by hooks:

- **Track registry (global pointer, shared)**: `docs/context/INDEX.md`
- **Per-track current state**: `docs/context/tracks/<TRK>/CURRENT.md`
- **Per-track checkpoints**: `docs/context/tracks/<TRK>/checkpoints/<CPID>.md`
- **Per-track results summary**: `docs/results/tracks/<TRK>/latest.md`
- **Per-track command rollup** (durable mirror of hook audit): `docs/results/tracks/<TRK>/command_rollup.md`

Templates:
- `docs/context/_templates/TRACK_CURRENT.md`
- `docs/context/_templates/CHECKPOINT.md`
- `docs/results/_templates/TRACK_LATEST.md`

### 1.2 Task envelopes (per-task, per-track, durable)

Created by `/task_begin` / `/task_new`:

- `tasks/tracks/<TRK>/<TASKID>/TASK.md`
- `tasks/tracks/<TRK>/<TASKID>/CONTEXT.md`
- `tasks/tracks/<TRK>/<TASKID>/evidence/links.md` (paths only)

Templates:
- `tasks/_templates/TASK.md`
- `tasks/_templates/CONTEXT.md`
- `tasks/_templates/evidence_links.md`

### 1.3 Decisions log (global, shared, durable)

- `docs/DECISIONS.MD` (append-only; entries tagged `[TRK: <TRK>]`)

## 2) Quant research loop artifacts (system of record)

### 2.1 Experiments (per-experiment, durable)

Created by `/research/experiment_scaffold`:

- `research/experiments/EXP-YYYYMMDD-NNN/`
  - `plan.md`, `sanity.md`, `results.md`, `decision.md`
  - `config.json`, `RUN_METADATA.json`, `code_ref.txt`
  - optional `artifacts/` for small durable outputs

### 2.2 Methods registry (repo-wide, shared, durable)

Updated by `/research/methods_log` and method discovery workflows:

- `research/methods/METHODS.yml` (catalog; evolves)
- `research/methods/USAGE_LOG.ndjson` (**append-only**)
- `research/methods/METHOD_SCORECARD.csv` (generated from usage log)
- generator: `research/methods/build_scorecard.py`

### 2.3 Assumptions (repo-wide, shared, durable)

- `research/ASSUMPTIONS.md` (append-only)

## 3) Generated run outputs (large, generated, usually gitignored)

### 3.1 Workspace artifacts root (per-workspace, large)

Primary generated output root used by the orchestrator CLI:

- `research/workspaces/<workspace>/artifacts/`
  - `builds/`, `jobs/`, `registry/`, `results.duckdb`, etc.

Default (if `--artifacts-root` not provided):
- `research/workspaces/research_1/artifacts/` (see `core/src/ctrader_orchestrator/core/artifacts.py`)

### 3.2 Workspace catalog (generated index)

Created by `research/catalog/rebuild_catalog.py`:

- `research/catalog/INDEX.jsonl` (generated; ignored by git)
- `research/catalog/exports/*.json` (generated; ignored by git)

Source of truth per workspace:
- `research/workspaces/<workspace>/context/EXPORT.json`

## 4) Volatile logs (per-track + per-conversation; not a system of record)

### 4.1 Per-track run logs (volatile, per-track)

Convention used by `/debug_last` and the runbook:

- `tmp/agent/<TRK>/last_cmd.log` (and any other large logs)

### 4.2 Hook audit + stop reports (volatile raw + durable rollups)

Written by hooks (`beforeShellExecution`, `afterFileEdit`, `stop`):

- Raw (volatile, append-only): `tmp/agent/_hooks/commands.jsonl`
- State (volatile): `tmp/agent/_hooks/state.json`
- Reports (volatile): `tmp/agent/_hooks/reports/stop_report_<conv>_<gen>.md`
- Changed files (volatile): `tmp/agent/_hooks/reports/changed_files_<conv>_<gen>.txt`

Durable mirror (per-track):
- `docs/results/tracks/<TRK>/command_rollup.md` (appended by `stop_validate`)

## 5) Known “scatter” sources (and how to interpret them)

### 5.1 Legacy duplicates under `.cursor/project/`

You may see older copies of the track/task system under:
- `.cursor/project/docs/**`
- `.cursor/project/tasks/**`

Treat these as **legacy**. Canonical durable artifacts live under:
- `docs/**`
- `tasks/**`

## 6) Multi-agent / multi-track leakage risks (and minimal mitigations)

### 6.1 Shared files that can cause cross-track confusion

- **`docs/context/INDEX.md`**: has global pointers like `LastTouchedTrack`. If multiple agents/threads operate concurrently, this pointer can flip frequently.\n
  - Impact: any workflow that infers the active TRK from `LastTouchedTrack` can misattribute work.

- **`docs/DECISIONS.MD`**: shared append-only. Low risk if each entry is tagged `[TRK: ...]`.\n

- **`research/methods/METHODS.yml`**: shared and editable; concurrent edits can conflict.\n
  - Mitigation: prefer append-only additions; avoid reordering or “cleanup formatting” changes; always link evidence.\n

- **`research/methods/USAGE_LOG.ndjson`**: append-only; low merge risk if appends are line-based.\n

### 6.2 Minimal operational conventions (no refactor)

- Always make TRK explicit early (open/edit `docs/context/tracks/<TRK>/CURRENT.md` and keep “Pointers” accurate).\n
- For long runs/logging, always write to `tmp/agent/<TRK>/...`.\n
- When adding methods, append new cards at the end of `METHODS.yml` and avoid re-sorting.\n

### 6.3 Optional (small) hardening idea

The shell audit hook currently tries to infer TRK from `docs/context/INDEX.md` (global pointer). For true concurrency safety, a small hook change could record the active TRK per conversation/generation (in `tmp/agent/_hooks/state.json`) and use that instead of `LastTouchedTrack`.\n

This is a small change, but it touches hook code; apply only if you want stronger multi-agent support.

