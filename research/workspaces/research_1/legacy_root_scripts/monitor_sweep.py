#!/usr/bin/env python3
"""Monitor the progress of the full parameter sweep."""
import json
import time
from pathlib import Path
from datetime import datetime, timedelta

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS_ROOT = WORKSPACE_ROOT / "artifacts"

RESULTS_FILE = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_full_sweep_2024.json"
JOBS_DIR = ARTIFACTS_ROOT / "jobs"
LOG_FILE = Path("/tmp/full_sweep_2024.log")

def count_completed_jobs():
    """Count how many jobs have completed reports."""
    return len(list(JOBS_DIR.glob("*/raw/report.json")))

def get_latest_results():
    """Get results from the results file if it exists."""
    if RESULTS_FILE.exists():
        try:
            with open(RESULTS_FILE) as f:
                return json.load(f)
        except:
            return []
    return []

def get_recent_jobs(limit=10):
    """Get the most recently completed jobs."""
    jobs = []
    for job_dir in sorted(JOBS_DIR.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
        if not job_dir.is_dir():
            continue
        report_path = job_dir / "raw" / "report.json"
        if report_path.exists():
            try:
                with open(report_path) as f:
                    data = json.load(f)
                    main = data['main']
                    jobs.append({
                        'job_id': job_dir.name,
                        'roi': main['roi'],
                        'net_profit': main['netProfit'],
                        'timestamp': datetime.fromtimestamp(job_dir.stat().st_mtime)
                    })
            except:
                pass
    return jobs

def estimate_remaining_time(completed, total, start_time):
    """Estimate remaining time based on current progress."""
    if completed == 0:
        return None
    
    elapsed = time.time() - start_time
    avg_time_per_job = elapsed / completed
    remaining_jobs = total - completed
    remaining_seconds = avg_time_per_job * remaining_jobs
    
    return timedelta(seconds=int(remaining_seconds))

def main():
    print("="*80)
    print("PARAMETER SWEEP MONITOR")
    print("="*80)
    print()
    
    total_jobs = 480  # 20 variations × 24 scenarios
    start_time = time.time()
    
    try:
        while True:
            # Clear screen (works on most terminals)
            print("\033[2J\033[H", end="")
            
            print("="*80)
            print("PARAMETER SWEEP MONITOR - " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            print("="*80)
            print()
            
            # Progress
            completed = count_completed_jobs()
            progress_pct = (completed / total_jobs) * 100
            bar_width = 50
            filled = int(bar_width * progress_pct / 100)
            bar = "█" * filled + "░" * (bar_width - filled)
            
            print(f"Progress: [{bar}] {completed}/{total_jobs} ({progress_pct:.1f}%)")
            print()
            
            # Time estimates
            elapsed = time.time() - start_time
            elapsed_str = str(timedelta(seconds=int(elapsed)))
            remaining = estimate_remaining_time(completed, total_jobs, start_time)
            
            print(f"Elapsed: {elapsed_str}")
            if remaining:
                print(f"Estimated remaining: {remaining}")
                if completed > 0:
                    avg_time = elapsed / completed
                    print(f"Average time per job: {avg_time:.1f} seconds")
            print()
            
            # Recent results
            results = get_latest_results()
            if results:
                valid_results = [r for r in results if 'roi' in r]
                if valid_results:
                    print("="*80)
                    print("TOP 5 PERFORMERS SO FAR")
                    print("="*80)
                    print()
                    
                    top_results = sorted(valid_results, key=lambda x: x['roi'], reverse=True)[:5]
                    for i, r in enumerate(top_results, 1):
                        print(f"{i}. ROI: {r['roi']:7.2f}% | Net: {r['net_profit']:8.2f} | "
                              f"Var {r['variation']:2d} × {r['scenario']}")
                    print()
            
            # Recent jobs
            recent = get_recent_jobs(5)
            if recent:
                print("="*80)
                print("MOST RECENT JOBS")
                print("="*80)
                print()
                for job in recent:
                    time_ago = datetime.now() - job['timestamp']
                    print(f"Job {job['job_id'][:12]}... | ROI: {job['roi']:7.2f}% | "
                          f"{time_ago.seconds}s ago")
                print()
            
            # Check if log file exists and show last few lines
            if LOG_FILE.exists():
                try:
                    with open(LOG_FILE, 'r') as f:
                        lines = f.readlines()
                        if lines:
                            print("="*80)
                            print("RECENT LOG OUTPUT (last 3 lines)")
                            print("="*80)
                            for line in lines[-3:]:
                                print(line.rstrip())
                            print()
                except:
                    pass
            
            print("="*80)
            print("Press Ctrl+C to stop monitoring")
            print("="*80)
            
            time.sleep(5)  # Update every 5 seconds
            
    except KeyboardInterrupt:
        print("\n\nMonitoring stopped.")
        print(f"\nFinal count: {count_completed_jobs()}/{total_jobs} jobs completed")

if __name__ == "__main__":
    main()

