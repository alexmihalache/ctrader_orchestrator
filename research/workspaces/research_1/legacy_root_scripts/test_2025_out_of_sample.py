#!/usr/bin/env python3
"""Test best configurations on 2025 out-of-sample data."""
import json
import subprocess
import time
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = WORKSPACE_ROOT.parents[3]
ARTIFACTS_ROOT = WORKSPACE_ROOT / "artifacts"
SHARED_ROOT = REPO_ROOT / "research" / "shared"

CONFIGS_FILE = SHARED_ROOT / "examples" / "tickbot_composite_v1_best_configs_2025.jsonl"
SCENARIO_DIR = SHARED_ROOT / "examples" / "tickbot_composite_v1_scenarios_2025"
STRATEGY_ID = "tickbot_composite_v1"
BUILD_ID = "44a47eb5be36"
CTRADER_BIN = "/Applications/cTrader.app/Contents/MacOS/cTrader.Mac"
ALGO_PATH = ARTIFACTS_ROOT / "builds" / STRATEGY_ID / BUILD_ID / "tickbot_composite_v1.algo"

# Read best configurations
with open(CONFIGS_FILE) as f:
    configs = [json.loads(l.strip()) for l in f if l.strip()]

# Get all scenario files
scenario_files = sorted(SCENARIO_DIR.glob("scenario_*.json"))

print(f"Testing {len(configs)} best configurations")
print(f"Across {len(scenario_files)} scenarios (2025 out-of-sample)")
print(f"Total jobs: {len(configs) * len(scenario_files)}")
print()

# Register all scenarios first
scenario_ids = {}
print("Registering 2025 scenarios...")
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
    else:
        # May already exist
        print(f"  Note: {scenario_file.name} may already be registered")

print(f"Ready to test {len(scenario_ids)} scenarios\n")
print("="*80)

all_results = []
total_jobs = len(configs) * len(scenario_ids)
completed = 0

# Run each config against each scenario
for config_idx, config in enumerate(configs, 1):
    config_name = f"Config{config_idx}"
    print(f"\n{'='*80}")
    print(f"{config_name}: BaseTicks={config['BaseTicks']}, "
          f"HorizonWeights={config['HorizonWeights']}, "
          f"EntryThreshold={config['EntryThreshold']}")
    print(f"{'='*80}\n")
    
    # Write temp params file
    temp_params = REPO_ROOT / f"/tmp/config{config_idx}_2025.json"
    with open(temp_params, 'w') as f:
        json.dump(config, f, indent=2)
    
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
        print(f"[{completed}/{total_jobs}] {config_name} × {scen_file}")
        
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
            print(f"  ERROR: {result.stderr[:100]}")
            all_results.append({
                "config": config_idx,
                "config_name": config_name,
                "scenario": scen_file,
                "job_id": None,
                "error": result.stderr[:200]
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
        
        print(f"  Job: {job_id}")
        time.sleep(2)  # Wait for files
        
        # Check results
        report_path = ARTIFACTS_ROOT / "jobs" / job_id / "raw" / "report.json"
        if report_path.exists():
            with open(report_path) as f:
                report_data = json.load(f)
                main = report_data['main']
                roi = main['roi']
                net_profit = main['netProfit']
                
                print(f"  Results: ROI={roi:.2f}%, Net={net_profit:.2f}")
                
                all_results.append({
                    "config": config_idx,
                    "config_name": config_name,
                    "scenario": scen_file,
                    "scenario_id": scenario_id,
                    "params": config,
                    "job_id": job_id,
                    "roi": roi,
                    "net_profit": net_profit,
                    "ending_balance": main['endingBalance'],
                    "starting_capital": main['startingCapital']
                })
        else:
            print(f"  WARNING: Report not found")

# Save results
results_file = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_2025_out_of_sample.json"
results_file.parent.mkdir(parents=True, exist_ok=True)
with open(results_file, 'w') as f:
    json.dump(all_results, f, indent=2)

print(f"\n\n{'='*80}")
print("2025 OUT-OF-SAMPLE TEST COMPLETE")
print(f"{'='*80}\n")
print(f"Total jobs run: {completed}/{total_jobs}")
print(f"Results saved to: {results_file}")

# Generate summary
valid_results = [r for r in all_results if 'roi' in r]
if valid_results:
    rois = [r['roi'] for r in valid_results]
    import statistics
    
    print(f"\n{'='*80}")
    print("2025 PERFORMANCE SUMMARY")
    print(f"{'='*80}\n")
    print(f"Valid results: {len(valid_results)}")
    print(f"Average ROI: {statistics.mean(rois):.2f}%")
    print(f"Median ROI: {statistics.median(rois):.2f}%")
    print(f"Best ROI: {max(rois):.2f}%")
    print(f"Worst ROI: {min(rois):.2f}%")
    positive_count = sum(1 for r in rois if r > 0)
    print(f"Positive ROI: {positive_count}/{len(rois)} ({positive_count*100/len(rois):.1f}%)")
    
    # By configuration
    print(f"\n{'='*80}")
    print("PERFORMANCE BY CONFIGURATION")
    print(f"{'='*80}\n")
    
    config_performance = {}
    for result in valid_results:
        config_name = result['config_name']
        if config_name not in config_performance:
            config_performance[config_name] = []
        config_performance[config_name].append(result['roi'])
    
    for config_name in sorted(config_performance.keys()):
        rois = config_performance[config_name]
        print(f"{config_name}:")
        print(f"  Avg ROI: {statistics.mean(rois):.2f}%")
        print(f"  Median: {statistics.median(rois):.2f}%")
        print(f"  Positive: {sum(1 for r in rois if r > 0)}/{len(rois)}")
        print()

