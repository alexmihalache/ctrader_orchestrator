PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: CONTEXT_SYSTEM
TASKID: CONTEXT_SYSTEM-20260114-001-context-system-review-fixes
SCID: 20260114-001
CPID-BASE: CONTEXT_SYSTEM-20260114-001-001

# Task objective
Turn the review findings into a mechanical plan for upgrading the context system.

# Relevant state (only what this task needs)
- Review reports track isolation failure (multiple TRK content in one track CURRENT).
- Review reports artifacts living under `.cursor/project/...` instead of repo-root `{docs,tasks,tmp/agent}`.
- SCID format drift exists (e.g. `CYCLE_012`), reducing mechanical consistency.
- Results semantics are ambiguous (`latest.md` contains narrative in some tracks).
- Hook reports are noisy without a rollup.
- Background jobs (`&`) lack a monitoring contract.

# Inputs
- `.cursor/project/docs/context/INDEX.md`
- `.cursor/project/docs/context/tracks/*/CURRENT.md` + checkpoints
- `.cursor/project/docs/results/tracks/*/latest.md`
- `.cursor/hooks/*.py`
- `.cursor/project/tmp/agent/_hooks/reports/*` and `_hooks/state.json`

# Outputs expected
- Plan written in the next checkpoint.
- Proposed enforcement points + verification commands.

# Evidence pointers (paths only)
- Logs: `.cursor/project/tmp/agent/CONTEXT_SYSTEM/...`
- Results: `.cursor/project/docs/results/tracks/CONTEXT_SYSTEM/latest.md`
- Checkpoints: `.cursor/project/docs/context/tracks/CONTEXT_SYSTEM/checkpoints/...`
- Decisions: `.cursor/project/docs/DECISIONS.MD#...`

