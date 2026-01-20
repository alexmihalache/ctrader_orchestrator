Scaffold a minimal cTrader cBot in C# for the described strategy.

Constraints:
- Keep it lean
- Clear parameters
- Safe defaults
- Add logging for entries/exits and risk controls
- No over-engineering

Output:
- Full .cs file content
- How to compile/run in cTrader Automate
- How to add it to this repo:
  - Strategy location: `research/shared/strategies/<strategy_id>/<strategy_id>/<strategy_id>.cs`
  - Add `research/shared/strategies/<strategy_id>/README.md` (purpose + params + run instructions)
  - Append an entry to `research/shared/strategies/STRATEGIES.yml` (minimal diff; no reordering)
  - Link to `research/shared/strategies/README.md` for the standard orchestrator run flow
