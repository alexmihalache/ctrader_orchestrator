#!/usr/bin/env python3
"""
Test 5 previous scenarios with fixed code and compare results.
"""
import json
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime

def debug_print(msg, level=1):
    """Print debug message with timestamp and indentation."""
    indent = "  " * level
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {indent}{msg}", flush=True)

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = WORKSPACE_ROOT.parents[3]
ARTIFACTS_ROOT = WORKSPACE_ROOT / "artifacts"
SHARED_ROOT = REPO_ROOT / "research" / "shared"
STRATEGY_ID = "tickbot_composite_v1"
OLD_BUILD_ID = "44a47eb5be36"  # Previous build ID
CTRADER_BIN = "/Applications/cTrader.app/Contents/MacOS/cTrader.Mac"

def load_test_cases():
    """Load 5 diverse test cases from previous results."""
    results_file = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_full_sweep_2024.json"
    with open(results_file) as f:
        all_results = json.load(f)
    
    # Select 5 diverse scenarios - different months, different ROI ranges
    selected = []
    seen_scenarios = set()
    
    # Try to get variety: different months, different variations, mix of positive/negative ROI
    for r in all_results:
        scenario = r['scenario']
        if len(selected) < 5 and scenario not in seen_scenarios:
            selected.append(r)
            seen_scenarios.add(scenario)
        if len(selected) >= 5:
            break
    
    # Convert to test case format
    test_cases = []
    for r in selected:
        test_cases.append({
            "name": f"{r['scenario']} - Variation {r['variation']}",
            "scenario_file": r['scenario'],
            "scenario_id": r['scenario_id'],
            "params": r['params'],
            "old_result": {
                "roi": r['roi'],
                "net_profit": r['net_profit'],
                "ending_balance": r['ending_balance'],
                "starting_capital": r.get('starting_capital', 10000)
            }
        })
    
    return test_cases

def find_old_result(scenario_file, params):
    """Find old result from the 2024 sweep results."""
    results_file = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_full_sweep_2024.json"
    if not results_file.exists():
        return None
    
    with open(results_file) as f:
        results = json.load(f)
    
    # Find matching result
    for r in results:
        if r.get("scenario") == scenario_file:
            # Check if params match (allowing for some tolerance in comparison)
            r_params = r.get("params", {})
            match = True
            for key, value in params.items():
                if key not in r_params:
                    match = False
                    break
                if isinstance(value, float):
                    if abs(r_params[key] - value) > 0.001:
                        match = False
                        break
                elif r_params[key] != value:
                    match = False
                    break
            
            if match:
                return {
                    "roi": r.get("roi"),
                    "net_profit": r.get("net_profit"),
                    "ending_balance": r.get("ending_balance"),
                    "starting_capital": r.get("starting_capital", 10000)
                }
    
    return None

