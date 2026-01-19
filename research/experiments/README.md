# Experiments (system of record)

This folder is the **repo-wide system of record** for quant research experiments.

An experiment is an immutable-ish folder containing:
- the plan (what we intended to test),
- sanity outputs (data window validity),
- results (what happened),
- decision (what we do next),
- and reproducibility metadata (how it was run).

Large raw logs should live in `tmp/agent/<TRK>/...` and be referenced from `results.md`.

## Folder naming

- `EXP-YYYYMMDD-NNN` (NNN increments per day)

## Required files (Validation)

- `plan.md`
- `sanity.md`
- `results.md`
- `decision.md`
- `config.json`
- `RUN_METADATA.json`
- `code_ref.txt`

## Recommended files (Exploration)

Same as above, but `plan.md` may be lightweight; `sanity.md` is still required.

