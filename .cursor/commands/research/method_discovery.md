Propose (and optionally ingest) new methods when the current catalog is insufficient.

Policy:
- **User-approved web research only**. The agent must propose queries first and wait for approval.

Inputs (required):
- TRK
- Experiment id (EXP-YYYYMMDD-NNN)
- Problem pattern + trigger (unknown pattern / stalled progress / promising-but-fragile / multiple testing risk)

Procedure:
1) Consult local catalog first:
   - Search `research/methods/METHODS.yml` by tags and `canonical_keywords`.
   - If an existing method fits: stop here; use `/research/methods_log` after applying it.

2) Propose method candidates (no web search yet):
   - 1–3 candidate methods (quant or cross-domain analogs).
   - For each: why it fits + minimal validation test we would run next.
   - Provide 2–5 search queries/keywords per candidate.

3) Ask for approval:
   - Explicitly ask the user: “Approve web research? yes/no”.
   - If no: record the proposed candidates in the experiment plan as next steps and stop.

4) After approval (ingest into registry):
   - Create/update method cards in `research/methods/METHODS.yml`:
     - status: `experimental`
     - include: source note (paper/blog/title/date), what it claims, failure modes, and the minimal next validation test
   - Log usage via `/research/methods_log`:
     - include the experiment links, outcomes (if any yet), and `method_id: just_in_time_literature_search` for the research step itself.
   - Regenerate scorecard: `python3 research/methods/build_scorecard.py`

Output:
- The trigger diagnosis.
- The proposed candidates + queries (pre-approval).
- If approved: the updated `METHODS.yml` sections + appended NDJSON line(s) + scorecard command.

