Log method usage and update the repo-wide method registry.

Files:
- Catalog: `research/methods/METHODS.yml`
- Usage log (append-only): `research/methods/USAGE_LOG.ndjson`
- Generated rollup: `research/methods/METHOD_SCORECARD.csv`

Procedure:
1) Ensure method card exists in `research/methods/METHODS.yml`.
   - If new: add as `experimental` by default with problem signals, how-to, failure modes.
   - Avoid reordering/reformatting unrelated method cards; append new cards with minimal diffs to reduce merge conflicts when multiple tracks are active.
2) Append a single JSON line to `research/methods/USAGE_LOG.ndjson` with (minimum):
   - `ts` (UTC ISO string)
   - `experiment_id`
   - `method_id`
   - `why_used`
   - `how_used`
   - `data_scope`
   - `outcome` (result + delta vs baseline + confidence + gates passed)
   - `links` (experiment folder, results.md, log path in tmp/agent)
3) Add the experiment reference to the method card’s `evidence_refs` (if the method’s status/lifecycle is being updated).
4) Regenerate scorecard:
   - `python3 research/methods/build_scorecard.py`

Output:
- The appended NDJSON line.
- The updated `METHODS.yml` section (if changed).
- The command used to regenerate the scorecard + path to the updated CSV.

