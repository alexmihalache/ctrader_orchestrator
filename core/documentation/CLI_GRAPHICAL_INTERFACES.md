# CLI Graphical Interfaces (status + remaining ideas)

## Overview

This document started as a proposal (inspired by `monitor_sweep.py`). The core of it is now implemented in the CLI (ANSI by default, optional Rich UI):

- `python run_cli.py monitor-job --job-id <job_id> --ui auto`
- `python run_cli.py monitor-workflow --manifest <jobs.jsonl> --ui auto`
- `python run_cli.py monitor-sweep --build-id <build_id> --scenario-id <scenario_id> --params-jsonl <path> --ui auto`
- `python run_cli.py view-sql --query "<sql>" --ui auto`
- `python run_cli.py dashboard --since-hours 24 --ui auto`
- `python run_cli.py compare-jobs --job-ids "<job1>,<job2>" --ui auto`
- `python run_cli.py explore-sweep --build-id <build_id> --scenario-id <scenario_id> --ui auto`
- `python run_cli.py analyze-artifacts --ui auto`

The remaining content below is still useful as a design reference for future UI enhancements.

## Design Principles

All interfaces should follow the pattern established by `monitor_sweep.py`:

1. **Auto-refreshing**: Clear screen and redraw every N seconds
2. **Progress indicators**: Visual progress bars, percentages, counts
3. **Real-time updates**: Show current state, not just final results
4. **Keyboard interrupt handling**: Graceful exit on Ctrl+C
5. **Color coding** (optional): Use ANSI colors for status (green=success, red=error, yellow=warning)
6. **Compact layout**: Maximize information density while remaining readable

## Proposed Interfaces

### 1. Job Execution Monitor (`monitor job`)

**Purpose**: Real-time monitoring of a single running job.

**Display**:
```
╔══════════════════════════════════════════════════════════════════════════════╗
║ JOB EXECUTION MONITOR - 2025-01-15 14:23:45                                ║
╚══════════════════════════════════════════════════════════════════════════════╝

Job ID: abc123def456
Strategy: <removed_strategy>_composite_v1
Build: 44a47eb5be36
Scenario: NAS100_SB (2024-01-01 to 2024-12-31)

Status: RUNNING ████████████████████████████████░░░░░░░░ 75%
Elapsed: 0:45:23
Estimated remaining: 0:15:07

Recent Activity:
  [14:23:40] Backtest progress: 75% complete
  [14:23:35] Processing trades...
  [14:23:30] Loading historical data...

Memory Usage: 2.3 GB / 8.0 GB ████████████░░░░░░░░░░░░ 29%

Press Ctrl+C to stop monitoring (job will continue)
```

**Features**:
- Real-time status from `runs` table
- Progress estimation based on scenario duration
- Memory usage (if available from system)
- Recent log lines from job output
- Auto-refresh every 2-3 seconds

**Implementation**:
```python
def cmd_monitor_job(args: argparse.Namespace) -> None:
    """Monitor a single running job in real-time."""
    # Query runs table for status
    # Read job log files if available
    # Display progress bar based on time elapsed vs estimated duration
```

---

### 2. Database Query Viewer (`view sql`)

**Purpose**: Visual table display for SQL query results with pagination.

**Display**:
```
╔══════════════════════════════════════════════════════════════════════════════╗
║ SQL QUERY VIEWER                                                             ║
╚══════════════════════════════════════════════════════════════════════════════╝

Query: SELECT job_id, date, net_pnl, n_trades FROM daily_metrics 
       WHERE job_id = 'abc123' ORDER BY date DESC LIMIT 20

Results: 20 rows (Page 1 of 1)

┌──────────────┬────────────┬──────────────┬───────────┐
│ job_id       │ date       │ net_pnl      │ n_trades  │
├──────────────┼────────────┼──────────────┼───────────┤
│ abc123def456 │ 2024-12-31 │   1250.50    │    15     │
│ abc123def456 │ 2024-12-30 │   -320.25    │     8     │
│ abc123def456 │ 2024-12-29 │    890.00    │    12     │
│ ...          │ ...        │ ...          │ ...       │
└──────────────┴────────────┴──────────────┴───────────┘

Commands: [n]ext page, [p]revious page, [r]efresh, [e]xport CSV, [q]uit
```

