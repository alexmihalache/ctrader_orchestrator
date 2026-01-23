#!/usr/bin/env python3
"""Comprehensive analysis of parameter sweep results."""
import json
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import re

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
RESULTS_FILE = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_full_sweep_2024.json"

def parse_scenario_name(scenario_name):
    """Extract month and period from scenario name."""
    # scenario_jan_01_2024.json -> (1, 1) for January, first half
    match = re.search(r'scenario_(\w+)_(\d+)_2024', scenario_name)
    if match:
        month_name = match.group(1)
        period_num = int(match.group(2))
        month_map = {
            'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
            'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
        }
        month = month_map.get(month_name.lower(), 0)
        half = 1 if period_num % 2 == 1 else 2
        return month, half
    return None, None

def analyze_parameter_performance(results):
    """Analyze which parameters correlate with better performance."""
    print("="*80)
    print("PARAMETER PERFORMANCE ANALYSIS")
    print("="*80)
    print()
    
    valid_results = [r for r in results if 'roi' in r]
    
    # Group by parameter values
    param_groups = defaultdict(list)
    
    for result in valid_results:
        params = result['params']
        param_groups['BaseTicks'].append((params['BaseTicks'], result['roi']))
        param_groups['HorizonWeights'].append((params['HorizonWeights'], result['roi']))
        param_groups['Alpha'].append((params['Alpha'], result['roi']))
        param_groups['DriftWeight'].append((params['DriftWeight'], result['roi']))
        param_groups['EntryThreshold'].append((params['EntryThreshold'], result['roi']))
        param_groups['SlAtrK'].append((params['SlAtrK'], result['roi']))
        param_groups['TpAtrK'].append((params['TpAtrK'], result['roi']))
        param_groups['DecayStyle'].append((params['DecayStyle'], result['roi']))
        param_groups['ShortBias'].append((params['ShortBias'], result['roi']))
    
    # Calculate average ROI for each parameter value
    print("Average ROI by Parameter Value:")
    print("-" * 80)
    
    for param_name in sorted(param_groups.keys()):
        value_rois = defaultdict(list)
        for value, roi in param_groups[param_name]:
            if isinstance(value, (int, float)):
                # Round to reasonable precision for grouping
                if param_name in ['Alpha', 'DriftWeight', 'EntryThreshold', 'ShortBias']:
                    value = round(value, 2)
                elif param_name in ['SlAtrK', 'TpAtrK']:
                    value = round(value, 1)
                else:
                    value = int(value)
            value_rois[value].append(roi)
        
        # Sort by average ROI
        avg_rois = [(v, statistics.mean(rois), len(rois)) 
                    for v, rois in value_rois.items()]
        avg_rois.sort(key=lambda x: x[1], reverse=True)
        
        print(f"\n{param_name}:")
        for value, avg_roi, count in avg_rois[:5]:  # Top 5
            print(f"  {value:>10}: {avg_roi:7.2f}% (n={count:3d})")
    
    return param_groups

def analyze_market_periods(results):
    """Analyze performance by market period (month/half)."""
    print("\n" + "="*80)
    print("MARKET PERIOD ANALYSIS")
    print("="*80)
    print()
    
    valid_results = [r for r in results if 'roi' in r]
    
    # Group by month and half
    period_performance = defaultdict(list)
    
    for result in valid_results:
        month, half = parse_scenario_name(result['scenario'])
        if month:
            period_performance[(month, half)].append(result['roi'])
    
    # Calculate statistics per period
    period_stats = []
    for (month, half), rois in sorted(period_performance.items()):
        month_names = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                      'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
        period_name = f"{month_names[month]} H{half}"
        avg_roi = statistics.mean(rois)
        median_roi = statistics.median(rois)
        period_stats.append({
            'period': period_name,
            'month': month,
            'half': half,
            'avg_roi': avg_roi,
            'median_roi': median_roi,
            'count': len(rois),
            'min_roi': min(rois),
            'max_roi': max(rois)
        })
    
    # Sort by average ROI
    period_stats.sort(key=lambda x: x['avg_roi'], reverse=True)
    
    print("Performance by Market Period (sorted by average ROI):")
    print("-" * 80)
    print(f"{'Period':<12} {'Avg ROI':>10} {'Median ROI':>12} {'Min':>10} {'Max':>10} {'Count':>6}")
    print("-" * 80)
    
    for stat in period_stats:
        print(f"{stat['period']:<12} {stat['avg_roi']:>10.2f}% {stat['median_roi']:>12.2f}% "
              f"{stat['min_roi']:>10.2f}% {stat['max_roi']:>10.2f}% {stat['count']:>6}")
    
    return period_stats

