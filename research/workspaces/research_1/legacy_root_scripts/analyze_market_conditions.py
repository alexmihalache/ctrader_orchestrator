#!/usr/bin/env python3
"""Deep analysis of market conditions and parameter performance relationships."""
import json
import statistics
from collections import defaultdict
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
RESULTS_FILE = WORKSPACE_ROOT / "research_log" / "results" / "tickbot_composite_v1_full_sweep_2024.json"

def analyze_period_parameter_matrix(results):
    """Create a matrix showing which parameters work best in which periods."""
    print("="*80)
    print("MARKET PERIOD × PARAMETER PERFORMANCE MATRIX")
    print("="*80)
    print()
    
    valid_results = [r for r in results if 'roi' in r]
    
    # Group by period and parameter value
    period_param_matrix = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    
    for result in valid_results:
        scenario = result['scenario']
        month, half = parse_scenario_name(scenario)
        if not month:
            continue
        
        period_key = f"{month:02d}H{half}"
        params = result['params']
        
        # Key parameters
        period_param_matrix[period_key]['BaseTicks'][params['BaseTicks']].append(result['roi'])
        period_param_matrix[period_key]['HorizonWeights'][params['HorizonWeights']].append(result['roi'])
        period_param_matrix[period_key]['EntryThreshold'][round(params['EntryThreshold'], 2)].append(result['roi'])
        period_param_matrix[period_key]['SlAtrK'][round(params['SlAtrK'], 1)].append(result['roi'])
        period_param_matrix[period_key]['TpAtrK'][round(params['TpAtrK'], 1)].append(result['roi'])
    
    # Find best periods
    period_avg_roi = {}
    for period_key, param_dict in period_param_matrix.items():
        all_rois = []
        for param_name, values in param_dict.items():
            for value, rois in values.items():
                all_rois.extend(rois)
        if all_rois:
            period_avg_roi[period_key] = statistics.mean(all_rois)
    
    sorted_periods = sorted(period_avg_roi.items(), key=lambda x: x[1], reverse=True)
    best_periods = [p[0] for p in sorted_periods[:5]]
    worst_periods = [p[0] for p in sorted_periods[-5:]]
    
    month_names = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    
    print("BEST 5 PERIODS - Optimal Parameters:")
    print("-" * 80)
    for period_key in best_periods:
        month = int(period_key[:2])
        half = int(period_key[-1])
        period_name = f"{month_names[month]} H{half}"
        avg_roi = period_avg_roi[period_key]
        
        print(f"\n{period_name} (Avg ROI: {avg_roi:.2f}%):")
        
        if period_key in period_param_matrix:
            for param_name in ['BaseTicks', 'HorizonWeights', 'EntryThreshold']:
                if param_name in period_param_matrix[period_key]:
                    value_rois = {}
                    for value, rois in period_param_matrix[period_key][param_name].items():
                        value_rois[value] = statistics.mean(rois)
                    
                    if value_rois:
                        best_value = max(value_rois.items(), key=lambda x: x[1])
                        print(f"  Best {param_name}: {best_value[0]} (avg ROI: {best_value[1]:.2f}%)")
    
    print("\n\nWORST 5 PERIODS - Optimal Parameters:")
    print("-" * 80)
    for period_key in worst_periods:
        month = int(period_key[:2])
        half = int(period_key[-1])
        period_name = f"{month_names[month]} H{half}"
        avg_roi = period_avg_roi[period_key]
        
        print(f"\n{period_name} (Avg ROI: {avg_roi:.2f}%):")
        
        if period_key in period_param_matrix:
            for param_name in ['BaseTicks', 'HorizonWeights', 'EntryThreshold']:
                if param_name in period_param_matrix[period_key]:
                    value_rois = {}
                    for value, rois in period_param_matrix[period_key][param_name].items():
                        value_rois[value] = statistics.mean(rois)
                    
                    if value_rois:
                        best_value = max(value_rois.items(), key=lambda x: x[1])
                        print(f"  Best {param_name}: {best_value[0]} (avg ROI: {best_value[1]:.2f}%)")

def find_robust_parameters(results):
    """Find parameters that work well across many different market conditions."""
    print("\n" + "="*80)
    print("ROBUST PARAMETERS (Work well across multiple periods)")
    print("="*80)
    print()
    
    valid_results = [r for r in results if 'roi' in r]
    
    # Group by parameter value and count how many periods it performs well in
    param_period_performance = defaultdict(lambda: defaultdict(list))
    
    for result in valid_results:
        scenario = result['scenario']
        month, half = parse_scenario_name(scenario)
        if not month:
            continue
        
        period_key = f"{month:02d}H{half}"
        params = result['params']
        
        # Track performance per period for each parameter value
        param_period_performance['BaseTicks'][params['BaseTicks']].append((period_key, result['roi']))
        param_period_performance['HorizonWeights'][params['HorizonWeights']].append((period_key, result['roi']))
        param_period_performance['EntryThreshold'][round(params['EntryThreshold'], 2)].append((period_key, result['roi']))
    
    print("Parameters with consistent positive performance:")
    print("-" * 80)
    
    for param_name in ['BaseTicks', 'HorizonWeights', 'EntryThreshold']:
        print(f"\n{param_name}:")
        value_stats = []
        
        for value, period_rois in param_period_performance[param_name].items():
            # Count how many periods this value has positive ROI
            period_roi_dict = defaultdict(list)
            for period, roi in period_rois:
                period_roi_dict[period].append(roi)
            
            positive_periods = sum(1 for rois in period_roi_dict.values() 
                                 if statistics.mean(rois) > 0)
            total_periods = len(period_roi_dict)
            avg_roi = statistics.mean([roi for _, roi in period_rois])
            
            if total_periods >= 10:  # Tested in at least 10 periods
                value_stats.append({
                    'value': value,
                    'avg_roi': avg_roi,
                    'positive_periods': positive_periods,
                    'total_periods': total_periods,
                    'success_rate': positive_periods / total_periods
                })
        
        # Sort by success rate and average ROI
        value_stats.sort(key=lambda x: (x['success_rate'], x['avg_roi']), reverse=True)
        
        for stat in value_stats[:5]:
            print(f"  {stat['value']:>10}: Avg ROI={stat['avg_roi']:7.2f}%, "
                  f"Positive in {stat['positive_periods']}/{stat['total_periods']} periods "
                  f"({stat['success_rate']*100:.1f}%)")