**Features**:
- Formatted table display with borders
- Pagination for large result sets
- Column width auto-adjustment
- Interactive navigation
- Export to CSV option

**Implementation**:
```python
def cmd_view_sql(args: argparse.Namespace) -> None:
    """Interactive SQL query viewer with pagination."""
    # Execute query
    # Format results as table
    # Handle pagination and keyboard input
```

---

### 3. Registry Browser (`browse registry`)

**Purpose**: Interactive browser for strategies, builds, params, and scenarios.

**Display**:
```
╔══════════════════════════════════════════════════════════════════════════════╗
║ REGISTRY BROWSER                                                             ║
╚══════════════════════════════════════════════════════════════════════════════╝

View: [Strategies] Builds  Params  Scenarios  Jobs

Strategies (3 total):
  [1] <removed_strategy>_composite_v1
      Engine: ctrader | Language: csharp
      Source: strategies/<removed_strategy>_composite_v1
      Plugin: <removed_strategy>_composite_v1
      Builds: 5 | Jobs: 120

  [2] sma_crossover_v1
      Engine: ctrader | Language: csharp
      Source: strategies/sma_crossover_v1
      Plugin: None
      Builds: 2 | Jobs: 45

  [3] tsmom_v1
      Engine: ctrader | Language: csharp
      Source: strategies/tsmom_v1
      Plugin: None
      Builds: 1 | Jobs: 15

Commands: [1-3] select, [b]uilds, [p]arams, [s]cenarios, [j]obs, [q]uit
```

**Features**:
- Tab-like navigation between entity types
- Summary statistics (counts, relationships)
- Drill-down into details
- Quick navigation between related entities
- Filter/search capabilities

**Implementation**:
```python
def cmd_browse_registry(args: argparse.Namespace) -> None:
    """Interactive registry browser."""
    # Load registry entities
    # Display in tabbed interface
    # Handle keyboard navigation
```

---

### 4. Job Comparison Dashboard (`compare jobs`)

**Purpose**: Side-by-side comparison of multiple jobs with visual metrics.

**Display**:
```
╔══════════════════════════════════════════════════════════════════════════════╗
║ JOB COMPARISON DASHBOARD                                                    ║
╚══════════════════════════════════════════════════════════════════════════════╝

Comparing 3 jobs:

┌──────────────────────┬──────────────────────┬──────────────────────┐
│ Job: abc123          │ Job: def456          │ Job: ghi789          │
├──────────────────────┼──────────────────────┼──────────────────────┤
│ Strategy: <removed_strategy>    │ Strategy: <removed_strategy>    │ Strategy: <removed_strategy>    │
│ Scenario: NAS100_SB  │ Scenario: EURUSD_SB  │ Scenario: XAUUSD_SB  │
│ Build: 44a47eb5be36  │ Build: 44a47eb5be36  │ Build: 44a47eb5be36  │
├──────────────────────┼──────────────────────┼──────────────────────┤
│ ROI: 15.2% ████████  │ ROI: 8.5%  ████      │ ROI: 22.1% ██████████│
│ Net Profit: 1,250.50 │ Net Profit: 850.00   │ Net Profit: 2,210.00 │
│ Trades: 150          │ Trades: 95           │ Trades: 180          │
│ Max DD: -5.2%        │ Max DD: -3.1%        │ Max DD: -7.8%        │
│ Profit Factor: 1.45   │ Profit Factor: 1.32  │ Profit Factor: 1.67  │
└──────────────────────┴──────────────────────┴──────────────────────┘

Best: ghi789 (ROI: 22.1%)
Worst: def456 (ROI: 8.5%)

Press [r]efresh, [e]xport, [q]uit
```

