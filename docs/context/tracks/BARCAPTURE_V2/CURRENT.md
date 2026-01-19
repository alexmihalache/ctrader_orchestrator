PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: BARCAPTURE_V2
SCID: 20260115-001
CPID: BARCAPTURE_V2-20260115-001-002

# Objective
Design `barcapture_v2`: build time-bucket bars directly from ticks while emitting a compact but “inside the bar” feature set, and keep memory bounded via frequent flush.

# Non-negotiables
- execution-first
- minimal diffs
- long outputs -> tmp/agent/BARCAPTURE_V2/
- summaries -> docs/results/tracks/BARCAPTURE_V2/latest.md

# Current status
- Reviewed `barcap_detailed` and updated the v2 plan to a smaller “highest-signal” core + documented deferred features.

# Next actions
1) Finalize minimal per-bar schema (streaming/online metrics only).
2) Specify tick→bar bucketing + multi-timeframe state machine.
3) Specify flush/memory policy (timer flush + max-buffer guard + finalize-on-stop behavior).
4) (Later, separate task) Implement `research/shared/strategies/barcapture_v2/...` and validate in cTrader/backtest.

# Verification (minimum)
- Command: `dotnet build "research/shared/strategies/barcapture_v1/barcapture_v1/barcapture_v1.csproj"`
- Success criteria: build succeeds (baseline reference compiles).

# Stop criteria
- Initial plan + decisions captured in task docs + checkpoint.

# Pointers
- Task folder: tasks/tracks/BARCAPTURE_V2/BARCAPTURE_V2-20260115-001-tick-built-rich-bars/
- Latest checkpoint: docs/context/tracks/BARCAPTURE_V2/checkpoints/BARCAPTURE_V2-20260115-001-002.md
- Latest results: docs/results/tracks/BARCAPTURE_V2/latest.md
- Decisions: docs/DECISIONS.MD (filter [TRK: BARCAPTURE_V2])
- Tasks: tasks/tracks/BARCAPTURE_V2/

