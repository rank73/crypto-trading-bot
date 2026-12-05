#!/usr/bin/env python3
"""Test the optimization module to find actual limitations."""

import sys
from pathlib import Path

project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

def test_optimizer_init():
    """Test that BacktestOptimizer can be initialized."""
    print("=" * 60)
    print("TEST 1: BacktestOptimizer initialization")
    print("=" * 60)

    try:
        from trading_bot.optimization import BacktestOptimizer
        optimizer = BacktestOptimizer(
            data_path="data/BTCUSDT.csv",
            days=30,
            interval="15m",
            n_iterations=3,
        )
        print("✓ BacktestOptimizer initialized successfully")
        print(f"  Search space: {list(optimizer.search_space.keys())}")
        return True
    except Exception as e:
        print(f"✗ Initialization failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_config_attribute_injection():
    """Test if Config accepts the attributes optimizer tries to set."""
    print("\n" + "=" * 60)
    print("TEST 2: Config attribute injection")
    print("=" * 60)

    from trading_bot.config import Config

    config = Config()

    # Attributes that backtest_optimizer.py tries to set
    test_attrs = [
        ('EXIT_STRATEGY_LONG_STOP_LOSS_PCT', 0.02),
        ('EXIT_STRATEGY_LONG_TAKE_PROFIT_PCT', 0.04),
        ('EXIT_STRATEGY_HIGH_VOL_STOP_LOSS_PCT', 0.03),
        ('POSITION_KELLY_FRACTION', 0.25),
    ]

    failed = []
    for attr, value in test_attrs:
        try:
            setattr(config, attr, value)
            print(f"✓ {attr} = {value}")
        except AttributeError as e:
            print(f"✗ {attr} FAILED: {e}")
            failed.append(attr)

    if failed:
        print(f"\n✗ {len(failed)} attributes cannot be set:")
        for attr in failed:
            print(f"  - {attr}")
        return False
    else:
        print("\n✓ All attributes can be set")
        return True

def test_run_backtest_with_config():
    """Test if run_backtest accepts a Config object."""
    print("\n" + "=" * 60)
    print("TEST 3: run_backtest with Config object")
    print("=" * 60)

    try:
        from trading_bot.config import Config
        from trading_bot.vectorized_backtester import run_backtest

        config = Config()
        config.POSITION_KELLY_FRACTION = 0.25

        print("Running backtest with 7 days of data...")
        results = run_backtest(
            data_path="data/BTCUSDT.csv",
            config=config,
            days=7,
        )

        print(f"✓ Backtest completed")
        print(f"  Trades: {len(results.get('trades', []))}")
        print(f"  Return: {results.get('return_pct', 'N/A')}")
        return True
    except Exception as e:
        print(f"✗ Backtest failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_optimizer_run():
    """Test running the full optimization loop."""
    print("\n" + "=" * 60)
    print("TEST 4: Full optimization run (3 iterations)")
    print("=" * 60)

    try:
        from trading_bot.optimization import BacktestOptimizer

        optimizer = BacktestOptimizer(
            data_path="data/BTCUSDT.csv",
            days=7,
            interval="15m",
            n_iterations=3,
        )

        print("Starting optimization...")
        results = optimizer.optimize()

        print(f"✓ Optimization completed")
        print(f"  Best Sharpe: {results.get('best_sharpe', 'N/A')}")
        print(f-  Iterations: {results.get('total_iterations', 'N/A')}")

        return True
    except Exception as e:
        print(f"✗ Optimization failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("OPTIMIZATION MODULE LIMITATION TESTS")
    print("=" * 60 + "\n")

    tests = [
        ("Optimizer Init", test_optimizer_init),
        ("Config Injection", test_config_attribute_injection),
        ("Run Backtest", test_run_backtest_with_config),
        ("Full Optimization", test_optimizer_run),
    ]

    results = {}
    for name, test_func in tests:
        try:
            result = test_func()
            results[name] = result
        except Exception as e:
            print(f"✗ Test '{name}' crashed: {e}")
            results[name] = False

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)

    for name, result in results.items():
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {name}")

    passed = sum(results.values())
    total = len(results)
    print(f"\nPassed: {passed}/{total}")

    if passed < total:
        print("\n⚠ Optimization module has limitations that need fixing")

    return 0

if __name__ == "__main__":
    sys.exit(main())
