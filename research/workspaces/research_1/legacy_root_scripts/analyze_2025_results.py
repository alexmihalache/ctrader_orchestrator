#!/usr/bin/env python3
"""Analyze 2025 out-of-sample test results and compare to 2024 findings."""
import json
import statistics
from collections import defaultdict
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
RESULTS_2025 = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_2025_out_of_sample.json"
RESULTS_2024 = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_full_sweep_2024.json"

def parse_scenario_name(scenario_name):
    """Extract month and period from scenario name."""
    import re
    match = re.search(r'scenario_(\w+)_(\d+)_202(\d)', scenario_name)
    if match:
        month_name = match.group(1)
        period_num = int(match.group(2))
        year = int(match.group(3))
        month_map = {
            'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
            'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
        }
        month = month_map.get(month_name.lower(), 0)
        half = 1 if period_num % 2 == 1 else 2
        return month, half, year
    return None, None, None

def analyze_2025_results():
    """Analyze 2025 out-of-sample results."""
    if not RESULTS_2025.exists():
        print(f"Results file not found: {RESULTS_2025}")
        print("Waiting for tests to complete...")
        return None
    
    with open(RESULTS_2025) as f:
        results_2025 = json.load(f)
    
    valid_results = [r for r in results_2025 if 'roi' in r]
    
    if not valid_results:
        print("No valid results found yet")
        return None
    
    print("="*80)
    print("2025 OUT-OF-SAMPLE TEST RESULTS")
    print("="*80)
    print()
    
    rois = [r['roi'] for r in valid_results]
    
    print(f"Total Results: {len(valid_results)}")
    print(f"Average ROI: {statistics.mean(rois):.2f}%")
    print(f"Median ROI: {statistics.median(rois):.2f}%")
    print(f"Best ROI: {max(rois):.2f}%")
    print(f"Worst ROI: {min(rois):.2f}%")
    print(f"Standard Deviation: {statistics.stdev(rois):.2f}%")
    positive_count = sum(1 for r in rois if r > 0)
    print(f"Positive ROI: {positive_count}/{len(rois)} ({positive_count*100/len(rois):.1f}%)")
    print()
    
    # By configuration
    print("="*80)
    print("PERFORMANCE BY CONFIGURATION")
    print("="*80)
    print()
    
    config_performance = defaultdict(list)
    for result in valid_results:
        config_name = result.get('config_name', f"Config{result.get('config', '?')}")
        config_performance[config_name].append(result['roi'])
    
    config_stats = []
    for config_name, rois in config_performance.items():
        config_stats.append({
            'name': config_name,
            'avg_roi': statistics.mean(rois),
            'median_roi': statistics.median(rois),
            'count': len(rois),
            'positive': sum(1 for r in rois if r > 0),
            'best': max(rois),
            'worst': min(rois)
        })
    
    config_stats.sort(key=lambda x: x['avg_roi'], reverse=True)
    
    print(f"{'Config':<15} {'Avg ROI':>10} {'Median':>10} {'Best':>10} {'Worst':>10} {'Positive':>10}")
    print("-" * 80)
    for stat in config_stats:
        print(f"{stat['name']:<15} {stat['avg_roi']:>10.2f}% {stat['median_roi']:>10.2f}% "
              f"{stat['best']:>10.2f}% {stat['worst']:>10.2f}% {stat['positive']:>6}/{stat['count']}")
    print()
    
    # By period
    print("="*80)
    print("PERFORMANCE BY MARKET PERIOD (2025)")
    print("="*80)
    print()
    
    period_performance = defaultdict(list)
    for result in valid_results:
        month, half, year = parse_scenario_name(result['scenario'])
        if month:
            period_key = f"{month:02d}H{half}"
            period_performance[period_key].append(result['roi'])
    
    month_names = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    
    period_stats = []
    for period_key, rois in sorted(period_performance.items()):
        month = int(period_key[:2])
        half = int(period_key[-1])
        period_name = f"{month_names[month]} H{half}"
        period_stats.append({
            'period': period_name,
            'month': month,
            'half': half,
            'avg_roi': statistics.mean(rois),
            'median_roi': statistics.median(rois),
            'count': len(rois),
            'positive': sum(1 for r in rois if r > 0)
        })
    
    period_stats.sort(key=lambda x: x['avg_roi'], reverse=True)
    
    print(f"{'Period':<12} {'Avg ROI':>10} {'Median':>10} {'Best':>10} {'Worst':>10} {'Positive':>10}")
    print("-" * 80)
    for stat in period_stats:
        rois = period_performance[f"{stat['month']:02d}H{stat['half']}"]
        print(f"{stat['period']:<12} {stat['avg_roi']:>10.2f}% {stat['median_roi']:>10.2f}% "
              f"{max(rois):>10.2f}% {min(rois):>10.2f}% {stat['positive']:>6}/{stat['count']}")
    print()
    
    # Compare to 2024
    if RESULTS_2024.exists():
        with open(RESULTS_2024) as f:
            results_2024 = json.load(f)
        
        valid_2024 = [r for r in results_2024 if 'roi' in r]
        rois_2024 = [r['roi'] for r in valid_2024]
        
        print("="*80)
        print("COMPARISON: 2024 vs 2025")
        print("="*80)
        print()
        print(f"{'Metric':<25} {'2024':>15} {'2025':>15} {'Change':>15}")
        print("-" * 70)
        avg_2024 = statistics.mean(rois_2024)
        avg_2025 = statistics.mean(rois)
        med_2024 = statistics.median(rois_2024)
        med_2025 = statistics.median(rois)
        best_2024 = max(rois_2024)
        best_2025 = max(rois)
        worst_2024 = min(rois_2024)
        worst_2025 = min(rois)
        
        print(f"{'Average ROI':<25} {avg_2024:>15.2f}% {avg_2025:>15.2f}% "
              f"{avg_2025 - avg_2024:>+15.2f}%")
        print(f"{'Median ROI':<25} {med_2024:>15.2f}% {med_2025:>15.2f}% "
              f"{med_2025 - med_2024:>+15.2f}%")
        print(f"{'Best ROI':<25} {best_2024:>15.2f}% {best_2025:>15.2f}% "
              f"{best_2025 - best_2024:>+15.2f}%")
        print(f"{'Worst ROI':<25} {worst_2024:>15.2f}% {worst_2025:>15.2f}% "
              f"{worst_2025 - worst_2024:>+15.2f}%")
        pos_2024 = sum(1 for r in rois_2024 if r > 0)
        pos_pct_2024 = pos_2024 * 100 / len(rois_2024) if rois_2024 else 0
        pos_pct_2025 = positive_count * 100 / len(rois) if rois else 0
        print(f"{'Positive ROI %':<25} {pos_pct_2024:>15.1f}% {pos_pct_2025:>15.1f}% "
              f"{pos_pct_2025 - pos_pct_2024:>+15.1f}%")
        print()
    
    # Top performers
    print("="*80)
    print("TOP 10 PERFORMING COMBINATIONS (2025)")
    print("="*80)
    print()
    
    valid_results.sort(key=lambda x: x['roi'], reverse=True)
    
    print(f"{'Rank':<6} {'ROI':>10} {'Config':<15} {'Scenario':<25}")
    print("-" * 60)
    for i, result in enumerate(valid_results[:10], 1):
        config_name = result.get('config_name', f"Config{result.get('config', '?')}")
        print(f"{i:<6} {result['roi']:>10.2f}% {config_name:<15} {result['scenario']:<25}")
    
    return {
        'total_results': len(valid_results),
        'avg_roi': statistics.mean(rois),
        'median_roi': statistics.median(rois),
        'best_roi': max(rois),
        'worst_roi': min(rois),
        'positive_count': positive_count,
        'positive_pct': positive_count*100/len(rois),
        'config_stats': config_stats,
        'period_stats': period_stats
    }

if __name__ == "__main__":
    result = analyze_2025_results()
    if result:
        # Save summary
        summary_file = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_2025_summary.json"
        with open(summary_file, 'w') as f:
            json.dump(result, f, indent=2)
        print(f"\nSummary saved to: {summary_file}")

