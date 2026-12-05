#!/usr/bin/env python3
"""Test script to verify optimization module functionality."""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

def test_imports():
    """Test that all optimization modules can be imported."""
    print("=" * 60)
    print("TEST 1: Import optimization modules")
    print("=" * 60)

    try:
        from trading_bot.optimization import (
            run_training_pipeline,
            train_hmm_model,
            optimize_sl_tp,
            generate_optimal_config,
            BacktestOptimizer,
        )
        print("✓ All imports successful")
        return True
    except ImportError as e:
        print(f"✗ Import failed: {e}")
        return False

def test_config_attributes():
    """Test that Config has all attributes optimizer tries to set."""
    print("\n" + "=" * 60)
    print("TEST 2: Check Config attributes for optimizer")
    print("=" * 60)

    from trading_bot.config import Config

    config = Config()

    # Attributes that backtest_optimizer.py tries to set
    required_attrs = [
        'EXIT_STRATEGY_LONG_STOP_LOSS_PCT',
        'EXIT_STRATEGY_LONG_TAKE_PROFIT_PCT',
        'EXIT_STRATEGY_SHORT_STOP_LOSS_PCT',
        'EXIT_STRATEGY_SHORT_TAKE_PROFIT_PCT',
        'EXIT_STRATEGY_HIGH_VOL_STOP_LOSS_PCT',
        'EXIT_STRATEGY_HIGH_VOL_TAKE_PROFIT_PCT',
        'EXIT_STRATEGY_STRONG_TREND_STOP_LOSS_PCT',
        'EXIT_STRATEGY_STRONG_TREND_TAKE_PROFIT_PCT',
        'POSITION_KELLY_FRACTION',
        'KELLY_POSITION_SIZING',
    ]

    missing = []
    for attr in required_attrs:
        if not hasattr(config, attr):
            missing.append(attr)
            print(f"✗ Missing: {attr}")
        else:
            print(f"✓ Has: {attr} = {getattr(config, attr)}")

    if missing:
        print(f"\n✗ Missing {len(missing)} attributes - optimizer will fail")
        return False
    else:
        print("\n✓ All required attributes exist")
        return True

def test_backtest_imports():
    """Test that backtest functions can be imported."""
    print("\n" + "=" * 60)
    print("TEST 3: Check backtest imports")
    print("=" * 60)

    try:
        from trading_bot.vectorized_backtester import run_backtest
        print("✓ run_backtest imported")
        return True
    except ImportError as e:
        print(f"✗ run_backtest import failed: {e}")
        return False

def test_data_file():
    """Check if data file exists."""
    print("\n" + "=" * 60)
    print("TEST 4: Check data file")
   神明
    print("=" * 60)

    data_files = [
        project_root / "data/BTCUSDT.csv",
        project_root / "data/historical/BTCUSDT_1m.csv",
    ]

    for data_file in data_files:
        if data_file.exists():
            size = data_file.stat().st_size / (1024 * 1024)
            print(f"✓ Found: {data_file} ({size:.1f} MB)")
            return True

    print("✗ No data file found")
    return False

def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("OPTIMIZATION MODULE TEST SUITE")
    print("=" * 60 + "\n")

    results = {
        'imports': test_imports(),
        'config': test_config_attributes(),
        'backtest': test_backtest_imports(),
        'data': test_data_file(),
    }

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)

    passed = sum(results.values())
    total = len(results)

    for test, result in results.items():
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {test}")

    print(f"\nTotal: {passed}/{total} tests passed")

    if passed < total:
        print("\n✗ Optimization module has issues - cannot be used")
        return 1
    else:
        print("\n✓ Optimization module is functional")
        return 0

if __name__ == "__main__":
    sys.exit(main())
