Create a checkpoint mechanically:
- determine TRK using Track Router
- increment CPID
- write docs/context/tracks/<TRK>/checkpoints/<CPID>.md
- update docs/context/tracks/<TRK>/CURRENT.md and docs/context/INDEX.md
- append docs/DECISIONS.MD if tradeoff occurred
Output modified files and commit prefix "<CPID>: ..."