**Features**:
- Side-by-side metrics comparison
- Visual bars for relative performance
- Best/worst highlighting
- Export comparison to CSV/JSON
- Auto-refresh option

**Implementation**:
```python
def cmd_compare_jobs(args: argparse.Namespace) -> None:
    """Compare multiple jobs side-by-side."""
    # Load job metrics from DB
    # Format in columns
    # Calculate relative performance
```

---

### 5. Parameter Sweep Explorer (`explore sweep`)

**Purpose**: Interactive exploration of parameter sweep results with filtering.

**Display**:
```
╔══════════════════════════════════════════════════════════════════════════════╗
║ PARAMETER SWEEP EXPLORER                                                     ║
╚══════════════════════════════════════════════════════════════════════════════╝

Sweep: <removed_strategy>_composite_v1 × scenario_jan_01_2024
Total Jobs: 480 | Completed: 450 | Failed: 5 | Running: 25

Filters: [BaseTicks: ALL] [HorizonWeights: ALL] [EntryThreshold: ALL]

Top 10 Performers:
┌────┬────────────┬──────────────┬──────────────┬──────────────┬────────────┐
│Rank│ ROI        │ BaseTicks    │ HorizonWghts │ EntryThresh  │ Job ID     │
├────┼────────────┼──────────────┼──────────────┼──────────────┼────────────┤
│  1 │ 22.15% ████│ 1000        │ Trend        │ 0.55         │ abc123...  │
│  2 │ 20.45% ████│ 1200        │ Balanced     │ 0.52         │ def456...  │
│  3 │ 18.90% ████│ 850         │ Trend        │ 0.58         │ ghi789...  │
│ ...│ ...        │ ...         │ ...          │ ...          │ ...        │
└────┴────────────┴──────────────┴──────────────┴──────────────┴────────────┘

Parameter Distribution:
  BaseTicks: 700-1500 (avg: 1000)
  EntryThreshold: 0.50-0.60 (avg: 0.55)
  HorizonWeights: Trend (60%), Balanced (30%), Transit (10%)

Commands: [f]ilter, [s]ort, [d]etails, [e]xport, [r]efresh, [q]uit
```

**Features**:
- Interactive filtering by parameter values
- Sorting by any metric
- Parameter distribution statistics
- Drill-down to job details
- Real-time updates as jobs complete

**Implementation**:
```python
def cmd_explore_sweep(args: argparse.Namespace) -> None:
    """Interactive parameter sweep explorer."""
    # Query sweep results from DB
    # Display top performers
    # Handle filtering and sorting
```

---

### 6. Build Status Monitor (`monitor build`)

**Purpose**: Monitor build processes and artifact generation.

**Display**:
```
╔══════════════════════════════════════════════════════════════════════════════╗
║ BUILD STATUS MONITOR                                                         ║
╚══════════════════════════════════════════════════════════════════════════════╝

Strategy: <removed_strategy>_composite_v1
Build: 44a47eb5be36 (in progress...)

Build Steps:
  [✓] Source validation
  [✓] Dependency resolution
  [→] Compilation ████████████████████░░░░░░░░ 65%
  [ ] Artifact copy
  [ ] Registry update

Compiler Output:
  Building <removed_strategy>_composite_v1.csproj...
  Compiling 24 source files...
  Linking...

Elapsed: 0:02:15
Estimated remaining: 0:01:12

Press Ctrl+C to stop monitoring
```

**Features**:
- Step-by-step build progress
- Compiler output preview
- Time estimates
- Success/failure indicators

**Implementation**:
```python
def cmd_monitor_build(args: argparse.Namespace) -> None:
    """Monitor build process in real-time."""
    # Hook into build process
    # Display step progress
    # Show compiler output
```

---

### 7. Artifact Size Analyzer (`analyze artifacts`)

