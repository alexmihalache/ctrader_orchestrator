Switch between Exploration and Validation modes for a research mission.

Principle:
- Exploration: fast iteration, minimal hard gates.
- Validation: any “this works” claim must pass strict gates and have a plan + evidence.

Procedure:
1) Determine TRK using Track Router.
2) Update `docs/context/tracks/<TRK>/CURRENT.md`:
   - Set the current mode explicitly: `Mode: Exploration` or `Mode: Validation`.
   - Add/refresh “Non-negotiables” for the chosen mode.
3) If switching to Validation:
   - Ensure an experiment folder exists and has `plan.md` populated with:
     - Null hypothesis (explicit)
     - Baselines (do-nothing + naive + strong baseline if available)
     - OOS/walk-forward plan
     - Costs/execution realism assumptions + sensitivity range
     - Robustness plan (at least two robustness checks)
     - Tail/concentration reporting requirements
     - Confound checks (at least one planned mitigation)
   - Consider enabling strict workflow gate for this phase:
     - Create `.cursor/workflow_gate.strict.enabled` (optional)
4) If switching back to Exploration:
   - Keep Data Window Validity Gate mandatory and keep a minimal experiment log (sanity + snapshot).

Output:
- The updated `CURRENT.md` snippet and the active experiment pointer.

