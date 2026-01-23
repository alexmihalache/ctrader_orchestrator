#!/usr/bin/env python3
"""Run full parameter sweep across all 2024 scenarios sequentially."""
import json
import subprocess
import sys
import time
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = WORKSPACE_ROOT.parents[3]
ARTIFACTS_ROOT = WORKSPACE_ROOT / "artifacts"
SHARED_ROOT = REPO_ROOT / "research" / "shared"

SWEEP_FILE = SHARED_ROOT / "examples" / "tickbot_composite_v1_sweep_extended.jsonl"
SCENARIO_DIR = SHARED_ROOT / "examples" / "tickbot_composite_v1_scenarios_2024"
STRATEGY_ID = "tickbot_composite_v1"
BUILD_ID = "44a47eb5be36"
CTRADER_BIN = "/Applications/cTrader.app/Contents/MacOS/cTrader.Mac"
ALGO_PATH = ARTIFACTS_ROOT / "builds" / STRATEGY_ID / BUILD_ID / "tickbot_composite_v1.algo"

# Read all parameter variations
with open(SWEEP_FILE) as f:
    variations = [json.loads(l.strip()) for l in f if l.strip()]

# Get all scenario files
scenario_files = sorted(SCENARIO_DIR.glob("scenario_*.json"))

print(f"Found {len(variations)} parameter variations")
print(f"Found {len(scenario_files)} scenarios")
print(f"Total jobs to run: {len(variations) * len(scenario_files)}")
print(f"\nThis will take a while... Starting now.\n")

all_results = []
total_jobs = len(variations) * len(scenario_files)
completed = 0

# Register all scenarios first
scenario_ids = {}
print("Registering scenarios...")
for scenario_file in scenario_files:
    result = subprocess.run(
        ["python3", str(REPO_ROOT / "run_cli.py"), "--artifacts-root", str(ARTIFACTS_ROOT), "scenario-add", "--file", str(scenario_file)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT
    )
    if result.returncode == 0:
        scenario_id = result.stdout.strip()
        scenario_ids[scenario_file.name] = scenario_id
        print(f"  Registered {scenario_file.name}: {scenario_id}")
    else:
        print(f"  ERROR registering {scenario_file.name}: {result.stderr}")

print(f"\nRegistered {len(scenario_ids)} scenarios\n")
print("="*80)

# Run each variation against each scenario
for var_idx, params in enumerate(variations, 1):
    print(f"\n{'='*80}")
    print(f"PARAMETER VARIATION {var_idx}/{len(variations)}")
    print(f"BaseTicks={params['BaseTicks']}, HorizonWeights={params['HorizonWeights']}, "
          f"EntryThreshold={params['EntryThreshold']}, SlAtrK={params['SlAtrK']}, TpAtrK={params['TpAtrK']}")
    print(f"{'='*80}\n")
    
    # Write temp params file
    temp_params = REPO_ROOT / f"/tmp/var{var_idx}_params.json"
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
    
    # Run against each scenario
    for scen_file, scenario_id in scenario_ids.items():
        completed += 1
        print(f"\n[{completed}/{total_jobs}] Running: Var {var_idx} × {scen_file}")
        
        # Run job
        result = subprocess.run(
            ["python3", str(REPO_ROOT / "run_cli.py"), "--artifacts-root", str(ARTIFACTS_ROOT), "run-job",
             "--strategy-id", STRATEGY_ID,
             "--build-id", BUILD_ID,
             "--params-id", params_id,
             "--scenario-id", scenario_id,
             "--ctrader-bin", CTRADER_BIN,
             "--algo", str(ALGO_PATH)],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT
        )
        
        if result.returncode != 0:
            print(f"  ERROR: Job failed: {result.stderr}")
            all_results.append({
                "variation": var_idx,
                "scenario": scen_file,
                "params": params,
                "job_id": None,
                "error": result.stderr
            })
            continue
        
        # Extract job_id
        job_id = None
        lines = result.stdout.strip().split('\n')
        for line in lines:
            line = line.strip()
            if line and not line.startswith('{') and not line.startswith('"'):
                if len(line) >= 8 and all(c in '0123456789abcdef' for c in line.lower()):
                    job_id = line
                    break
        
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
            print(f"  WARNING: Could not extract job_id")
            continue
        
        print(f"  Job completed: {job_id}")
        
        # Wait for files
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
                
                print(f"  Results: ROI={roi:.2f}%, Net Profit={net_profit:.2f}")
                
                all_results.append({
                    "variation": var_idx,
                    "scenario": scen_file,
                    "scenario_id": scenario_id,
                    "params": params,
                    "job_id": job_id,
                    "roi": roi,
                    "net_profit": net_profit,
                    "ending_balance": ending_balance,
                    "starting_capital": main['startingCapital']
                })
        else:
            print(f"  WARNING: Report file not found")
            all_results.append({
                "variation": var_idx,
                "scenario": scen_file,
                "params": params,
                "job_id": job_id,
                "error": "Report not found"
            })

# Save results
results_file = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_full_sweep_2024.json"
results_file.parent.mkdir(parents=True, exist_ok=True)
with open(results_file, 'w') as f:
    json.dump(all_results, f, indent=2)

print(f"\n\n{'='*80}")
print("SWEEP COMPLETE")
print(f"{'='*80}\n")
print(f"Total jobs run: {completed}/{total_jobs}")
print(f"Results saved to: {results_file}")

# Generate summary
print(f"\n{'='*80}")
print("TOP 10 PERFORMING COMBINATIONS")
print(f"{'='*80}\n")

valid_results = [r for r in all_results if 'roi' in r]
valid_results.sort(key=lambda x: x['roi'], reverse=True)

for i, r in enumerate(valid_results[:10], 1):
    print(f"{i}. ROI: {r['roi']:.2f}% | Net: {r['net_profit']:.2f}")
    print(f"   Variation {r['variation']} × {r['scenario']}")
    print(f"   Job ID: {r['job_id']}")
    print(f"   Params: BaseTicks={r['params']['BaseTicks']}, "
          f"HorizonWeights={r['params']['HorizonWeights']}, "
          f"EntryThreshold={r['params']['EntryThreshold']}")
    print()