def analyze_parameter_market_interaction(results):
    """Find which parameters work best in which market conditions."""
    print("\n" + "="*80)
    print("PARAMETER × MARKET CONDITION INTERACTION")
    print("="*80)
    print()
    
    valid_results = [r for r in results if 'roi' in r]
    
    # Group by period and parameter
    period_param_performance = defaultdict(lambda: defaultdict(list))
    
    for result in valid_results:
        month, half = parse_scenario_name(result['scenario'])
        if month:
            period_key = (month, half)
            params = result['params']
            
            # Key parameters to analyze
            period_param_performance[period_key]['BaseTicks'].append(
                (params['BaseTicks'], result['roi']))
            period_param_performance[period_key]['HorizonWeights'].append(
                (params['HorizonWeights'], result['roi']))
            period_param_performance[period_key]['EntryThreshold'].append(
                (params['EntryThreshold'], result['roi']))
    
    # Find best parameters for best and worst periods
    period_stats = analyze_market_periods(results)
    best_periods = [s for s in period_stats[:3]]  # Top 3
    worst_periods = [s for s in period_stats[-3:]]  # Bottom 3
    
    month_names = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    
    print("\nBest Parameters for BEST Market Periods:")
    print("-" * 80)
    for period_stat in best_periods:
        month, half = period_stat['month'], period_stat['half']
        period_key = (month, half)
        period_name = f"{month_names[month]} H{half}"
        
        print(f"\n{period_name} (Avg ROI: {period_stat['avg_roi']:.2f}%):")
        
        # Analyze BaseTicks
        if period_key in period_param_performance:
            base_ticks = period_param_performance[period_key]['BaseTicks']
            if base_ticks:
                value_rois = defaultdict(list)
                for value, roi in base_ticks:
                    value_rois[int(value)].append(roi)
                best_bt = max(value_rois.items(), key=lambda x: statistics.mean(x[1]))
                print(f"  Best BaseTicks: {best_bt[0]} (avg ROI: {statistics.mean(best_bt[1]):.2f}%)")
    
    print("\nBest Parameters for WORST Market Periods:")
    print("-" * 80)
    for period_stat in worst_periods:
        month, half = period_stat['month'], period_stat['half']
        period_key = (month, half)
        period_name = f"{month_names[month]} H{half}"
        
        print(f"\n{period_name} (Avg ROI: {period_stat['avg_roi']:.2f}%):")
        
        # Analyze BaseTicks
        if period_key in period_param_performance:
            base_ticks = period_param_performance[period_key]['BaseTicks']
            if base_ticks:
                value_rois = defaultdict(list)
                for value, roi in base_ticks:
                    value_rois[int(value)].append(roi)
                best_bt = max(value_rois.items(), key=lambda x: statistics.mean(x[1]))
                print(f"  Best BaseTicks: {best_bt[0]} (avg ROI: {statistics.mean(best_bt[1]):.2f}%)")

def find_best_combinations(results):
    """Find the best overall parameter combinations."""
    print("\n" + "="*80)
    print("TOP 20 BEST PERFORMING COMBINATIONS")
    print("="*80)
    print()
    
    valid_results = [r for r in results if 'roi' in r]
    valid_results.sort(key=lambda x: x['roi'], reverse=True)
    
    print(f"{'Rank':<6} {'ROI':>10} {'Net Profit':>12} {'Variation':>10} {'Scenario':<25} {'Key Params'}")
    print("-" * 120)
    
    for i, result in enumerate(valid_results[:20], 1):
        params = result['params']
        key_params = (f"BT={params['BaseTicks']}, "
                     f"HW={params['HorizonWeights'][:1]}, "
                     f"ET={params['EntryThreshold']:.2f}, "
                     f"SL={params['SlAtrK']:.1f}, TP={params['TpAtrK']:.1f}")
        
        print(f"{i:<6} {result['roi']:>10.2f}% {result['net_profit']:>12.2f} "
              f"{result['variation']:>10} {result['scenario']:<25} {key_params}")

