---
name: Track Checkpoint Writer
description: Create an immutable checkpoint at milestones and update CURRENT + INDEX + optional decisions.
---

## When to checkpoint
- acceptance met
- tests/build succeed after multi-file changes
- switching approach
- ending session
- meaningful tradeoff occurred

## CPID format
`<TRK>-<SCID>-NNN` (NNN increments; starts at 001 per SCID)

## Mechanical procedure
1) Determine TRK and open `docs/context/tracks/<TRK>/CURRENT.md`.
2) Read SCID and CPID, compute next CPID.
3) Write `docs/context/tracks/<TRK>/checkpoints/<CPID>.md` from `docs/context/_templates/CHECKPOINT.md`.
4) Update track CURRENT:
   - CPID
   - status/next actions
   - pointers (latest checkpoint, latest results, tasks)
5) Update `docs/context/INDEX.md`:
   - `LastTouchedTrack`
   - `LastCheckpoint` for TRK
6) If a real tradeoff occurred, append to `docs/DECISIONS.MD` tagged `[TRK: <TRK>]`.

## Output
List modified files + recommended commit prefix: `<CPID>: ...`

