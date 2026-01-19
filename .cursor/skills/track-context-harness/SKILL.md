---
name: Track Context Harness
description: Enforce artifact-first workflow (CURRENT/checkpoints/results/logs/decisions) for the active track.
---

## Canonical artifacts
- `docs/context/INDEX.md`
- `docs/context/tracks/<TRK>/CURRENT.md` (short)
- `docs/context/tracks/<TRK>/checkpoints/<CPID>.md` (immutable)
- `docs/results/tracks/<TRK>/latest.md` (short)
- `docs/DECISIONS.MD` (append-only; tagged `[TRK: <TRK>]`)
- `tmp/agent/<TRK>/` (raw outputs)

## Evidence discipline
Any “works/fixed/passes” claim must include:
- exact command(s) + observed outcome, OR
- path to `tmp/agent/<TRK>/...` log.

## Long output rule
Never paste huge logs. Use `2>&1 | tee tmp/agent/<TRK>/last_cmd.log` and reference the file path.

## Cross-track policy
No merging track contexts. Cross-pollination only via explicit links in “Related”.

