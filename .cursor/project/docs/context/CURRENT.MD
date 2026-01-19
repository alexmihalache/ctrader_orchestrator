# LEGACY (read-only): this file predates the track-aware system.
# Canonical index: docs/context/INDEX.md
# Canonical per-track current: docs/context/tracks/<TRK>/CURRENT.md

# CURRENT CONTEXT (source of truth)

## What we are doing
- Run **Simons-style alpha discovery** (null-first, xEV-centric) on existing tick data in `artifacts/results.duckdb`.
- Execute **cycle_006** on `NAS100_SB` ticks: compute opportunities → xEV across horizons/cost layers → nulls → walk-forward → track competition → promote/kill decision.
- Execute **cycle_007** to make gating implementable: remove exit-lookahead, re-score entry-only gating, expand nulls on candidates.

## Latest decision(s)
- Use the existing repo virtual environment `.venv/` for all research runs.
- Use **one tick job per day** (best-quality) and exclude low-tick days when building the 90-day manifest for cycle_006.

## Current hypothesis / plan
- Primary hypotheses (cycle_006): H_B (longer-horizon quoted xEV pockets), H_C (post-stress/recovery conditioning), H_E (gating via avoided-loss), H_A optional (executed-layer only if probe runs exist).
- Run the common pipeline with 3 competing representation tracks: **regime bins**, **continuous conditioning**, **event sequences**.

## Next actions
- [x] Generate `simons_approach/cycle_006/manifests/tick_jobs_cycle_006__NAS100_SB.json`
- [x] Run `simons_approach/cycle_006/run_cycle_006.py` to produce core artifacts (xEV tables, null tests)
- [x] Produce Track A/B/C + gating artifacts (via resume script)
- [x] Write decision artifact (`simons_approach/cycle_006/out/decision.md`)
- [x] Run cycle_007 and write `simons_approach/cycle_007/out/FINAL_REPORT.md` + `out/decision.md`
- [x] Run cycle_008 (past-only spread gates + matched-conditioning nulls) and produce `gating_entry_*` + `null_tests_matched.json`
- [ ] Decide on gating promotion path: pick default gate (abs vs rolling) and integrate as a reusable “tradability gate” module (ALLOW / COOLDOWN / SIZE_DOWN) for downstream strategies

## How to verify
- Activate venv:
  - `source .venv/bin/activate`
- Build manifest:
  - `python simons_approach/cycle_006/build_manifest_cycle_006.py`
- Run cycle:
  - `python simons_approach/cycle_006/run_cycle_006.py`
- Expected outputs:
  - `simons_approach/cycle_006/out/xev_by_fold.csv`
  - `simons_approach/cycle_006/out/null_tests.json`
  - `simons_approach/cycle_006/out/gating_summary.csv`
  - `simons_approach/cycle_007/out/gating_entry_tail.csv`
  - `simons_approach/cycle_007/out/null_tests_expanded.json`
  - `simons_approach/cycle_008/out/gating_entry_tail.csv`
  - `simons_approach/cycle_008/out/gating_entry_stability.csv`
  - `simons_approach/cycle_008/out/null_tests_matched.json`

## Stop criteria
- We stop iterating on cycle_006 once we can make a clear **promote/kill** call using the pre-registered checklist in `simons_approach/cycle_006/out/decision.md`.