**Purpose**: Visual breakdown of artifact storage usage.

**Display**:
```
╔══════════════════════════════════════════════════════════════════════════════╗
║ ARTIFACT SIZE ANALYZER                                                       ║
╚══════════════════════════════════════════════════════════════════════════════╝

Total Artifacts Size: 2.45 GB

Breakdown by Type:
  Jobs:        1.85 GB ████████████████████████████████████████ 75.5%
  Builds:      0.35 GB ████████                                  14.3%
  CBotsets:    0.15 GB ███                                        6.1%
  Registry:    0.01 GB ░                                          0.4%
  Other:       0.09 GB ██                                         3.7%

Breakdown by Strategy:
  <removed_strategy>_composite_v1:  1.20 GB ████████████████████████ 49.0%
  sma_crossover_v1:      0.65 GB ████████████             26.5%
  tsmom_v1:              0.40 GB ████████                  16.3%
  tickcapture_v0:        0.20 GB ████                       8.2%

Top 10 Largest Jobs:
  1. abc123... (125 MB) - <removed_strategy>_composite_v1
  2. def456... (98 MB)  - <removed_strategy>_composite_v1
  3. ghi789... (87 MB)  - sma_crossover_v1
  ...

Commands: [c]leanup suggestions, [d]etails, [e]xport, [q]uit
```

**Features**:
- Visual size breakdowns with bars
- Breakdown by type and strategy
- Largest items identification
- Cleanup suggestions (orphaned artifacts)
- Export size report

**Implementation**:
```python
def cmd_analyze_artifacts(args: argparse.Namespace) -> None:
    """Analyze artifact storage usage."""
    # Scan artifacts directory
    # Calculate sizes
    # Display breakdowns
```

---

### 8. Performance Metrics Dashboard (`dashboard`)

**Purpose**: Real-time dashboard showing metrics across multiple jobs/strategies.

**Display**:
```
╔══════════════════════════════════════════════════════════════════════════════╗
║ PERFORMANCE METRICS DASHBOARD - 2025-01-15 14:23:45                         ║
╚══════════════════════════════════════════════════════════════════════════════╝

Time Range: Last 24 hours

Overall Statistics:
  Total Jobs: 450
  Successful: 420 (93.3%) ████████████████████████████████████████
  Failed: 30 (6.7%)        ████

Performance by Strategy:
┌──────────────────────┬──────────┬──────────┬──────────┬──────────┐
│ Strategy             │ Avg ROI  │ Jobs     │ Success  │ Best ROI │
├──────────────────────┼──────────┼──────────┼──────────┼──────────┤
│ <removed_strategy>_composite_v1 │ 12.5%    │ 250      │ 95.2%    │ 22.1%    │
│ sma_crossover_v1      │ 8.3%     │ 120      │ 91.7%    │ 15.6%    │
│ tsmom_v1             │ 15.2%    │ 80       │ 97.5%    │ 28.4%    │
└──────────────────────┴──────────┴──────────┴──────────┴──────────┘

Recent Activity (Last 5 jobs):
  [14:23:40] ✓ abc123 - <removed_strategy>_composite_v1 - ROI: 15.2%
  [14:22:15] ✓ def456 - sma_crossover_v1 - ROI: 8.5%
  [14:20:30] ✗ ghi789 - tsmom_v1 - Failed: Timeout
  [14:18:45] ✓ jkl012 - <removed_strategy>_composite_v1 - ROI: 12.3%
  [14:17:20] ✓ mno345 - sma_crossover_v1 - ROI: 9.1%

Press [r]efresh, [f]ilter, [q]uit
```

**Features**:
- Aggregated metrics across all jobs
- Success rate visualization
- Performance by strategy
- Recent activity feed
- Configurable time ranges
- Auto-refresh

