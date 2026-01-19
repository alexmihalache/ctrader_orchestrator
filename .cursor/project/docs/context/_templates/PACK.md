PACKID: PACK-<YYYY-MM-DD>-<TRK>-<NNN>
PCID: <SET_ON_INSTALL>
TRK: <TRK>
SCID: <SCID>
Purpose: <one line>

Includes:
- CURRENT snapshot
- checkpoint snapshot
- results snapshot
- decisions excerpt
- (optional) task snapshot

Resume steps:
1) Read artifacts/CURRENT.md
2) Read artifacts/CHECKPOINT.md
3) Run verification commands listed in artifacts/CHECKPOINT.md
4) Continue via .cursor/project/docs/context/tracks/<TRK>/CURRENT.md or create new SCID if needed

