---
name: Track Router
description: Determine the active track (TRK) for this work, load its CURRENT.md, and create/register a new track when none fits. Prevent cross-track context bleed.
---

## Selection (deterministic)
1) If the user explicitly names a track, TRK = that value (uppercased + underscores).
2) Else if a referenced task file exists and contains `TRK: <TRK>`, use it.
3) Else read `docs/context/INDEX.md` and use `LastTouchedTrack`.
4) If `LastTouchedTrack` is `(none)` or request is unrelated to existing tracks, create a new TRK.

## Creating a new track
- Create:
  - `docs/context/tracks/<TRK>/CURRENT.md` from `docs/context/_templates/TRACK_CURRENT.md`
  - `docs/context/tracks/<TRK>/checkpoints/` (add `.keep`)
  - `docs/results/tracks/<TRK>/latest.md` from `docs/results/_templates/TRACK_LATEST.md`
  - `tasks/tracks/<TRK>/_templates/` copied from `tasks/_templates/` (optional, for per-track overrides)
- Register in `docs/context/INDEX.md` under Tracks.
- Set `LastTouchedTrack: <TRK>`.

## After selecting TRK
- Read `docs/context/tracks/<TRK>/CURRENT.md`, proceed from “Next actions”.
- Do not touch other tracks unless explicitly instructed.

