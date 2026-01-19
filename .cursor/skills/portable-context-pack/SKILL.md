---
name: Portable Context Pack Builder
description: Create a portable pack (snapshot) for handoff/resume across chats/branches/repos.
---

## When to use
- handoff
- switching branches or repos
- before a long break
- when resuming will be fragile

## Create folder
`docs/context/packs/PACK-<YYYY-MM-DD>-<TRK>-NNN/`

## Contents
- `PACK.md` from template
- `manifest.json` from template
- `artifacts/` snapshots:
  - track CURRENT snapshot
  - chosen checkpoint snapshot
  - decisions excerpt (relevant only)
  - results latest snapshot
  - optional task TASK/CONTEXT snapshots

## Rule
Do not copy large raw logs/data; link to `tmp/agent/<TRK>/...` paths.

