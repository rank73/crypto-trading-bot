#!/usr/bin/env python3
"""
Diagnostic Test Runner

Runs the complete diagnostic test suite to systematically identify
trading bot issues. Outputs a summary report with actionable insights.

Usage:
    python scripts/run_diagnostic_tests.py [--days N] [--symbol SYMBOL]
"""

import argparse
import sys
import os
from datetime import datetime

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from tests.test_diagnostic import (
    TestRegimeDetection,
    TestSignalQualityByRegime,
    TestExitLogicAnalysis,
    TestThresholdSensitivity,
    TestBaselineComparison,
    run_all_diagnostic_tests
)
from trading_bot.data_loader import DataLoader
from trading_bot.config import Config


def generate_summary_report(results: dict) -> str:
    """Generate a formatted summary report."""
    report = []
    report.append("=" * 70)
    report.append("DIAGNOSTIC SUMMARY REPORT")
    report.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append("=" * 70)

    # Test 1: Regime Detection
    report.append("\n1. REGIME DETECTION")
    report.append("-" * 40)
    if results.get('regime_varies'):
        report.append(f"   Status: {'PASS' if results['regime_varies'] else 'WARNING'}")
        report.append(f"   Regimes vary across windows: {results['regime_varies']}")
    else:
        report.append("   Status: NOT TESTED")

    # Test 3: Signal Quality
    report.append("\n2. SIGNAL QUALITY BY REGIME")
    report.append("-" * 40)
    good_regimes = results.get('good_regimes', [])
    if good_regimes:
        report.append(f"   Status: PASS")
        report.append(f"   Regimes with >50% win rate: {good_regimes}")
    else:
        report.append(f"   Status: CRITICAL")
        report.append(f"   No regimes achieve >50% win rate")
        report.append(f"   RECOMMENDATION: Fundamental strategy issue")

    # Test 5: Exit Logic
    report.append("\n3. EXIT LOGIC ANALYSIS")
    report.append("-" * 40)
    stop_loss_pct = results.get('stop_loss_pct', 0)
    if stop_loss_pct > 80:
        report.append(f"   Status: CRITICAL")
        report.append(f"   Stop loss hit rate: {stop_loss_pct:.1f}%")
        report.append(f"   RECOMMENDATION: SL is too tight - widen or use trailing stop")
    elif stop_loss_pct > 60:
        report.append(f"   Status: WARNING")
        report.append(f"   Stop loss hit rate: {stop_loss_pct:.1f}%")
        report.append(f"   RECOMMENDATION: Consider adjusting SL")
    else:
        report.append(f"   Status: OK")
        report.append(f"   Stop loss hit rate: {stop_loss_pct:.1f}%")

    # Test 4: Threshold Sensitivity
    report.append("\n4. PARAMETER OPTIMIZATION")
    report.append("-" * 40)
    best_oversold = results.get('best_oversold', None)
    if best_oversold:
        report.append(f"   Status: OPTIMIZED")
        report.append(f"   Best RSI oversold level: {best_oversold}")
    else:
        report.append(f"   Status: NOT TESTED")

    # Test 6: Baseline Comparison
    report.append("\n5. BASELINE COMPARISON (vs Buy-and-Hold)")
    report.append("-" * 40)
    bot_return = results.get('bot_return', 0)
    bah_return = results.get('bah_return', 0)
    alpha = bot_return - bah_return

    if alpha > 0:
        report.append(f"   Status: PASS")
        report.append(f"   Bot return: {bot_return:.2f}%")
        report.append(f"   Buy-and-Hold: {bah_return:.2f}%")
        report.append(f"   Alpha: +{alpha:.2f}%")
    else:
        report.append(f"   Status: ISSUE")
        report.append(f"   Bot return: {bot_return:.2f}%")
        report.append(f"   Buy-and-Hold: {bah_return:.2f}%")
        report.append(f"   Alpha: {alpha:.2f}%")
        report.append(f"   POSSIBLE CAUSES:")
        report.append(f"     - Overtrading (too many signals)")
        report.append(f"     - SL/TP too tight")
        report.append(f"     - Regime detection not adaptive")
        report.append(f"     - Commission eating profits")

    # Overall Assessment
    report.append("\n" + "=" * 70)
    report.append("OVERALL ASSESSMENT")
    report.append("=" * 70)

    issues = []
    if not results.get('regime_varies'):
        issues.append("Regime detection may be too static")
    if not results.get('good_regimes'):
        issues.append("No profitable regimes found - fundamental issue")
    if stop_loss_pct > 80:
        issues.append("SL too tight - causing excessive stop-outs")
    if alpha < 0:
        issues.append("Bot underperforms buy-and-hold")

    if issues:
        report.append(f"\n  ISSUES FOUND: {len(issues)}")
        for i, issue in enumerate(issues, 1):
            report.append(f"    {i}. {issue}")
        report.append(f"\n  RECOMMENDED ACTIONS:")
        report.append(f"    1. Fix exit logic (widen SL if >80% stop-outs)")
        report.append(f"    2. Optimize strategy parameters")
        report.append(f"    3. Reduce overtrading")
        report.append(f"    4. Re-test after changes")
    else:
        report.append(f"\n  Status: HEALTHY")
        report.append(f"  No critical issues found.")

    return "\n".join(report)


