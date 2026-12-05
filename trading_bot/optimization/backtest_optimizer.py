"""
Backtest Optimizer - Bayesian optimization for trading bot parameters.

Uses scikit-optimize for Bayesian optimization with HMM regime detection.
Optimizes SL/TP, Kelly fraction, and strategy parameters.
"""

import numpy as np
import pandas as pd
import yaml
import argparse
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Tuple, Optional
from skopt import gp_minimize
from skopt.space import Real, Integer
from skopt.utils import use_named_args

from trading_bot.config import Config
from trading_bot.data_loader import DataLoader
from trading_bot.strategies.helpers.vectorized_runner import run_all_strategies_vectorized
from trading_bot.strategies.helpers.phase0_optimizer import Phase0Optimizer


class BacktestOptimizer:
    """
    Bayesian optimization for trading bot parameters.

    Uses scikit-optimize's Gaussian Process optimizer to find optimal
    SL/TP, Kelly fraction, and strategy parameters.
    """

    def __init__(
        self,
        config: Config,
        data_path: str,
        days: int = 180,
        interval: str = "15m",
        n_iterations: int = 50,
        random_state: int = 42,
    ):
        """
        Initialize the optimizer.

        Args:
            config: Config instance with base parameters
            data_path: Path to historical data file
            days: Number of days to backtest
            interval: Candle interval (e.g., '15m', '1h')
            n_iterations: Number of optimization iterations
            random招: Random seed for reproducibility
        """
        self.config = config
        self.data_path = data_path
        self.days = days
        self.interval = interval
        self.n_iterations = n_iterations
        self.random_state = random_state
        self.results = []
        self.best_params = None
        self.best_score = -np.inf

        # Define search space
        self.space = self._define_search_space()
        self.space_names = list(self.space.keys())

    def _define_search_space(self) -> Dict[str, Any]:
        """
        Define the Bayesian optimization search space.

        Returns:
            Dictionary of parameter names to (min, max) ranges
        """
        return {
            # SL/TP parameters
            'sl_ranging': Real(0.015, 0.035, prior='uniform', name='sl_ranging'),
            'tp_ranging': Real(0.03, 0.08, prior='uniform', name='tp_ranging'),
            'sl_strong_trend': Real(0.02, 0.04, prior='uniform', name='sl_strong_trend'),
            'tp_strong_trend': Real(0.04, 0.10, prior='uniform', name='tp_strong_trend'),

            # Kelly fraction
            'kelly_fraction': Real(0.1, 0.5, prior='uniform', name='kelly_fraction'),

            # MA strategy parameters
            'ma_short_period': Integer(5, 20, name='ma_short_period'),
            'ma_long_period': Integer(20, 100, name='ma_long_period'),

            # RSI parameters
            'rsi_period': Integer(7, 21, name='rsi_period'),
            'rsi_oversold': Real(25.0, 35.0, prior='uniform', name='rsi_oversold'),
            'rsi_overbought': Real(65.0, 75.0, name='rsi_overbought'),

            # MACD parameters
            'macd_fast': Integer(6, 15, name='macd_fast'),
            'macd_slow': Integer(15, 40, name='macd_slow'),
            'macd_signal': Integer(5, 15, name='macd_signal'),
        }

    def objective_function(self, *params) -> float:
        """
        Objective function for Bayesian optimization.

        Returns Sharpe ratio with penalties for:
        - Low win rate (< 30%)
        - High drawdown (> 20%)
        - NaN/Inf values

        Args:
            params: Parameter values from search space

        Returns:
            Score (higher is better)
        """
        # Create parameter dict
        param_dict = dict(zip(self.space_names, params))

        try:
            # Run backtest with optimized parameters
            score = self._run_backtest_with_params(param_dict)

            # Apply penalties
            if np.isnan(score) or np.isinf(score):
                return -1000  # Heavy penalty for invalid results

            # Penalty for low win rate
            if param_dict.get('win_rate', 100) < 0.30:
                score *= 0.5

            # Penalty for high drawdown
            if param_dict.get('max_drawdown', 0) > 0.20:
                score *= 0.7

            return score

        except Exception as e:
            return -1000  # Penalty for errors

    def _run_backtest_with_params(self, param_dict: Dict[str, Any]) -> float:
        """
        Run backtest with optimized parameters.

        Args:
            param_dict: Dictionary of parameter values

        Returns:
            Sharpe ratio or score
        """
        # Load data
        data_loader = DataLoader()
        df = data_loader.load(
            symbol="BTCUSDT",
            interval=self.interval,
            start_days_ago=self.days,
            start_date=None,
            end_date=None,
            data_file=self.data_path,
        )

        if len(df) == 0:
            raise ValueError(f"No data loaded for {self.interval}")

        # Create modified config with optimized parameters
        modified_config = self.config.__class__(
            INITIAL_BALANCE=self.config.INITIAL_BALANCE,
            FEE_RATE=self.config.FEE_RATE,
            # SL/TP parameters
            EXIT_STRATEGY_LONG_STOP_LOSS_PCT=param_dict.get('sl_ranging', 0.02),
            EXIT_STRATEGY_LONG_TAKE_PROFIT_PCT=param_dict.get('tp_ranging', 0.04),
            EXIT_STRATEGY_HIGH_VOL_STOP_LOSS_PCT=param_dict.get('sl_strong_trend', 0.025),
            EXIT_STRATEGY_HIGH_TAKE_PROFIT_PCT=param_dict.get('tp_strong_trend', 0.05),
            # Kelly fraction
            POSITION_KELLY_FRACTION=param_dict.get('kelly_fraction', 0.25),
            # MA parameters
            MA_SHORT_PERIOD=param_dict.get('ma_short_period', 10),
            MA_LONG_PERIOD=param_dict.get('ma_long_period', 50),
            # RSI parameters
            RSI_PERIOD=param_dict.get('rsi_period', 14),
            RSI_OVERSOLD=param_dict.get('rsi_oversold', 30),
            RSI_OVERBOUGHT=param_dict.get('rsi_overbought', 70),
            # MACD parameters
            MACD_FAST_PERIOD=param_dict.get('macd_fast', 12),
            MACD_SLOW_PERIOD=param_dict.get('macd_slow', 26),
            MACD_SIGNAL_PERIOD=param_dict.get('macd_signal', 9),
        )

        # Run backtest
        from trading_bot.vectorized_backtester import run_backtest

        results = run_backtest(
            config=modified_config,
            symbol="BTCUSDT",
            days=self.days,
            interval=self.interval,
            data_file=self.data_path,
        )

        # Extract metrics
        sharpe = results.get('sharpe_ratio', 0)
        win_rate = results.get('win_rate', 0)
        max_drawdown = results.get('max_drawdown', 0)

        # Store for reporting
        self.results.append({
            'params': dict(zip(self.space_names, results.get('current_params', []))),
            'sharpe': sharpe,
            'win_rate': win_rate,
            'max_drawdown': max_drawdown,
        })

        return sharpe

    def optimize(self) -> Dict[str, Any]:
        """
        Run Bayesian optimization.

        Returns:
            Dictionary with optimization results
        """
        print(f"\n{'='*60}")
        print(f"Bayesian Optimization")
        print(f"{'='*60}")
        print(f"Search space: {len(self.space_names)} parameters")
        print(f"Iterations: {self.n_iterations}")
        print(f"Data: {self.data_path}")
        print(f"Interval: {self.interval}")
        print(f"{'='*60}\n")

        # Run optimization
        result = gp_minimize(
            func=self.objective_function,
            dimensions=[self.space[name] for name in self.space_names],
            n_calls=self.n_iterations,
            n_random_starts=10,
            random_state=self.random_state,
            verbose=True,
        )

        # Extract best parameters
        self.best_params = dict(zip(self.space_names, result.x))
        self.best_score = result.fun

        # Print results
        print(f"\n{'='*60}")
        print(f"Optimization Complete")
        print(f"{'='*60}")
        print(f"Best Score: {self.best_score:.4f}")
        print(f"Best Parameters:")
        for name, value in self.best_params.items():
            print(f"  {name}: {value:.4f}")
        print(f"{'='*60}\n")

        return {
            'best_params': self.best_params,
            'best_score': self.best_score,
            'all_results': self.results,
        }


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(description='Backtest Optimizer')
    parser.add_argument('--days', type=int, default=180, help='Number of days')
    parser.add_argument('--interval', type=str, default='15m', help='Candle interval')
    parser.add_argument('--iterations', type=int, default=50, help='Optimization iterations')
    parser.add_argument('--data-file', type=str, default='BTCUSDT_1m.csv', help='Data file')
    parser.add_argument('--random-seed', type=int, default=42, help='Random seed')

    args = parser.parse_args()

    # Load config
    from trading_bot.config import Config
    config = Config()

    # Create optimizer
    optimizer = BacktestOptimizer(
        config=config,
        data_path=args.data_file,
        days=args.days,
        interval=args.interval,
        n_iterations=args.iterations,
        random_state=args.random_seed,
    )

    # Run optimization
    results = optimizer.optimize()

    # Save results
    output_dir = Path('optimization_results')
    output_dir.mkdir(exist_ok=True)

    import json
    with open(output_dir / 'optimization_results.json', 'w') as f:
        json.dump({
            'best_params': results['best_params'],
            'best_score': results['best_score'],
        }, f, indent=2)

    print(f"\nResults saved to {output_dir / 'optimization_results.json'}")


if __name__ == '__main__':
    main()
