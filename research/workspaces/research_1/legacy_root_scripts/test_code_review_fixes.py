#!/usr/bin/env python3
"""
Test script to validate code review fixes and verify other findings.
"""
import subprocess
import json
import sys
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = WORKSPACE_ROOT.parents[3]
STRATEGIES_ROOT = REPO_ROOT / "research" / "shared" / "strategies"

ORIGINAL_CS = STRATEGIES_ROOT / "tickbot_composite_v1" / "tickbot_composite_v1" / "tickbot_composite_v1.cs"
FIXED_CS = STRATEGIES_ROOT / "tickbot_composite_v1" / "tickbot_composite_v1" / "tickbot_composite_v1_fixed.cs"
CSPROJ = STRATEGIES_ROOT / "tickbot_composite_v1" / "tickbot_composite_v1" / "tickbot_composite_v1.csproj"

def test_compilation():
    """Test if fixed code compiles."""
    print("="*80)
    print("TEST 1: Compilation Test")
    print("="*80)
    
    # Backup original
    if ORIGINAL_CS.exists():
        backup = ORIGINAL_CS.with_suffix('.cs.backup')
        if not backup.exists():
            backup.write_bytes(ORIGINAL_CS.read_bytes())
            print(f"✓ Backed up original to {backup.name}")
    
    # Replace with fixed version temporarily
    if FIXED_CS.exists():
        original_content = ORIGINAL_CS.read_bytes() if ORIGINAL_CS.exists() else None
        ORIGINAL_CS.write_bytes(FIXED_CS.read_bytes())
        print(f"✓ Temporarily replaced original with fixed version")
        
        try:
            # Try to build
            print(f"\nAttempting to build...")
            result = subprocess.run(
                ["dotnet", "build", str(CSPROJ), "-c", "Release"],
                capture_output=True,
                text=True,
                cwd=CSPROJ.parent
            )
            
            if result.returncode == 0:
                print("✓ BUILD SUCCESSFUL - Fixed code compiles!")
                return True
            else:
                print("✗ BUILD FAILED")
                print("STDOUT:", result.stdout)
                print("STDERR:", result.stderr)
                return False
        finally:
            # Restore original
            if original_content:
                ORIGINAL_CS.write_bytes(original_content)
                print(f"\n✓ Restored original file")
    else:
        print("✗ Fixed file not found")
        return False

