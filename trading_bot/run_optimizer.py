#!/usr/bin/env python3
"""
Optuna Backtest Optimizer - CLI Script

Run hyperparameter optimization for the trading bot using Optuna.

Usage:
    python run_optimizer.py [--days N] [--interval INTERVAL] [--trials N]
"""

import argparse
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root.parent))

from trading_bot.optimization.optuna_optimizer import OptunaBacktestOptimizer
from trading_bot.config import Config


def main():
    parser = argparse.ArgumentParser(
        description='Optuna Backtest Optimizer for Trading Bot',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_optimizer.py                    # Run with defaults (50 trials, 180 days)
  python run_optimizer.py --days 7           # 7 days of data
  python run_optimizer.py --trials 100       # 100 optimization trials
  python run_optimizer.py --interval 1h      # Use 1h candles
        """
    )

    parser.add_argument(
        '--days', type=int, default=180,
        help='Number of days to backtest (default: 180)'
    )
    parser.add_argument(
        '--interval', type=str, default='15m',
        help='Candle interval (default: 15m)'
    )
    parser.add_argument(
        '--trials', type=int, default=50,
        help='Number of optimization trials (default: 50)'
    )
    parser.add_argument(
        '--data-file', type=str, default='BTCUSDT_1m.csv',
        help='Historical data file (default: BTCUSDT_1m.csv)'
    )
    parser.add_argument(
        '--output-dir', type=str, default='optimization_results',
        help='Output directory for results (default: optimization_results)'
    )
    parser.add_argument(
        '--quiet', '-q', action='store_true',
        help='Suppress progress output'
    )
    parser.add_argument(
        '--oos-days', type=int, default=90,
        help='Days per OOS period (default: 90)'
    )
    parser.add_argument(
        '--gap-days', type=int, default=7,
        help='Days gap between train and test (default: 7)'
    )
    parser.add_argument(
        '--held-out-days', type=int, default='60',
        help='Days for held-out test set (default: 60)'
    )
    parser.add_argument(
        '--walk-forward-splits', type=int, default=3,
        help='Number of OOS periods for walk-forward validation (default: 3)'
    )

    args = parser.parse_args()

    print(f"\n{'='*60}")
    print(f"Optuna Backtest Optimizer")
    print(f"{'='*60}")
    print(f"Days: {args.days}")
    print(f"Interval: {args.interval}")
    print(f"Trials: {args.trials}")
    print(f"Data file: {args.data_file}")
    print(f"Output: {args.output_dir}")
    print(f"Walk-forward: {args.walk_forward_splits} OOS periods of {args.oos_days} days each")
    print(f"Gap between train/test: {args.gap_days} days")
    print(f"Held-out test set: {args.held_out_days} days")
    print(f"{'='*60}\n")

    # Create optimizer
    optimizer = OptunaBacktestOptimizer(
        config=Config(),
        data_path=args.data_file,
        days=args.days,
        interval=args.interval,
        n_trials=args.trials,
    )

    # Run optimization
    results = optimizer.optimize(
        walk_forward_splits=args.walk_forward_splits,
        oos_days=args.oos_days,
        gap_days=args.gap_days,
        held_out_test_days=args.held_out_days,
    )

    # Save results
    optimizer.save_results(args.output_dir)

    print(f"\n{'='*60}")
    print(f"Optimization Complete!")
    print(f"{'='*60}")
    print(f"Best Score (Sharpe): {results['best_score']:.4f}")
    print(f"\nBest Parameters:")
    for name, value in results['best_params'].items():
        print(f"  {name}: {value}")
    print(f"{'='*60}\n")

    print(f"Results saved to: {args.output_dir}/")
    print(f"  - best_params.json")
    print(f"  - all_trials.json")
    print(f"  - optimization_history.html")
    print(f"  - param_importances.html\n")


if __name__ == '__main__':
    main()
