TRK: CONTEXT_SYSTEM
TASKID: CONTEXT_SYSTEM-20260114-001-context-system-review-fixes
SCID: 20260114-001

# Objective
Assess the review findings and produce a concrete implementation plan to fix the context system (track isolation, repo-root migration, SCID enforcement, results semantics, rollup, background-job observability).

# Constraints / Non-goals
- Do NOT implement code changes yet (task_begin only).
- Preserve history; migration must not destroy `.cursor/project/**` artifacts.
- Keep diffs minimal and localized to the workflow system.

# Touchpoints (files/modules)
- .cursor/hooks/gate_shell.py
- .cursor/hooks/record_after_edit.py
- .cursor/hooks/stop_validate.py
- .cursor/project/docs/context/** (INDEX, templates, tracks)
- .cursor/project/docs/results/**
- .cursor/project/tasks/**

# Acceptance criteria
- A written plan exists covering the 5 highest-ROI fixes from the review:
  1) migrate `.cursor/project/{docs,tasks,tmp}` → repo-root `{docs,tasks,tmp/agent}`
  2) enforce track isolation invariant in track CURRENT files
  3) background-job gate (`&` requires pid/exitcode + poll instructions)
  4) split results into `latest.md` (runs) + `notes.md` (narrative)
  5) add rollup artifact for hook reports
- Each fix includes: invariant, enforcement (warn/deny), migration steps (if any), verification command(s) + expected outcome.

# Verification commands
- `python3 -m py_compile .cursor/hooks/*.py` (success: exit 0)

# Stop criteria
- Stop once the plan + initial checkpoint are written.