def analyze_code_issues():
    """Analyze the code to verify if the identified issues are real problems."""
    print("\n" + "="*80)
    print("TEST 2: Code Analysis - Verifying Issues")
    print("="*80)
    
    if not ORIGINAL_CS.exists():
        print("✗ Original file not found")
        return
    
    content = ORIGINAL_CS.read_text()
    issues = []
    
    # Check Issue #1: Stale position reference
    print("\n[Issue #1] Checking position reference usage...")
    if '_pos != null' in content and 'GetCurrentPosition' not in content:
        issues.append({
            'id': 1,
            'severity': 'CRITICAL',
            'found': True,
            'description': 'Uses direct position reference without validation'
        })
        print("  ✗ FOUND: Direct position reference used without validation")
    else:
        print("  ✓ Position validation present or not applicable")
    
    # Check Issue #2: Missing position validation
    print("\n[Issue #2] Checking position validation...")
    pos_checks = content.count('_pos != null')
    pos_usage = content.count('_pos.')
    if pos_checks > 0 and pos_usage > pos_checks:
        issues.append({
            'id': 2,
            'severity': 'CRITICAL',
            'found': True,
            'description': f'Position checked {pos_checks} times but used {pos_usage} times - potential stale reference'
        })
        print(f"  ✗ FOUND: Position checked {pos_checks} times but accessed {pos_usage} times")
    else:
        print("  ✓ Position usage appears safe")
    
    # Check Issue #3: Daily counter reset
    print("\n[Issue #3] Checking daily counter reset logic...")
    if 'ResetDailyCounters' in content and '_lastResetDate' not in content:
        issues.append({
            'id': 3,
            'severity': 'CRITICAL',
            'found': True,
            'description': 'Daily counter reset without date tracking'
        })
        print("  ✗ FOUND: Daily counter reset without date tracking")
    else:
        print("  ✓ Daily counter reset has date tracking or not applicable")
    
    # Check Issue #4: Division by zero
    print("\n[Issue #4] Checking division by zero protection...")
    divisions = []
    if '/ Symbol.PipSize' in content and 'Math.Max' not in content.split('/ Symbol.PipSize')[0][-50:]:
        issues.append({
            'id': 4,
            'severity': 'MEDIUM',
            'found': True,
            'description': 'Division by Symbol.PipSize without protection'
        })
        print("  ⚠ FOUND: Division by Symbol.PipSize may need protection")
    else:
        print("  ✓ Division by zero protection appears adequate")
    
    # Check Issue #5: Opposite order state
    print("\n[Issue #5] Checking opposite order state management...")
    if '_oppOrder != null' in content and 'HasOppositeOrder' not in content:
        issues.append({
            'id': 5,
            'severity': 'CRITICAL',
            'found': True,
            'description': 'Direct opposite order reference without validation'
        })
        print("  ✗ FOUND: Direct opposite order reference without validation")
    else:
        print("  ✓ Opposite order validation present or not applicable")
    
    # Check Issue #6: Hysteresis logic
    print("\n[Issue #6] Checking hysteresis logic...")
    if 'HysteresisDelta' in content and '_lastDecision' not in content:
        issues.append({
            'id': 6,
            'severity': 'HIGH',
            'found': True,
            'description': 'Hysteresis may not track state properly'
        })
        print("  ⚠ FOUND: Hysteresis may need state tracking improvement")
    else:
        print("  ✓ Hysteresis state tracking present or not applicable")
    
    # Check Issue #7: Duplicate EvaluateTradeIntent
    print("\n[Issue #7] Checking for duplicate signal evaluation...")
    eval_count = content.count('EvaluateTradeIntent()')
    if eval_count > 1:
        issues.append({
            'id': 7,
            'severity': 'MEDIUM',
            'found': True,
            'description': f'EvaluateTradeIntent called {eval_count} times - may be inefficient'
        })
        print(f"  ⚠ FOUND: EvaluateTradeIntent called {eval_count} times in OnTick")
    else:
        print("  ✓ Signal evaluation appears efficient")
    
    # Check Issue #8: Pips vs Points
    print("\n[Issue #8] Checking Pips vs Points usage...")
    if '_pos.Pips' in content and '// points' in content:
        issues.append({
            'id': 8,
            'severity': 'MEDIUM',
            'found': True,
            'description': 'Pips property used but comment says points - needs verification'
        })
        print("  ⚠ FOUND: Pips property used but comment says points")
    else:
        print("  ✓ Pips/Points usage appears consistent")
    
    # Check Issue #9: Stop loss calculation
    print("\n[Issue #9] Checking stop loss calculation...")
    if 'stopPts =' in content and 'Math.Abs' not in content.split('stopPts =')[1][:100]:
        issues.append({
            'id': 9,
            'severity': 'MEDIUM',
            'found': True,
            'description': 'Stop loss calculation may need absolute value'
        })
        print("  ⚠ FOUND: Stop loss calculation may need absolute value")
    else:
        print("  ✓ Stop loss calculation appears safe")
    
    # Check Issue #10: OnPendingFilled logic
    print("\n[Issue #10] Checking OnPendingFilled logic...")
    if 'if (_pos == null)' in content and 'OnPendingFilled' in content:
        issues.append({
            'id': 10,
            'severity': 'MEDIUM',
            'found': True,
            'description': 'OnPendingFilled only updates if _pos is null - may miss updates'
        })
        print("  ⚠ FOUND: OnPendingFilled may not always update position")
    else:
        print("  ✓ OnPendingFilled logic appears correct")
    
    # Check Issue #12: Volume upper bound
    print("\n[Issue #12] Checking volume calculation...")
    if 'CalcDynamicVolume' in content and 'VolumeInUnitsMax' not in content:
        issues.append({
            'id': 12,
            'severity': 'MEDIUM',
            'found': True,
            'description': 'Volume calculation may not have upper bound'
        })
        print("  ⚠ FOUND: Volume calculation may not have upper bound")
    else:
        print("  ✓ Volume calculation appears safe")
    
    print("\n" + "="*80)
    print("SUMMARY OF ISSUES FOUND:")
    print("="*80)
    critical = [i for i in issues if i['severity'] == 'CRITICAL']
    high = [i for i in issues if i['severity'] == 'HIGH']
    medium = [i for i in issues if i['severity'] == 'MEDIUM']
    
    if critical:
        print(f"\n🔴 CRITICAL ({len(critical)}):")
        for issue in critical:
            print(f"  - Issue #{issue['id']}: {issue['description']}")
    
    if high:
        print(f"\n🟡 HIGH ({len(high)}):")
        for issue in high:
            print(f"  - Issue #{issue['id']}: {issue['description']}")
    
    if medium:
        print(f"\n🟠 MEDIUM ({len(medium)}):")
        for issue in medium:
            print(f"  - Issue #{issue['id']}: {issue['description']}")
    
    if not issues:
        print("\n✓ No issues found - code appears safe!")
    
    return issues