def build_new_code():
    """Build the fixed code."""
    print("="*80)
    print("STEP 1: Building new code with fixes...")
    print("="*80)
    
    csproj = SHARED_ROOT / "strategies" / STRATEGY_ID / STRATEGY_ID / f"{STRATEGY_ID}.csproj"
    debug_print(f"Checking csproj: {csproj}", 1)
    debug_print(f"csproj exists: {csproj.exists()}", 1)
    
    debug_print("Running build command...", 1)
    start_time = time.time()
    result = subprocess.run(
        ["python3", str(REPO_ROOT / "run_cli.py"), "--artifacts-root", str(ARTIFACTS_ROOT), "build-dotnet",
         "--strategy-id", STRATEGY_ID,
         "--csproj", str(csproj),
         "--configuration", "Release",
         "--tfm", "net6.0",
         "--output-name", f"{STRATEGY_ID}.algo"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT
    )
    build_time = time.time() - start_time
    debug_print(f"Build completed in {build_time:.1f}s, return code: {result.returncode}", 1)
    
    if result.returncode != 0:
        debug_print(f"ERROR: Build failed", 1)
        debug_print(f"STDERR: {result.stderr}", 2)
        debug_print(f"STDOUT: {result.stdout}", 2)
        return None
    
    # Extract build ID from output (last line should be the build ID)
    output_lines = result.stdout.strip().split('\n')
    debug_print(f"Build output has {len(output_lines)} lines", 1)
    new_build_id = output_lines[-1].strip()
    debug_print(f"Extracted build ID: {new_build_id}", 1)
    
    # Verify it's a valid build ID (12 hex chars)
    if len(new_build_id) != 12 or not all(c in '0123456789abcdef' for c in new_build_id):
        debug_print(f"ERROR: Invalid build ID extracted: {new_build_id}", 1)
        debug_print(f"Full output (last 10 lines):", 1)
        for line in output_lines[-10:]:
            debug_print(f"  {line}", 2)
        return None
    
    print(f"✓ New build ID: {new_build_id}")
    return new_build_id

def register_scenario(scenario_file):
    """Register scenario and return scenario_id."""
    scenario_path = SHARED_ROOT / "examples" / "tickbot_composite_v1_scenarios_2024" / scenario_file
    debug_print(f"Registering scenario: {scenario_file}", 1)
    debug_print(f"Scenario path: {scenario_path}", 2)
    debug_print(f"Path exists: {scenario_path.exists()}", 2)
    
    if not scenario_path.exists():
        debug_print(f"WARNING: Scenario file not found: {scenario_path}", 1)
        return None
    
    debug_print("Running scenario-add command...", 2)
    result = subprocess.run(
        ["python3", str(REPO_ROOT / "run_cli.py"), "--artifacts-root", str(ARTIFACTS_ROOT), "scenario-add", "--file", str(scenario_path)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT
    )
    
    debug_print(f"Command return code: {result.returncode}", 2)
    if result.returncode != 0:
        debug_print(f"Note: Scenario may already be registered", 2)
        debug_print(f"STDERR: {result.stderr[:200]}", 2)
        # Try to extract from existing registry
        return None
    
    scenario_id = result.stdout.strip()
    debug_print(f"Scenario ID: {scenario_id}", 2)
    return scenario_id

def register_params(params):
    """Register parameters and return params_id."""
    import tempfile
    debug_print("Registering parameters...", 1)
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump(params, f, indent=2)
        temp_file = f.name
    
    debug_print(f"Created temp params file: {temp_file}", 2)
    
    try:
        debug_print("Running params-add command...", 2)
        result = subprocess.run(
            ["python3", str(REPO_ROOT / "run_cli.py"), "--artifacts-root", str(ARTIFACTS_ROOT), "params-add",
             "--strategy-id", STRATEGY_ID, "--file", temp_file],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT
        )
        
        debug_print(f"Command return code: {result.returncode}", 2)
        if result.returncode != 0:
            debug_print(f"ERROR: Failed to register params", 2)
            debug_print(f"STDERR: {result.stderr[:500]}", 2)
            return None
        
        params_id = result.stdout.strip()
        debug_print(f"Params ID: {params_id}", 2)
        return params_id
    finally:
        debug_print(f"Cleaning up temp file: {temp_file}", 2)
        Path(temp_file).unlink()

def run_job(build_id, params_id, scenario_id):
    """Run a job and return job_id."""
    debug_print("Running job...", 1)
    debug_print(f"  Build ID: {build_id}", 2)
    debug_print(f"  Params ID: {params_id}", 2)
    debug_print(f"  Scenario ID: {scenario_id}", 2)
    
    # Parse stdout for job_id - it may contain JSON events
    debug_print("Executing run-job command...", 2)
    start_time = time.time()
    result = subprocess.run(
        ["python3", str(REPO_ROOT / "run_cli.py"), "run-job",
         "--strategy-id", STRATEGY_ID,
         "--build-id", build_id,
         "--params-id", params_id,
         "--scenario-id", scenario_id,
         "--ctrader-bin", CTRADER_BIN,
         "--max-wait-minutes", "30"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT
    )
    cmd_time = time.time() - start_time
    debug_print(f"Command completed in {cmd_time:.1f}s, return code: {result.returncode}", 2)
    
    if result.returncode != 0:
        debug_print(f"ERROR: Job failed", 2)
        debug_print(f"STDERR: {result.stderr[:500]}", 2)
        debug_print(f"STDOUT: {result.stdout[:500]}", 2)
        return None
    
    # Extract job_id from output (may be JSON or plain text)
    output_lines = result.stdout.strip().split('\n')
    debug_print(f"Output has {len(output_lines)} lines", 2)
    
    job_id = None
    for line in output_lines:
        line = line.strip()
        if not line:
            continue
        # Try to parse as JSON
        if line.startswith('{'):
            try:
                event = json.loads(line)
                if event.get('event') == 'job_start' and 'job_id' in event:
                    job_id = event['job_id']
                    debug_print(f"Found job_id from JSON event: {job_id}", 2)
                    break
            except:
                pass
        # Or it might be plain text job_id
        elif len(line) == 16 and all(c in '0123456789abcdef' for c in line):
            job_id = line
            debug_print(f"Found job_id from plain text: {job_id}", 2)
            break
    
    if not job_id:
        debug_print(f"WARNING: Could not extract job_id from output", 2)
        debug_print(f"Last 5 lines of output:", 2)
        for line in output_lines[-5:]:
            debug_print(f"  {line}", 3)
        # Try last line as fallback
        if output_lines:
            job_id = output_lines[-1].strip()
            debug_print(f"Using last line as job_id: {job_id}", 2)
    
    return job_id

def parse_results(job_id):
    """Parse job results and extract metrics."""
    debug_print(f"Parsing results for job_id: {job_id}", 1)
    job_dir = ARTIFACTS_ROOT / "jobs" / job_id / "raw"
    report_json = job_dir / "report.json"
    
    debug_print(f"Report file path: {report_json}", 2)
    debug_print(f"Report file exists: {report_json.exists()}", 2)
    
    if not report_json.exists():
        debug_print(f"Report file does not exist!", 2)
        return None
    
    try:
        file_size = report_json.stat().st_size
        debug_print(f"Report file size: {file_size} bytes", 2)
    except:
        pass
    
    debug_print("Loading report JSON...", 2)
    try:
        with open(report_json) as f:
            report = json.load(f)
        debug_print(f"Report loaded successfully, keys: {list(report.keys())}", 2)
    except Exception as e:
        debug_print(f"Error loading report: {e}", 2)
        return None
    
    # Extract key metrics - cTrader report uses "main" for main metrics
    main = report.get("main", {})
    starting_balance = main.get("startingCapital", 10000)
    ending_balance = main.get("endingBalance", starting_balance)
    net_profit = main.get("netProfit", ending_balance - starting_balance)
    roi = main.get("roi", (net_profit / starting_balance * 100) if starting_balance > 0 else 0)
    
    # Get trade statistics (can be dict with 'all', 'long', 'short' or just a number)
    trade_stats = report.get("tradeStatistics", {})
    total_trades_val = trade_stats.get("totalTrades", 0)
    if isinstance(total_trades_val, dict):
        total_trades = total_trades_val.get("all", 0)
    else:
        total_trades = total_trades_val
    
    winning_trades_val = trade_stats.get("winningTrades", 0)
    if isinstance(winning_trades_val, dict):
        winning_trades = winning_trades_val.get("all", 0)
    else:
        winning_trades = winning_trades_val
    
    win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0
    
    return {
        "roi": roi,
        "net_profit": net_profit,
        "ending_balance": ending_balance,
        "starting_balance": starting_balance,
        "total_trades": total_trades,
        "win_rate": win_rate
    }

def main():
    global test_cases
    
    print("="*80)
    print("TESTING FIXES: Comparing Old vs New Code Results")
    print("="*80)
    print()
    
    # Load test cases
    debug_print("Loading test cases from previous results...", 0)
    test_cases = load_test_cases()
    print(f"Loaded {len(test_cases)} test cases from previous results")
    for i, tc in enumerate(test_cases, 1):
        print(f"  {i}. {tc['name']} - Old ROI: {tc['old_result']['roi']:.2f}%")
        debug_print(f"  Test case {i}: scenario_id={tc.get('scenario_id')}, scenario_file={tc['scenario_file']}", 1)
    print()
    
    # Build new code
    new_build_id = build_new_code()
    if not new_build_id:
        print("ERROR: Failed to build new code")
        return 1
    
    print()
    print("="*80)
    print("STEP 2: Running test cases...")
    print("="*80)
    print()
    
    results = []
    
    for i, test_case in enumerate(test_cases, 1):
        print(f"\n{'='*80}")
        print(f"Test Case {i}/5: {test_case['name']}")
        print(f"{'='*80}")
        debug_print(f"Starting test case {i}/5", 0)
        
        # Old result should already be loaded
        if test_case['old_result'] is None:
            debug_print(f"⚠ No old result for {test_case['scenario_file']}", 1)
            continue
        
        debug_print(f"Old result: ROI={test_case['old_result']['roi']:.2f}%", 1)
        
        # Register scenario
        scenario_id = test_case.get('scenario_id')
        debug_print(f"Scenario ID from test case: {scenario_id}", 1)
        if not scenario_id:
            debug_print("Scenario ID not provided, registering...", 1)
            scenario_id = register_scenario(test_case['scenario_file'])
            if not scenario_id:
                debug_print(f"⚠ Could not register scenario", 1)
                continue
        
        # Register params
        debug_print("Registering parameters...", 1)
        params_id = register_params(test_case['params'])
        if not params_id:
            debug_print(f"⚠ Could not register params", 1)
            continue
        
        print(f"  Scenario ID: {scenario_id}")
        print(f"  Params ID: {params_id}")
        
        # Run job with new code
        print(f"  Running job with new build ({new_build_id})...")
        debug_print(f"Calling run_job()...", 1)
        job_id = run_job(new_build_id, params_id, scenario_id)
        if not job_id:
            debug_print(f"✗ Job failed - no job_id returned", 1)
            continue
        
        debug_print(f"Job started successfully, job_id: {job_id}", 1)
        
        print(f"  Job ID: {job_id}")
        debug_print(f"Job directory: {REPO_ROOT / 'artifacts' / 'jobs' / job_id}", 1)
        
        # Wait for job to complete
        max_wait = 30 * 60  # 30 minutes
        waited = 0
        report_file = ARTIFACTS_ROOT / "jobs" / job_id / "raw" / "report.json"
        debug_print(f"Waiting for report file: {report_file}", 1)
        debug_print(f"Report file exists: {report_file.exists()}", 2)
        
        print(f"  Waiting for completion...")
        last_status = None
        while waited < max_wait:
            # Check if job directory exists
            job_dir = report_file.parent
            if not job_dir.exists():
                debug_print(f"Job directory doesn't exist yet: {job_dir}", 2)
            else:
                debug_print(f"Job directory exists, checking for report.json...", 2)
            
            if report_file.exists():
                # Double-check file is complete (not empty)
                try:
                    file_size = report_file.stat().st_size
                    debug_print(f"Report file found, size: {file_size} bytes", 2)
                    if file_size > 100:
                        debug_print(f"Report file is complete!", 2)
                        break
                    else:
                        debug_print(f"Report file too small, waiting...", 2)
                except Exception as e:
                    debug_print(f"Error checking file size: {e}", 2)
            
            # Check for .RUN.OK marker
            run_ok = job_dir / ".RUN.OK"
            if run_ok.exists():
                debug_print(f"Found .RUN.OK marker", 2)
            
            # Check for other status files
            run_start = job_dir / ".RUN.START"
            if run_start.exists() and last_status != "started":
                debug_print(f"Found .RUN.START marker - job is running", 2)
                last_status = "started"
            
            time.sleep(5)
            waited += 5
            if waited % 30 == 0:
                elapsed_min = waited // 60
                elapsed_sec = waited % 60
                print(f"    ... still waiting ({elapsed_min}m {elapsed_sec}s)")
                debug_print(f"Still waiting... ({waited}s / {max_wait}s)", 2)
                debug_print(f"Report file exists: {report_file.exists()}", 3)
                if report_file.exists():
                    try:
                        debug_print(f"Report file size: {report_file.stat().st_size} bytes", 3)
                    except:
                        pass
        
        if not report_file.exists():
            debug_print(f"⚠ Report file not found after {max_wait}s", 1)
            debug_print(f"Checking job directory contents...", 2)
            if job_dir.exists():
                for item in job_dir.iterdir():
                    debug_print(f"  {item.name}", 3)
            continue
        
        debug_print(f"Report file found! Parsing results...", 1)
        
        # Parse results
        debug_print("Parsing results...", 1)
        new_result = parse_results(job_id)
        if not new_result:
            debug_print(f"✗ Could not parse results", 1)
            debug_print(f"Checking report file...", 2)
            if report_file.exists():
                try:
                    with open(report_file) as f:
                        report = json.load(f)
                    debug_print(f"Report loaded, keys: {list(report.keys())}", 2)
                except Exception as e:
                    debug_print(f"Error loading report: {e}", 2)
            continue
        
        debug_print(f"Results parsed successfully", 1)
        
        # Compare
        old = test_case['old_result']
        results.append({
            "test_case": test_case['name'],
            "old": old,
            "new": new_result,
            "diff": {
                "roi": new_result['roi'] - old['roi'],
                "net_profit": new_result['net_profit'] - old['net_profit'],
                "ending_balance": new_result['ending_balance'] - old['ending_balance']
            }
        })
        
        print(f"  ✓ Results:")
        print(f"    Old ROI: {old['roi']:.2f}%")
        print(f"    New ROI: {new_result['roi']:.2f}%")
        print(f"    Diff: {new_result['roi'] - old['roi']:+.2f}%")
    
    # Summary
    print()
    print("="*80)
    print("SUMMARY")
    print("="*80)
    print()
    
    if not results:
        print("No results to compare")
        return 1
    
    print(f"{'Test Case':<50} {'Old ROI':>10} {'New ROI':>10} {'Diff':>10} {'Status':>10}")
    print("-" * 90)
    
    for r in results:
        diff = r['diff']['roi']
        status = "✓ Better" if diff > 0 else "✗ Worse" if diff < 0 else "= Same"
        print(f"{r['test_case']:<50} {r['old']['roi']:>10.2f}% {r['new']['roi']:>10.2f}% {diff:>+10.2f}% {status:>10}")
    
    # Save results
    output_file = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_fixes_comparison.json"
    with open(output_file, 'w') as f:
        json.dump(results, f, indent=2)
    
    print()
    print(f"Results saved to: {output_file}")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())

