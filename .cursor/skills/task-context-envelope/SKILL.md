---
name: Task Context Envelope
description: For non-trivial work, create a task folder with TASK.md + CONTEXT.md + evidence links, then link it from the track CURRENT.md.
---

## When to use
- multi-file changes
- anything requiring commands/tests/backtests
- anything with non-trivial acceptance criteria

## Procedure
1) Determine TRK via Track Router.
2) Create `tasks/tracks/<TRK>/<TASKID>/` containing:
   - `TASK.md` from `tasks/_templates/TASK.md`
   - `CONTEXT.md` from `tasks/_templates/CONTEXT.md`
   - `evidence/links.md` from `tasks/_templates/evidence_links.md`
3) Add a pointer to this task in `docs/context/tracks/<TRK>/CURRENT.md`.

## Constraint
`CONTEXT.md` stays small; link to checkpoints/results instead of copying large content.

