Create/refresh the **task record** for the current user request and satisfy the workflow gate. Do NOT implement code yet.

You must do all of the following in one generation:

## 1) Determine TRK + SCID
- Determine `TRK` using Track Router rules (read `docs/context/INDEX.md` and use `LastTouchedTrack`, unless user explicitly names a track).
  - If you suspect multiple tracks are active concurrently, ask the user to name the TRK (or reference a `tasks/tracks/<TRK>/...` file) rather than relying on `LastTouchedTrack`.
- Ensure `docs/context/tracks/<TRK>/` exists.
- Determine `SCID`:
  - If `docs/context/tracks/<TRK>/CURRENT.md` exists and contains `SCID: ...`, reuse it.
  - Else create a new SCID as `YYYYMMDD-A` (A=001 if first of day for that track).

## 2) Create TASKID + CPID
- Create `TASKID` as: `<TRK>-<SCID>-<slug>`
  - `<slug>`: 3–8 words from the user request, lowercase, hyphen-separated, max 48 chars.
- Set `CPID` initial checkpoint for this task as: `<TRK>-<SCID>-001`.

## 3) Create the task envelope (required)
Create these files (mkdir parents as needed):
- `tasks/tracks/<TRK>/<TASKID>/TASK.md` from `tasks/_templates/TASK.md`
- `tasks/tracks/<TRK>/<TASKID>/CONTEXT.md` from `tasks/_templates/CONTEXT.md`
- `tasks/tracks/<TRK>/<TASKID>/evidence/links.md` from `tasks/_templates/evidence_links.md`

Fill placeholders (`TRK`, `TASKID`, `SCID`) and write concise content for Objective/Acceptance/Verification aligned to the request.

## 4) Update track CURRENT (required)
Create or update:
- `docs/context/tracks/<TRK>/CURRENT.md`

Use `docs/context/_templates/TRACK_CURRENT.md` as a base and fill:
- Objective (1–3 lines, specific to the request)
- Current status / Next actions
- Pointers section must include:
  - task folder path: `tasks/tracks/<TRK>/<TASKID>/`
  - latest checkpoint path: `docs/context/tracks/<TRK>/checkpoints/<CPID>.md`

## 5) Create an initial checkpoint (required)
Create:
- `docs/context/tracks/<TRK>/checkpoints/<CPID>.md`

Use `docs/context/_templates/CHECKPOINT.md` as a base. This checkpoint should:
- describe the start state / intent
- list files that will likely be touched
- include verification commands you plan to run

## 6) Update the index (required)
Update `docs/context/INDEX.md`:
- Set `LastTouchedTrack: <TRK>`
- Set/append `LastCheckpoint` to `<CPID>` (or update its “(none)” placeholder)

## Output
List the files you created/modified.
