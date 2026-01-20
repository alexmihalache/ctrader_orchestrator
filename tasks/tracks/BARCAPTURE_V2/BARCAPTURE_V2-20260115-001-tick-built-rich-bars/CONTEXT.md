PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: BARCAPTURE_V2
TASKID: BARCAPTURE_V2-20260115-001-tick-built-rich-bars
SCID: 20260115-001
CPID-BASE: BARCAPTURE_V2-20260115-001-001

# Task objective
Plan `barcapture_v2` (bars built from ticks + rich per-bar insight + frequent flushing) using the existing v1 patterns as baseline.

# Relevant state (only what this task needs)
- `barcapture_v1` writes closed OHLCV bars by reading `MarketData.GetBars(...)` on a timer and flushing a line buffer to `.csv/.csv.gz`.
- `tickcapture_v1` uses a lock-protected buffer + periodic `Timer` flush to avoid large in-memory growth.
- External `tickcapture_v1` example demonstrates a “rich candle” design computed from ticks; it is feature-heavy and uses some per-candle lists (not ideal for memory on long runs).

# Inputs
- Files:
  - `research/shared/strategies/barcapture_v1/barcapture_v1/barcapture_v1.cs`
  - `research/shared/strategies/tickcapture_v1/tickcapture_v1/tickcapture_v1.cs`
  - `<your_path>/cAlgo/Sources/Robots/tickcapture_v1/tickcapture_v1/tickcapture_v1.cs`
- Assumptions:
  - We can rely on `OnTick()` and `Server.Time` for tick time in cTrader Automate.
  - Tick payload includes at least `Symbol.Bid` and `Symbol.Ask` (and `Symbol.Spread`).
  - We target time-bucket bars (seconds/minutes/hours/days/weeks) first; calendar-month bucketing is optional and can be deferred.
- Data window (if relevant):
  - Designed for long live capture runs and backtests; must remain memory-bounded.

# Outputs expected
- Files to change:
  - `docs/context/INDEX.md`
  - `docs/context/tracks/BARCAPTURE_V2/CURRENT.md`
  - `docs/context/tracks/BARCAPTURE_V2/checkpoints/BARCAPTURE_V2-20260115-001-001.md`
- Artifacts to produce:
  - Task envelope docs under `tasks/tracks/BARCAPTURE_V2/BARCAPTURE_V2-20260115-001-tick-built-rich-bars/` containing:
    - minimal plan for tick-built bar construction
    - schema proposal (columns)
    - flush/memory strategy
    - explicit decisions/simplifications

# Evidence pointers (paths only)
- Logs: tmp/agent/BARCAPTURE_V2/...
- Results: docs/results/tracks/BARCAPTURE_V2/latest.md
- Checkpoints: docs/context/tracks/BARCAPTURE_V2/checkpoints/...
- Decisions: docs/DECISIONS.MD#...

PCID: CTRADER_ORCHESTRATOR_GREENFIELD_MINIMAL_HARNESS
TRK: BARCAPTURE_V2
TASKID: BARCAPTURE_V2-20260115-001-tick-built-rich-bars
SCID: 20260115-001
CPID-BASE: BARCAPTURE_V2-20260115-001-001

# Task objective
Plan `barcapture_v2` (bars built from ticks + rich per-bar insight + frequent flushing) using the existing v1 patterns as baseline.

# Relevant state (only what this task needs)
- `barcapture_v1` writes closed OHLCV bars by reading `MarketData.GetBars(...)` on a timer and flushing a line buffer to `.csv/.csv.gz`.
- `tickcapture_v1` uses a lock-protected buffer + periodic `Timer` flush to avoid large in-memory growth.
- External `tickcapture_v1` example demonstrates a “rich candle” design computed from ticks; it is feature-heavy and uses some per-candle lists (not ideal for memory on long runs).

# Inputs
- Files:
  - `research/shared/strategies/barcapture_v1/barcapture_v1/barcapture_v1.cs`
  - `research/shared/strategies/tickcapture_v1/tickcapture_v1/tickcapture_v1.cs`
  - `<your_path>/cAlgo/Sources/Robots/tickcapture_v1/tickcapture_v1/tickcapture_v1.cs`
- Assumptions:
  - We can rely on `OnTick()` and `Server.Time` for tick time in cTrader Automate.
  - Tick payload includes at least `Symbol.Bid` and `Symbol.Ask` (and `Symbol.Spread`).
  - We target time-bucket bars (seconds/minutes/hours/days/weeks) first; calendar-month bucketing is optional and can be deferred.
- Data window (if relevant):
  - Designed for long live capture runs and backtests; must remain memory-bounded.

# Outputs expected
- Files to change:
  - `docs/context/INDEX.md`
  - `docs/context/tracks/BARCAPTURE_V2/CURRENT.md`
  - `docs/context/tracks/BARCAPTURE_V2/checkpoints/BARCAPTURE_V2-20260115-001-001.md`
- Artifacts to produce:
  - Task envelope docs under `tasks/tracks/BARCAPTURE_V2/BARCAPTURE_V2-20260115-001-tick-built-rich-bars/` containing:
    - minimal plan for tick-built bar construction
    - schema proposal (columns)
    - flush/memory strategy
    - explicit decisions/simplifications

# Evidence pointers (paths only)
- Logs: tmp/agent/BARCAPTURE_V2/...
- Results: docs/results/tracks/BARCAPTURE_V2/latest.md
- Checkpoints: docs/context/tracks/BARCAPTURE_V2/checkpoints/...
- Decisions: docs/DECISIONS.MD#...

