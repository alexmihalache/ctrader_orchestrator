PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: CONTEXT_SYSTEM
SCID: 20260114-001
CPID: CONTEXT_SYSTEM-20260114-001-001

# Objective
Upgrade the context system per review findings: enforce track isolation, migrate artifacts out of `.`, enforce SCID format, clarify results semantics, add hook rollup, and add background-job observability gating.

# Non-negotiables
- execution-first
- minimal diffs
- long outputs -> tmp/agent/<TRK>/
- summaries -> docs/results/tracks/<TRK>/latest.md

# Current status
- Task record created; planning phase only (no implementation yet).

# Next actions
1) Specify invariants + enforcement for: track isolation, SCID regex, background `&` monitoring contract.
2) Design migration plan from `.{docs,tasks,tmp}` → repo-root `{docs,tasks,tmp/agent}` with link updates and safe rollback.
3) Define results semantics split: `latest.md` (runs) vs `notes.md` (narrative), and propose a rollup artifact for hook reports.

# Verification (minimum)
- Command:
  - `python3 -m py_compile .cursor/hooks/*.py`
- Success criteria:
  - Hook scripts compile cleanly.

# Stop criteria
- Stop once the plan is written and checkpointed; do not begin migration/implementation in this generation.

# Pointers
- Task folder: tasks/tracks/CONTEXT_SYSTEM/CONTEXT_SYSTEM-20260114-001-context-system-review-fixes/
- Latest checkpoint: docs/context/tracks/CONTEXT_SYSTEM/checkpoints/CONTEXT_SYSTEM-20260114-001-001.md
- Latest results: docs/results/tracks/CONTEXT_SYSTEM/latest.md
- Decisions: docs/DECISIONS.MD (filter [TRK: CONTEXT_SYSTEM])
- Tasks: tasks/tracks/CONTEXT_SYSTEM/