def test_fixed_code_features():
    """Test if fixed code has the improvements."""
    print("\n" + "="*80)
    print("TEST 3: Fixed Code Feature Verification")
    print("="*80)
    
    if not FIXED_CS.exists():
        print("✗ Fixed file not found")
        return
    
    content = FIXED_CS.read_text()
    features = []
    
    checks = [
        ('Position ID tracking', '_positionId', 'CRITICAL'),
        ('Position validation method', 'GetCurrentPosition', 'CRITICAL'),
        ('Daily counter date tracking', '_lastResetDate', 'CRITICAL'),
        ('Opposite order ID tracking', '_oppOrderId', 'CRITICAL'),
        ('Opposite order validation', 'HasOppositeOrder', 'CRITICAL'),
        ('Hysteresis state tracking', '_lastDecision', 'HIGH'),
        ('Division by zero protection', 'MIN_PIP_SIZE', 'MEDIUM'),
        ('Volume upper bound', 'VolumeInUnitsMax', 'MEDIUM'),
        ('Stop loss absolute value', 'Math.Abs', 'MEDIUM'),
        ('Better error messages', 'res.Error', 'LOW'),
    ]
    
    for name, pattern, priority in checks:
        found = pattern in content
        status = "✓" if found else "✗"
        features.append({
            'name': name,
            'found': found,
            'priority': priority
        })
        print(f"  {status} {name} ({priority})")
    
    print("\n" + "="*80)
    print("FEATURE SUMMARY:")
    print("="*80)
    critical_found = sum(1 for f in features if f['found'] and f['priority'] == 'CRITICAL')
    high_found = sum(1 for f in features if f['found'] and f['priority'] == 'HIGH')
    medium_found = sum(1 for f in features if f['found'] and f['priority'] == 'MEDIUM')
    
    print(f"\nCritical fixes: {critical_found}/5")
    print(f"High priority: {high_found}/1")
    print(f"Medium priority: {medium_found}/4")
    
    return features

def main():
    print("TickBot Composite v1 - Code Review Fix Validation")
    print("="*80)
    
    # Test 1: Compilation
    compile_ok = test_compilation()
    
    # Test 2: Code analysis
    issues = analyze_code_issues()
    
    # Test 3: Fixed code features
    features = test_fixed_code_features()
    
    # Final summary
    print("\n" + "="*80)
    print("FINAL SUMMARY")
    print("="*80)
    
    if compile_ok:
        print("✓ Fixed code compiles successfully")
    else:
        print("✗ Fixed code has compilation errors")
    
    if issues:
        critical_count = sum(1 for i in issues if i['severity'] == 'CRITICAL')
        print(f"\n⚠ Found {len(issues)} issues in original code ({critical_count} critical)")
    else:
        print("\n✓ No issues found in original code")
    
    if features:
        all_critical = all(f['found'] for f in features if f['priority'] == 'CRITICAL')
        if all_critical:
            print("✓ All critical fixes present in fixed code")
        else:
            print("✗ Some critical fixes missing in fixed code")
    
    print("\n" + "="*80)
    print("RECOMMENDATION:")
    print("="*80)
    
    if compile_ok and all_critical:
        print("✅ Fixed code is ready for testing!")
        print("   - Compiles successfully")
        print("   - All critical fixes implemented")
        print("   - Next step: Run backtests to verify behavior")
    elif not compile_ok:
        print("❌ Fixed code needs compilation fixes before testing")
    else:
        print("⚠ Fixed code compiles but may need additional fixes")

if __name__ == "__main__":
    main()