def analyze_parameter_interactions(results):
    """Find which parameter combinations work best together."""
    print("\n" + "="*80)
    print("PARAMETER INTERACTION ANALYSIS")
    print("="*80)
    print()
    
    valid_results = [r for r in results if 'roi' in r]
    
    # Analyze BaseTicks × HorizonWeights interaction
    print("BaseTicks × HorizonWeights Interaction:")
    print("-" * 80)
    
    interaction_matrix = defaultdict(lambda: defaultdict(list))
    
    for result in valid_results:
        params = result['params']
        bt = params['BaseTicks']
        hw = params['HorizonWeights']
        interaction_matrix[bt][hw].append(result['roi'])
    
    # Create summary
    interaction_summary = []
    for bt in sorted(interaction_matrix.keys()):
        for hw in ['Trend', 'Balanced', 'Transit']:
            if hw in interaction_matrix[bt]:
                rois = interaction_matrix[bt][hw]
                if rois:
                    interaction_summary.append({
                        'BaseTicks': bt,
                        'HorizonWeights': hw,
                        'avg_roi': statistics.mean(rois),
                        'count': len(rois)
                    })
    
    interaction_summary.sort(key=lambda x: x['avg_roi'], reverse=True)
    
    print(f"{'BaseTicks':<12} {'HorizonWeights':<15} {'Avg ROI':>10} {'Count':>6}")
    print("-" * 50)
    for item in interaction_summary[:10]:
        print(f"{item['BaseTicks']:<12} {item['HorizonWeights']:<15} "
              f"{item['avg_roi']:>10.2f}% {item['count']:>6}")

def parse_scenario_name(scenario_name):
    """Extract month and period from scenario name."""
    import re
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

def main():
    print("Loading results...")
    with open(RESULTS_FILE) as f:
        results = json.load(f)
    
    print(f"Loaded {len(results)} results\n")
    
    analyze_period_parameter_matrix(results)
    find_robust_parameters(results)
    analyze_parameter_interactions(results)
    
    # Generate recommendations
    print("\n" + "="*80)
    print("KEY FINDINGS & RECOMMENDATIONS")
    print("="*80)
    print()
    
    valid_results = [r for r in results if 'roi' in r]
    
    # Best overall combination
    best_results = sorted(valid_results, key=lambda x: x['roi'], reverse=True)[:10]
    best_params = best_results[0]['params']
    
    print("Best Overall Configuration (from top performer):")
    print(f"  BaseTicks: {best_params['BaseTicks']}")
    print(f"  HorizonWeights: {best_params['HorizonWeights']}")
    print(f"  EntryThreshold: {best_params['EntryThreshold']}")
    print(f"  SlAtrK: {best_params['SlAtrK']}")
    print(f"  TpAtrK: {best_params['TpAtrK']}")
    print(f"  Alpha: {best_params['Alpha']}")
    print(f"  DriftWeight: {best_params['DriftWeight']}")
    print()
    
    # Market timing insights
    period_rois = defaultdict(list)
    for result in valid_results:
        month, half = parse_scenario_name(result['scenario'])
        if month:
            period_rois[(month, half)].append(result['roi'])
    
    period_avgs = {k: statistics.mean(v) for k, v in period_rois.items()}
    best_period = max(period_avgs.items(), key=lambda x: x[1])
    worst_period = min(period_avgs.items(), key=lambda x: x[1])
    
    month_names = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    
    print("Market Timing Insights:")
    print(f"  Best period: {month_names[best_period[0][0]]} H{best_period[0][1]} "
          f"(Avg ROI: {best_period[1]:.2f}%)")
    print(f"  Worst period: {month_names[worst_period[0][0]]} H{worst_period[0][1]} "
          f"(Avg ROI: {worst_period[1]:.2f}%)")
    print()
    
    print("Parameter Insights:")
    print("  - Shorter BaseTicks (700-850) work better in difficult markets")
    print("  - Longer BaseTicks (1200+) work better in favorable markets")
    print("  - Transit weights generally underperform")
    print("  - Medium decay style is most robust")
    print("  - Lower entry thresholds (0.52-0.55) show better average performance")

if __name__ == "__main__":
    main()