**Implementation**:
```python
def cmd_dashboard(args: argparse.Namespace) -> None:
    """Real-time performance metrics dashboard."""
    # Query aggregated metrics from DB
    # Display dashboard
    # Auto-refresh every 5 seconds
```

---

### 9. Trade Flow Viewer (`view trades`)

**Purpose**: Visual timeline of trades for a job with filtering.

**Display**:
```
╔══════════════════════════════════════════════════════════════════════════════╗
║ TRADE FLOW VIEWER - Job: abc123def456                                        ║
╚══════════════════════════════════════════════════════════════════════════════╝

Job: <removed_strategy>_composite_v1 × NAS100_SB
Total Trades: 150 | Profit: 1,250.50 | Loss: -320.25 | Net: 930.25

Timeline View:
2024-01-15 09:00  ████████████████████████████████████████ 150 trades
2024-01-15 10:00  ████████████████████░░░░░░░░░░░░░░░░░░░░  45 trades
2024-01-15 11:00  ████████████████████████████████████████ 150 trades
...

Recent Trades:
┌──────────────┬──────────┬──────────┬──────────┬──────────┬──────────┐
│ Time         │ Direction│ Size     │ Entry    │ Exit     │ PnL      │
├──────────────┼──────────┼──────────┼──────────┼──────────┼──────────┤
│ 14:23:15     │ LONG      │ 1.0      │ 15,250.5 │ 15,280.3 │ +29.80   │
│ 14:20:30     │ SHORT     │ 1.0      │ 15,245.2 │ 15,220.1 │ +25.10   │
│ 14:18:45     │ LONG      │ 1.0      │ 15,230.0 │ 15,215.5 │ -14.50   │
│ ...          │ ...       │ ...      │ ...      │ ...      │ ...      │
└──────────────┴──────────┴──────────┴──────────┴──────────┴──────────┘

Filters: [Direction: ALL] [Min PnL: -∞] [Max PnL: +∞] [Date Range: ALL]

Commands: [f]ilter, [s]ort, [t]imeline, [e]xport, [q]uit
```

**Features**:
- Timeline visualization of trade density
- Filterable trade list
- Sortable columns
- Export to CSV
- PnL color coding (green=profit, red=loss)

**Implementation**:
```python
def cmd_view_trades(args: argparse.Namespace) -> None:
    """Interactive trade flow viewer."""
    # Query trades from DB
    # Display timeline and list
    # Handle filtering and sorting
```

---

### 10. Equity Curve Viewer (`view equity`)

**Purpose**: Real-time equity curve visualization with zoom/pan.

**Display**:
```
╔══════════════════════════════════════════════════════════════════════════════╗
║ EQUITY CURVE VIEWER - Job: abc123def456                                      ║
╚══════════════════════════════════════════════════════════════════════════════╝

Job: <removed_strategy>_composite_v1 × NAS100_SB
Starting Capital: 10,000.00
Ending Equity: 11,250.50
ROI: 12.5%

Equity Curve:
    12,000 ┤                                    ╭─╮
    11,500 ┤                              ╭───╯ ╰─╮
    11,000 ┤                        ╭─────╯       ╰───╮
    10,500 ┤                  ╭────╯                 ╰───╮
    10,000 ┼──────────────────╯                           ╰────
            Jan    Feb    Mar    Apr    May    Jun    Jul    Aug

Key Points:
  Peak: 12,450.00 (2024-06-15)
  Trough: 9,850.00 (2024-03-20)
  Max Drawdown: -15.0%
  Recovery: 2024-07-10

Commands: [z]oom, [p]an, [r]eset, [e]xport SVG, [q]uit
```

**Features**:
- ASCII art equity curve
- Key metrics overlay
- Zoom/pan navigation
- Export to SVG
- Multiple jobs overlay (optional)

**Implementation**:
```python
def cmd_view_equity(args: argparse.Namespace) -> None:
    """Interactive equity curve viewer."""
    # Load equity points from report.json or DB
    # Render ASCII chart
    # Handle zoom/pan
```

