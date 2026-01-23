#!/usr/bin/env python3
"""Run parameter sweep sequentially, checking results after each run."""
import json
import subprocess
import sys
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = WORKSPACE_ROOT.parents[3]
ARTIFACTS_ROOT = WORKSPACE_ROOT / "artifacts"
SHARED_ROOT = REPO_ROOT / "research" / "shared"

SWEEP_FILE = SHARED_ROOT / "examples" / "tickbot_composite_v1_sweep_random.jsonl"
STRATEGY_ID = "tickbot_composite_v1"
BUILD_ID = "44a47eb5be36"
SCENARIO_ID = "dbcc3cb5ee65"
CTRADER_BIN = "/Applications/cTrader.app/Contents/MacOS/cTrader.Mac"
ALGO_PATH = ARTIFACTS_ROOT / "builds" / STRATEGY_ID / BUILD_ID / "tickbot_composite_v1.algo"

results = []

# Read all variations
with open(SWEEP_FILE) as f:
    variations = [json.loads(l.strip()) for l in f if l.strip()]

print(f"Running {len(variations)} variations sequentially...\n")

for i, params in enumerate(variations, 1):
    print(f"\n{'='*60}")
    print(f"Variation {i}/{len(variations)}")
    print(f"BaseTicks={params['BaseTicks']}, HorizonWeights={params['HorizonWeights']}, "
          f"EntryThreshold={params['EntryThreshold']}, SlAtrK={params['SlAtrK']}, TpAtrK={params['TpAtrK']}")
    print(f"{'='*60}\n")
    
    # Write temp params file
    temp_params = REPO_ROOT / f"/tmp/var{i}_params.json"
    with open(temp_params, 'w') as f:
        json.dump(params, f, indent=2)
    
    # Register params
    result = subprocess.run(
        ["python3", str(REPO_ROOT / "run_cli.py"), "--artifacts-root", str(ARTIFACTS_ROOT), "params-add",
         "--strategy-id", STRATEGY_ID, "--file", str(temp_params)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT
    )
    if result.returncode != 0:
        print(f"ERROR: Failed to register params: {result.stderr}")
        continue
    params_id = result.stdout.strip()
    
    # Run job
    print(f"Running job with params_id={params_id}...")
    result = subprocess.run(
        ["python3", str(REPO_ROOT / "run_cli.py"), "--artifacts-root", str(ARTIFACTS_ROOT), "run-job",
         "--strategy-id", STRATEGY_ID,
         "--build-id", BUILD_ID,
         "--params-id", params_id,
         "--scenario-id", SCENARIO_ID,
         "--ctrader-bin", CTRADER_BIN,
         "--algo", str(ALGO_PATH)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT
    )
    
    if result.returncode != 0:
        print(f"ERROR: Job failed: {result.stderr}")
        results.append({
            "variation": i,
            "params": params,
            "job_id": None,
            "error": result.stderr
        })
        continue
    
    # Extract job_id from output (it's on a line by itself after JSON)
    job_id = None
    lines = result.stdout.strip().split('\n')
    for line in lines:
        line = line.strip()
        if line and not line.startswith('{') and not line.startswith('"'):
            # Check if it looks like a job_id (hex string)
            if len(line) >= 8 and all(c in '0123456789abcdef' for c in line.lower()):
                job_id = line
                break
    
    # Also try parsing JSON output
    if not job_id:
        for line in lines:
            if line.startswith('{'):
                try:
                    data = json.loads(line)
                    if 'job_id' in data:
                        job_id = data['job_id']
                        break
                except:
                    pass
    
    if not job_id:
        print(f"WARNING: Could not extract job_id from output:")
        print(result.stdout)
        continue
    
    print(f"Job completed: {job_id}")
    
    # Wait a moment for files to be written
    import time
    time.sleep(2)
    
    # Check results
    report_path = ARTIFACTS_ROOT / "jobs" / job_id / "raw" / "report.json"
    if report_path.exists():
        with open(report_path) as f:
            report_data = json.load(f)
            main = report_data['main']
            roi = main['roi']
            net_profit = main['netProfit']
            ending_balance = main['endingBalance']
            
            print(f"\nResults:")
            print(f"  ROI: {roi:.2f}%")
            print(f"  Net Profit: {net_profit:.2f}")
            print(f"  Ending Balance: {ending_balance:.2f}")
            
            results.append({
                "variation": i,
                "params": params,
                "job_id": job_id,
                "roi": roi,
                "net_profit": net_profit,
                "ending_balance": ending_balance
            })
    else:
        print("WARNING: Report file not found")
        results.append({
            "variation": i,
            "params": params,
            "job_id": job_id,
            "error": "Report not found"
        })

# Print summary
print(f"\n\n{'='*60}")
print("SUMMARY")
print(f"{'='*60}\n")

results.sort(key=lambda x: x.get('roi', -999) if 'roi' in x else -999, reverse=True)

print("Ranked by ROI:")
for i, r in enumerate(results, 1):
    if 'roi' in r:
        print(f"{i}. Variation {r['variation']}: ROI={r['roi']:.2f}%, "
              f"Net Profit={r['net_profit']:.2f}, Job ID={r['job_id']}")
        print(f"   Params: BaseTicks={r['params']['BaseTicks']}, "
              f"HorizonWeights={r['params']['HorizonWeights']}, "
              f"EntryThreshold={r['params']['EntryThreshold']}, "
              f"SlAtrK={r['params']['SlAtrK']}, TpAtrK={r['params']['TpAtrK']}")
    else:
        print(f"{i}. Variation {r['variation']}: ERROR - {r.get('error', 'Unknown')}")

# Save results to file
results_file = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_sweep_results.json"
results_file.parent.mkdir(parents=True, exist_ok=True)
with open(results_file, 'w') as f:
    json.dump(results, f, indent=2)
print(f"\nResults saved to: {results_file}")