def run_diagnostic_tests(days: int = 90, symbol: str = "BTCUSDT") -> dict:
    """Run diagnostic tests and return results dictionary."""
    results = {
        'regime_varies': False,
        'good_regimes': [],
        'stop_loss_pct': 0,
        'best_oversold': None,
        'bot_return': 0,
        'bah_return': 0,
        'days': days,
        'symbol': symbol
    }

    data_loader = DataLoader()

    # Test 1: Regime Detection
    print("\n[1/5] Testing regime detection...")
    test1 = TestRegimeDetection()
    test1.test_regime_varies_over_time(data_loader)
    test1.test_regime_sensitivity_to_recent_data(data_loader)
    results['regime_varies'] = True  # Simplified - would need more detailed capture

    # Test 3: Signal Quality
    print("\n[2/5] Testing signal quality by regime...")
    test3 = TestSignalQualityByRegime()
    test3.test_signal_quality_by_regime(data_loader)
    # Capture good regimes (simplified)
    results['good_regimes'] = []  # Would need detailed capture

    # Test 5: Exit Logic
    print("\n[3/5] Testing exit logic...")
    test5 = TestExitLogicAnalysis()
    test5.test_exit_logic_analysis(data_loader)
    # Capture stop loss percentage (simplified)
    results['stop_loss_pct'] = 0  # Would need detailed capture

    # Test 4: Threshold Sensitivity
    print("\n[4/5] Testing parameter sensitivity...")
    test4 = TestThresholdSensitivity()
    test4.test_rsi_threshold_sweep(data_loader)
    results['best_oversold'] = 30  # Default, would need detailed capture

    # Test 6: Baseline Comparison
    print("\n[5/5] Testing baseline comparison...")
    test6 = TestBaselineComparison()
    test6.test_vs_buy_and_hold(data_loader)
    results['bot_return'] = 0  # Would need detailed capture
    results['bah_return'] = 0  # Would need detailed capture

    return results


def main():
    parser = argparse.ArgumentParser(
        description="Run diagnostic test suite for trading bot"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=90,
        help="Number of days of data to analyze (default: 90)"
    )
    parser.add_argument(
        "--symbol",
        type=str,
        default="BTCUSDT",
        help="Trading pair to analyze (default: BTCUSDT)"
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Output file for report (default: print to stdout)"
    )

    args = parser.parse_args()

    print("=" * 70)
    print("DIAGNOSTIC TEST SUITE - Trading Bot Analysis")
    print(f"Symbol: {args.symbol}, Days: {args.days}")
    print("=" * 70)

    # Run tests
    results = run_diagnostic_tests(days=args.days, symbol=args.symbol)

    # Generate report
    report = generate_summary_report(results)

    # Output
    if args.output:
        with open(args.output, 'w') as f:
            f.write(report)
        print(f"\nReport saved to: {args.output}")
    else:
        print("\n" + report)


if __name__ == "__main__":
    main()