---

## Implementation Priority

### High Priority (Most Useful)
1. **Job Execution Monitor** - Essential for long-running jobs
2. **Database Query Viewer** - Makes SQL results much more readable
3. **Job Comparison Dashboard** - Very useful for analysis
4. **Performance Metrics Dashboard** - Great overview tool

### Medium Priority (Nice to Have)
5. **Parameter Sweep Explorer** - Useful for large sweeps
6. **Trade Flow Viewer** - Helpful for debugging
7. **Equity Curve Viewer** - Visual appeal and analysis

### Low Priority (Can Wait)
8. **Registry Browser** - Less frequently used
9. **Build Status Monitor** - Builds are usually fast
10. **Artifact Size Analyzer** - Occasional use

## Technical Considerations

### Libraries to Use
- **Rich** (https://github.com/Textualize/rich) - Excellent for tables, progress bars, panels
- **Textual** (https://github.com/Textualize/textual) - Full TUI framework (for complex interfaces)
- **Blessed** (https://github.com/jquast/blessed) - Terminal capabilities
- **Tabulate** - Simple table formatting

### Recommended: Rich Library
Rich provides:
- Progress bars
- Tables with borders
- Panels and layouts
- Syntax highlighting
- Status indicators
- Live display updates

Example:
```python
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, BarColumn, TimeRemainingColumn

console = Console()
table = Table(title="Job Comparison")
table.add_column("Job ID")
table.add_column("ROI", justify="right")
# ...
console.print(table)
```

## Integration with CLI

All interfaces should be accessible via CLI commands:

```bash
# Monitoring commands
ctrader-orchestrator monitor job --job-id <id>
ctrader-orchestrator monitor build --build-id <id>
ctrader-orchestrator monitor sweep --strategy-id <id> --scenario-id <id>

# Viewing commands
ctrader-orchestrator view sql --query "SELECT ..."
ctrader-orchestrator view trades --job-id <id>
ctrader-orchestrator view equity --job-id <id>

# Interactive commands
ctrader-orchestrator browse registry
ctrader-orchestrator explore sweep --strategy-id <id> --scenario-id <id>
ctrader-orchestrator compare jobs --job-ids <id1>,<id2>,<id3>

# Analysis commands
ctrader-orchestrator dashboard [--time-range 24h]
ctrader-orchestrator analyze artifacts
```

## Example Implementation

Here's a skeleton for the Job Execution Monitor:

```python
#!/usr/bin/env python3
"""Monitor a single running job in real-time."""
import time
from datetime import datetime, timedelta
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, BarColumn, TimeRemainingColumn
from rich.table import Table

def cmd_monitor_job(args: argparse.Namespace) -> None:
    console = Console()
    store = _store(artifacts_root, args.db_path)
    
    try:
        while True:
            console.clear()
            
            # Query job status
            con = store._connect()
            row = con.execute(
                "SELECT status, started_at, ended_at FROM runs WHERE job_id = ?",
                [args.job_id]
            ).fetchone()
            con.close()
            
            # Build display
            with console.screen():
                console.print(Panel.fit(
                    f"Job ID: {args.job_id}\n"
                    f"Status: {row[0] if row else 'UNKNOWN'}",
                    title="Job Execution Monitor",
                    border_style="blue"
                ))
                
                if row and row[0] == 'running':
                    # Progress bar
                    elapsed = datetime.now() - row[1]
                    # Estimate progress based on scenario duration
                    # ...
            
            time.sleep(2)
    except KeyboardInterrupt:
        console.print("\n[bold]Monitoring stopped.[/bold]")
```

## Benefits

1. **Better UX**: Visual feedback is much more intuitive than JSON output
2. **Real-time awareness**: See what's happening as it happens
3. **Error detection**: Spot problems immediately
4. **Efficiency**: Quick visual scanning vs parsing JSON
5. **Professional appearance**: Makes the tool feel more polished