def analyze_parameter_correlations(results):
    """Find correlations between parameter combinations."""
    print("\n" + "="*80)
    print("PARAMETER COMBINATION ANALYSIS")
    print("="*80)
    print()
    
    valid_results = [r for r in results if 'roi' in r]
    
    # Group by key parameter combinations
    combo_performance = defaultdict(list)
    
    for result in valid_results:
        params = result['params']
        # Create signature from key parameters
        combo_key = (
            params['BaseTicks'],
            params['HorizonWeights'],
            round(params['EntryThreshold'], 2),
            round(params['SlAtrK'], 1),
            round(params['TpAtrK'], 1)
        )
        combo_performance[combo_key].append(result['roi'])
    
    # Calculate average ROI per combination
    combo_stats = []
    for combo_key, rois in combo_performance.items():
        if len(rois) >= 5:  # Only combinations tested at least 5 times
            combo_stats.append({
                'combo': combo_key,
                'avg_roi': statistics.mean(rois),
                'count': len(rois),
                'std_dev': statistics.stdev(rois) if len(rois) > 1 else 0
            })
    
    combo_stats.sort(key=lambda x: x['avg_roi'], reverse=True)
    
    print("Best Parameter Combinations (tested 5+ times):")
    print("-" * 100)
    print(f"{'Rank':<6} {'Avg ROI':>10} {'Std Dev':>10} {'Count':>6} {'BaseTicks':>10} {'Horizon':>10} {'EntryTh':>8} {'SlAtrK':>7} {'TpAtrK':>7}")
    print("-" * 100)
    
    for i, stat in enumerate(combo_stats[:15], 1):
        bt, hw, et, sl, tp = stat['combo']
        print(f"{i:<6} {stat['avg_roi']:>10.2f}% {stat['std_dev']:>10.2f} {stat['count']:>6} "
              f"{bt:>10} {hw:>10} {et:>8.2f} {sl:>7.1f} {tp:>7.1f}")

def main():
    print("Loading results...")
    with open(RESULTS_FILE) as f:
        results = json.load(f)
    
    print(f"Loaded {len(results)} results")
    valid_results = [r for r in results if 'roi' in r]
    print(f"Valid results with ROI: {len(valid_results)}")
    print()
    
    # Overall statistics
    rois = [r['roi'] for r in valid_results]
    print("="*80)
    print("OVERALL STATISTICS")
    print("="*80)
    print(f"Total valid results: {len(rois)}")
    print(f"Average ROI: {statistics.mean(rois):.2f}%")
    print(f"Median ROI: {statistics.median(rois):.2f}%")
    print(f"Best ROI: {max(rois):.2f}%")
    print(f"Worst ROI: {min(rois):.2f}%")
    print(f"Standard Deviation: {statistics.stdev(rois):.2f}%")
    positive_count = sum(1 for r in rois if r > 0)
    print(f"Positive ROI results: {positive_count} ({positive_count*100/len(rois):.1f}%)")
    print()
    
    # Run analyses
    analyze_parameter_performance(results)
    period_stats = analyze_market_periods(results)
    analyze_parameter_market_interaction(results)
    analyze_parameter_correlations(results)
    find_best_combinations(results)
    
    # Save detailed analysis
    analysis_output = {
        'overall_stats': {
            'total_results': len(rois),
            'avg_roi': statistics.mean(rois),
            'median_roi': statistics.median(rois),
            'best_roi': max(rois),
            'worst_roi': min(rois),
            'std_dev': statistics.stdev(rois),
            'positive_count': positive_count,
            'positive_pct': positive_count*100/len(rois)
        },
        'period_stats': period_stats,
        'timestamp': datetime.now().isoformat()
    }
    
    output_file = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_analysis.json"
    with open(output_file, 'w') as f:
        json.dump(analysis_output, f, indent=2)
    
    print(f"\n\nDetailed analysis saved to: {output_file}")

if __name__ == "__main__":
    main()

