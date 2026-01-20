Scaffold a repo-wide experiment folder and link it from the active track.

Constraints:
- Minimal diffs, no refactors.
- Use existing track system as the “current state” source of truth:
  - `docs/context/tracks/<TRK>/CURRENT.md`
- Large raw logs go to `tmp/agent/<TRK>/...`; experiment folder holds durable, small artifacts.

Procedure:
1) Determine TRK using Track Router.
2) Choose the next experiment id:
   - `EXP-YYYYMMDD-NNN` under `research/experiments/`
   - If the candidate folder already exists (concurrent creation), increment NNN and retry.
3) Create folder:
   - `research/experiments/<EXP_ID>/`
4) Create files (copy from the example experiment if needed):
   - `plan.md`
   - `sanity.md`
   - `results.md`
   - `decision.md`
   - `config.json`
   - `RUN_METADATA.json`
   - `code_ref.txt`
   - `artifacts/` (optional; for small outputs)
5) Update `docs/context/tracks/<TRK>/CURRENT.md`:
   - Add a pointer to the active experiment folder (under “Next actions” or “Pointers”).
6) If this is Validation mode:
   - Ensure `plan.md` includes: null, baselines, OOS plan, costs/execution assumptions, and explicit falsifier.

Output:
- List created files and the updated track `CURRENT.md` section.

