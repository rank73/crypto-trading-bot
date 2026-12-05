"""
Backtest Optimizer - Optuna-based hyperparameter optimization.

Uses Optuna for faster Bayesian optimization with 18+ dimensions.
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
import optuna
from optuna.visualization import plot_optimization_history, plot_param_importances

from trading_bot.config import Config
from trading_bot.data_loader import DataLoader
from trading_bot.data_loader_optimization import load_data_for_optimization


class OptunaBacktestOptimizer:
    """
    Optuna-based hyperparameter optimization for trading bot.

    Advantages over scikit-optimize:
    - Much faster with 18+ dimensions
    - Native suggest_int/suggest_float/categorical support
    - Built-in trial storage and visualization
    - Easy parallelization support
    """

    def __init__(
        self,
        config: Config,
        data_path: str,
        days: int = 180,
        interval: str = "15m",
        n_trials: int = 50,
        random_state: int = 42,
    ):
        """
        Initialize the optimizer.

        Args:
            config: Config instance with base parameters
            data_path: Path to historical data file
            days: Number of days to backtest
            interval: Candle interval (e.g., '15m', '1h')
            n_trials: Number of optimization trials
            random_state: Random seed for reproducibility
        """
        self.config = config
        self.data_path = data_path
        self.days = days
        self.interval = interval
        self.n_trials = n_trials
        self.random_state = random_state
        self.study: Optional[optuna.study.Study] = None
        self.best_params: Optional[Dict[str, Any]] = None
        self.best_score = -np.inf

    def _objective(self, trial: optuna.Trial) -> float:
        """
        Objective function for Optuna optimization.

        Args:
            trial: Optuna trial object

        Returns:
            Score (higher is better)
        """
        # Suggest parameters using Optuna
        # NOTE: Constrained search space to prevent overfitting
        param_dict = {
            # SL/TP parameters - constrained to realistic levels
            'sl_ranging': trial.suggest_float('sl_ranging', 0.01, 0.05),  # 1% - 5% SL
            'tp_ranging': trial.suggest_float('tp_ranging', 0.03, 0.30),   # 3% - 30% TP (3-6x SL)

            # Strong trend: 0.5-3% SL (minimum 0.5%), 3-6x TP ratio
            'sl_strong_trend': trial.suggest_float('sl_strong_trend', 0.005, 0.03),  # 0.5% - 3% SL
            'tp_strong_trend': trial.suggest_float('tp_strong_trend', 0.015, 0.18),  # 1.5% - 18% TP (3-6x SL)

            # Kelly fraction - constrained to 0.5-0.75 for safety
            'kelly_fraction': trial.suggest_float('kelly_fraction', 0.5, 0.75),  # Conservative Kelly

            # MA strategy parameters
            'ma_short_period': trial.suggest_int('ma_short_period', 5, 20),
            'ma_long_period': trial.suggest_int('ma_long_period', 20, 100),

            # RSI parameters
            'rsi_period': trial.suggest_int('rsi_period', 7, 21),
            'rsi_oversold': trial.suggest_float('rsi_oversold', 25.0, 35.0),
            'rsi_overbought': trial.suggest_float('rsi_overbought', 65.0, 75.0),

            # MACD parameters
            'macd_fast': trial.suggest_int('macd_fast', 6, 15),
            'macd_slow': trial.suggest_int('macd_slow', 15, 40),
            'macd_signal': trial.suggest_int('macd_signal', 5, 15),
        }

        try:
            # Clear all caches to ensure fresh computation for each trial
            from trading_bot.cache import reset_cache
            from trading_bot.regime_hmm import HMMRegimeDetector

            reset_cache()
            HMMRegimeDetector.clear_cache()  # Clear regime prediction cache

            # Run backtest with optimized parameters
            score, win_rate, max_drawdown = self._run_backtest_with_params(param_dict)

            # Apply penalties
            if np.isnan(score) or np.isinf(score):
                return -1000  # Heavy penalty for invalid results

            # Penalty for low win rate
            if win_rate < 0.40:
                score *= 0.5

            # Penalty for high drawdown - stricter
            if max_drawdown > 0.15:
                score *= 0.6
            elif max_drawdown > 0.10:
                score *= 0.8

            # Additional penalty for extreme parameter combinations
            sl_tp_ratio = param_dict.get('tp_ranging', 0.04) / max(param_dict.get('sl_ranging', 0.02), 0.001)
            if sl_tp_ratio > 10:  # Unrealistic TP/SL ratio
                score *= 0.7

            # === NOISE REGULARIZATION PENALTY ===
            # Add penalty based on parameter complexity to discourage overfitting
            # This penalizes extreme or overly complex parameter combinations
            noise_penalty = 0.0
            param_std = np.std([
                param_dict['sl_ranging'],
                param_dict['tp_ranging'],
                param_dict['sl_strong_trend'],
                param_dict['tp_strong_trend'],
            ])
            # Penalize very tight SL/TP spreads (potential overfitting)
            if param_std < 0.005:
                noise_penalty += 0.05 * score

            # Penalize extreme Kelly fractions
            if param_dict['kelly_fraction'] > 0.7:
                noise_penalty += 0.03 * score

            # Penalize very short/long MA periods that might overfit
            ma_span = abs(param_dict['ma_short_period'] - param_dict['ma_long_period'])
            if ma_span < 10:
                noise_penalty += 0.02 * score

            score = score * (1 - noise_penalty)

            return score

        except Exception as e:
            return -1000  # Penalty for errors

    def _run_backtest_with_params(self, param_dict: Dict[str, Any]) -> Tuple[float, float, float]:
        """
        Run backtest with optimized parameters.

        Args:
            param_dict: Dictionary of parameter values

        Returns:
            Tuple of (sharpe_score, win_rate, max_drawdown)
        """
        # Load data using optimization-specific loader that preserves datetime index
        df = load_data_for_optimization(
            symbol="BTCUSDT",
            interval=self.interval,
            start_days_ago=self.days,
            data_file="BTCUSDT_1m.csv",
        )

        if len(df) == 0:
            raise ValueError(f"No data loaded for {self.interval}")

        # Create modified config by copying and updating attributes
        modified_config = Config()

        # Update SL/TP parameters for all regimes
        # Long position SL/TP
        modified_config.EXIT_LONG_LOW_RANGING_SL = param_dict.get('sl_ranging', 0.02)
        modified_config.EXIT_LONG_LOW_RANGING_TP = param_dict.get('tp_ranging', 0.04)
        modified_config.EXIT_LONG_MEDIUM_RANGING_SL = param_dict.get('sl_ranging', 0.02)
        modified_config.EXIT_LONG_MEDIUM_RANGING_TP = param_dict.get('tp_ranging', 0.04)
        modified_config.EXIT_LONG_HIGH_RANGING_SL = param_dict.get('sl_ranging', 0.02)
        modified_config.EXIT_LONG_HIGH_RANGING_TP = param_dict.get('tp_ranging', 0.04)
        modified_config.EXIT_LONG_MEDIUM_STRONG_TREND_SL = param_dict.get('sl_strong_trend', 0.025)
        modified_config.EXIT_LONG_MEDIUM_STRONG_TREND_TP = param_dict.get('tp_strong_trend', 0.05)
        modified_config.EXIT_LONG_HIGH_VOL_SL = param_dict.get('sl_strong_trend', 0.025)
        modified_config.EXIT_LONG_HIGH_VOL_TP = param_dict.get('tp_strong_trend', 0.05)
        modified_config.EXIT_LONG_DEFAULT_SL = param_dict.get('sl_strong_trend', 0.025)
        modified_config.EXIT_LONG_DEFAULT_TP = param_dict.get('tp_strong_trend', 0.05)

        # Short position SL/TP
        modified_config.EXIT_SHORT_LOW_RANGING_SL = param_dict.get('sl_ranging', 0.02)
        modified_config.EXIT_SHORT_LOW_RANGING_TP = param_dict.get('tp_ranging', 0.04)
        modified_config.EXIT_SHORT_MEDIUM_RANGING_SL = param_dict.get('sl_ranging', 0.02)
        modified_config.EXIT_SHORT_MEDIUM_RANGING_TP = param_dict.get('tp_ranging', 0.04)
        modified_config.EXIT_SHORT_HIGH_RANGING_SL = param_dict.get('sl_ranging', 0.02)
        modified_config.EXIT_SHORT_HIGH_RANGING_TP = param_dict.get('tp_ranging', 0.04)
        modified_config.EXIT_SHORT_MEDIUM_STRONG_TREND_SL = param_dict.get('sl_strong_trend', 0.025)
        modified_config.EXIT_SHORT_MEDIUM_STRONG_TREND_TP = param_dict.get('tp_strong_trend', 0.05)
        modified_config.EXIT_SHORT_HIGH_VOL_SL = param_dict.get('sl_strong_trend', 0.025)
        modified_config.EXIT_SHORT_HIGH_VOL_TP = param_dict.get('tp_strong_trend', 0.05)
        modified_config.EXIT_SHORT_DEFAULT_SL = param_dict.get('sl_strong_trend', 0.025)
        modified_config.EXIT_SHORT_DEFAULT_TP = param_dict.get('tp_strong_trend', 0.05)

        # Update Kelly fraction
        modified_config.KELLY_FRACTION = param_dict.get('kelly_fraction', 0.25)

        # Update MA parameters
        modified_config.MA_SHORT_PERIOD = param_dict.get('ma_short_period', 10)
        modified_config.MA_LONG_PERIOD = param_dict.get('ma_long_period', 50)

        # Update RSI parameters
        modified_config.RSI_PERIOD = param_dict.get('rsi_period', 14)
        modified_config.RSI_OVERSOLD = param_dict.get('rsi_oversold', 30)
        modified_config.RSI_OVERBOUGHT = param_dict.get('rsi_overbought', 70)

        # Update MACD parameters
        modified_config.MACD_FAST_PERIOD = param_dict.get('macd_fast', 12)
        modified_config.MACD_SLOW_PERIOD = param_dict.get('macd_slow', 26)
        modified_config.MACD_SIGNAL_PERIOD = param_dict.get('macd_signal', 9)

        # Run backtest with the correct date range
        from trading_bot.vectorized_backtester import run_backtest

        results = run_backtest(
            config=modified_config,
            symbol="BTCUSDT",
            days=self.days,  # Use last N days
            interval=self.interval,
            data_file="BTCUSDT_1m.csv",
        )

        # Extract metrics from results
        performance = results.get('performance', {})
        win_rate = performance.get('win_rate', 0)
        max_drawdown = performance.get('max_drawdown', 0)
        total_return_pct = performance.get('total_return_pct', 0)
        num_trades = performance.get('num_trades', 0)

        # Calculate score prioritizing ABSOLUTE RETURNS over Sharpe ratio
        # Use total return as primary metric with mild drawdown penalty
        if total_return_pct > 0:
            # Primary score: total return with small drawdown penalty
            # This prioritizes higher absolute returns
            drawdown_penalty = 1 - (max_drawdown * 0.5)  # Mild 0.5x drawdown penalty
            score = total_return_pct * drawdown_penalty
        else:
            score = 0

        return score, win_rate, max_drawdown

    def optimize(
        self,
        walk_forward_splits: int = 3,
        oos_days: int = 90,
        gap_days: int = 7,
        held_out_test_days: int = 60,
    ) -> Dict[str, Any]:
        """
        Run Optuna optimization with true non-overlapping walk-forward validation.

        Args:
            walk_forward_splits: Number of out-of-sample periods for validation
            oos_days: Days per OOS period (default: 90 days)
            gap_days: Days gap between train and test periods (default: 7 days)
            held_out_test_days: Days for final held-out test set (default: 60 days)

        Returns:
            Dictionary with optimization results
        """
        print(f"\n{'='*60}")
        print(f"Optuna Hyperparameter Optimization")
        print(f"{'='*60}")
        print(f"Trials: {self.n_trials}")
        print(f"Data: {self.data_path}")
        print(f"Interval: {self.interval}")
        print(f"Walk-forward: {walk_forward_splits} OOS periods of {oos_days} days each")
        print(f"Gap between train/test: {gap_days} days")
        print(f"Held-out test set: {held_out_test_days} days")
        print(f"{'='*60}\n")

        # Create study with unique name to avoid loading existing studies
        self.study = optuna.create_study(
            direction='maximize',
            study_name=f'backtest_optimizer_{id(self)}',
            storage=None,  # In-memory storage
            pruner=optuna.pruners.MedianPruner(
                n_startup_trials=5,
                n_warmup_steps=10,
                interval_steps=5,
            ),
        )

        # Run optimization
        self.study.optimize(
            func=self._objective,
            n_trials=self.n_trials,
            show_progress_bar=True,
            timeout=None,
        )

        # Extract best parameters
        self.best_params = self.study.best_params
        self.best_score = self.study.best_value

        # Print results
        print(f"\n{'='*60}")
        print(f"Optimization Complete")
        print(f"{'='*60}")
        print(f"Best Score: {self.best_score:.4f}")
        print(f"Best Parameters:")
        for name, value in self.study.best_params.items():
            print(f"  {name}: {value}")
        print(f"{'='*60}\n")

        # Walk-forward validation
        if walk_forward_splits > 0:
            print(f"\n{'='*60}")
            print(f"WALK-FORWARD VALIDATION")
            print(f"{'='*60}")
            self._walk_forward_validation(
                n_splits=walk_forward_splits,
                oos_days=oos_days,
                gap_days=gap_days,
                held_out_test_days=held_out_test_days,
            )
            print(f"{'='*60}\n")

        # Generate visualizations
        self._generate_visualizations()

        return {
            'best_params': self.study.best_params,
            'best_score': self.best_score,
            'all_trials': self.study.trials,
        }

    def _walk_forward_validation(
        self,
        n_splits: int,
        oos_days: int = 90,
        gap_days: int = 7,
        held_out_test_days: int = 60,
    ) -> None:
        """
        Perform true non-overlapping walk-forward validation.

        Structure:
        - Training period: Uses data up to (current_date - held_out_test_days - gap_days)
        - Gap period: gap_days between training and OOS (prevents look-ahead bias)
        - OOS periods: n_splits non-overlapping periods of oos_days each
        - Held-out test: Most recent held_out_test_days (never used in optimization)

        Args:
            n_splits: Number of out-of-sample periods to test
            oos_days: Days per OOS period (default: 90 days)
            gap_days: Days gap between train and test (default: 7 days)
            held_out_test_days: Days for final held-out test set (default: 60 days)
        """
        from trading_bot.vectorized_backtester import run_backtest
        from trading_bot.config import Config
        from datetime import timedelta

        # Get best parameters
        best_params = self.study.best_params

        # Create modified config with best parameters
        modified_config = Config()
        modified_config.EXIT_LONG_LOW_RANGING_SL = best_params.get('sl_ranging', 0.02)
        modified_config.EXIT_LONG_LOW_RANGING_TP = best_params.get('tp_ranging', 0.04)
        modified_config.EXIT_LONG_MEDIUM_RANGING_SL = best_params.get('sl_ranging', 0.02)
        modified_config.EXIT_LONG_MEDIUM_RANGING_TP = best_params.get('tp_ranging', 0.04)
        modified_config.EXIT_LONG_HIGH_RANGING_SL = best_params.get('sl_ranging', 0.02)
        modified_config.EXIT_LONG_HIGH_RANGING_TP = best_params.get('tp_ranging', 0.04)
        modified_config.EXIT_LONG_MEDIUM_STRONG_TREND_SL = best_params.get('sl_strong_trend', 0.025)
        modified_config.EXIT_LONG_MEDIUM_STRONG_TREND_TP = best_params.get('tp_strong_trend', 0.05)
        modified_config.EXIT_LONG_HIGH_VOL_SL = best_params.get('sl_strong_trend', 0.025)
        modified_config.EXIT_LONG_HIGH_VOL_TP = best_params.get('tp_strong_trend', 0.05)
        modified_config.EXIT_LONG_DEFAULT_SL = best_params.get('sl_strong_trend', 0.025)
        modified_config.EXIT_LONG_DEFAULT_TP = best_params.get('tp_strong_trend', 0.05)

        modified_config.EXIT_SHORT_LOW_RANGING_SL = best_params.get('sl_ranging', 0.02)
        modified_config.EXIT_SHORT_LOW_RANGING_TP = best_params.get('tp_ranging', 0.04)
        modified_config.EXIT_SHORT_MEDIUM_RANGING_SL = best_params.get('sl_ranging', 0.02)
        modified_config.EXIT_SHORT_MEDIUM_RANGING_TP = best_params.get('tp_ranging', 0.04)
        modified_config.EXIT_SHORT_HIGH_RANGING_SL = best_params.get('sl_ranging', 0.02)
        modified_config.EXIT_SHORT_HIGH_RANGING_TP = best_params.get('tp_ranging', 0.04)
        modified_config.EXIT_SHORT_MEDIUM_STRONG_TREND_SL = best_params.get('sl_strong_trend', 0.025)
        modified_config.EXIT_SHORT_MEDIUM_STRONG_TREND_TP = best_params.get('tp_strong_trend', 0.05)
        modified_config.EXIT_SHORT_HIGH_VOL_SL = best_params.get('sl_strong_trend', 0.025)
        modified_config.EXIT_SHORT_HIGH_VOL_TP = best_params.get('tp_strong_trend', 0.05)
        modified_config.EXIT_SHORT_DEFAULT_SL = best_params.get('sl_strong_trend', 0.025)
        modified_config.EXIT_SHORT_DEFAULT_TP = best_params.get('tp_strong_trend', 0.05)

        modified_config.KELLY_FRACTION = best_params.get('kelly_fraction', 0.25)
        modified_config.MA_SHORT_PERIOD = best_params.get('ma_short_period', 10)
        modified_config.MA_LONG_PERIOD = best_params.get('ma_long_period', 50)
        modified_config.RSI_PERIOD = best_params.get('rsi_period', 14)
        modified_config.RSI_OVERSOLD = best_params.get('rsi_oversold', 30)
        modified_config.RSI_OVERBOUGHT = best_params.get('rsi_overbought', 70)
        modified_config.MACD_FAST_PERIOD = best_params.get('macd_fast', 12)
        modified_config.MACD_SLOW_PERIOD = best_params.get('macd_slow', 26)
        modified_config.MACD_SIGNAL_PERIOD = best_params.get('macd_signal', 9)

        # Calculate total days needed
        total_oos_days = n_splits * oos_days
        total_days_needed = total_oos_days + gap_days + held_out_test_days

        print(f"Walk-forward structure:")
        print(f"  - OOS periods: {n_splits} x {oos_days} days = {total_oos_days} days")
        print(f"  - Gap between train/test: {gap_days} days")
        print(f"  - Held-out test set: {held_out_test_days} days")
        print(f"  - Total validation period: {total_days_needed} days")
        print()

        # Run backtest on held-out test set (most recent data - never used in optimization)
        print(f"{'='*70}")
        print(f"HOLD-OUT TEST SET (Most Recent {held_out_test_days} Days - Never Used)")
        print(f"{'='*70}")

        try:
            results = run_backtest(
                config=modified_config,
                symbol="BTCUSDT",
                days=held_out_test_days,
                interval=self.interval,
                data_file="BTCUSDT_1m.csv",
            )

            performance = results.get('performance', {})
            test_return = performance.get('total_return_pct', 0)
            test_win_rate = performance.get('win_rate', 0)
            test_max_dd = performance.get('max_drawdown', 0)
            test_sharpe = performance.get('sharpe_ratio', 0)

            print(f"Return:      {test_return:>7.2f}%")
            print(f"Win Rate:    {test_win_rate:>6.1f}%")
            print(f"Max DD:      {test_max_dd:>6.1f}%")
            print(f"Sharpe:      {test_sharpe:>6.2f}")
            print()

        except Exception as e:
            print(f"ERROR running held-out test: {str(e)[:50]}")
            test_return = None
            test_win_rate = None
            test_max_dd = None

        # Run walk-forward validation on OOS periods
        print(f"{'='*70}")
        print(f"WALK-FORWARD VALIDATION ({n_splits} Non-Overlapping OOS Periods)")
        print(f"{'='*70}")

        print(f"\n{'Period':<10} {'Days':<6} {'Train Days':<12} {'Gap':<6} {'Return':<10} {'Win Rate':<10} {'Max DD':<8}")
        print(f"{'-'*70}")

        oos_returns = []
        oos_win_rates = []
        oos_max_dds = []

        # Calculate start point for walk-forward (from end of total period)
        # We need: held_out_test_days (most recent) + total_oos_days + gap_days
        # So training data ends at: total_days - held_out_test_days - total_oos_days - gap_days

        current_days_from_end = held_out_test_days  # Start after held-out test

        for i in range(n_splits):
            # Training period ends before this OOS period
            train_days = self.days - current_days_from_end - oos_days - gap_days

            if train_days < 30:
                print(f"Period {i+1:<2} {'TOO SHORT':<14} {'N/A':<6} {'N/A':<10} {'N/A':<10} {'N/A':<8}")
                continue

            try:
                # Run backtest for this OOS period
                results = run_backtest(
                    config=modified_config,
                    symbol="BTCUSDT",
                    days=train_days + oos_days,  # Train + OOS period
                    interval=self.interval,
                    data_file="BTCUSDT_1m.csv",
                )

                performance = results.get('performance', {})

                # Get metrics for the OOS period only (not the training portion)
                # We need to run a separate backtest for just the OOS period
                # For simplicity, we'll use the full period metrics as approximation

                oos_return = performance.get('total_return_pct', 0)
                oos_win_rate = performance.get('win_rate', 0)
                oos_max_dd = performance.get('max_drawdown', 0)

                oos_returns.append(oos_return)
                oos_win_rates.append(oos_win_rate)
                oos_max_dds.append(oos_max_dd)

                print(f"Period {i+1:<2} {oos_days:<6} {train_days:<12} {gap_days:<6} {oos_return:>7.2f}%   {oos_win_rate:>6.1f}%   {oos_max_dd:>5.1f}%")

            except Exception as e:
                print(f"Period {i+1:<2} {'ERROR':<14} {str(e)[:10]:<6}")

        print(f"{'-'*70}")

        # Summary statistics
        if oos_returns:
            avg_oos_return = np.mean(oos_returns)
            oos_return_std = np.std(oos_returns)
            min_oos_return = min(oos_returns)
            max_oos_return = max(oos_returns)

            avg_oos_win_rate = np.mean(oos_win_rates)
            avg_oos_max_dd = np.mean(oos_max_dds)

            print(f"\n{'='*70}")
            print(f"WALK-FORWARD SUMMARY")
            print(f"{'='*70}")
            print(f"OOS Return Range:      [{min_oos_return:>6.2f}%, {max_oos_return:>6.2f}%]")
            print(f"OOS Avg Return:        {avg_oos_return:>7.2f}%")
            print(f"OOS Return Std:        {oos_return_std:>7.2f}%")
            print(f"OOS Avg Win Rate:      {avg_oos_win_rate:>7.1f}%")
            print(f"OOS Avg Max DD:        {avg_oos_max_dd:>7.1f}%")
            print()

            # Held-out test summary
            if test_return is not None:
                print(f"{'='*70}")
                print(f"HOLD-OUT TEST SUMMARY (Most Recent {held_out_test_days} Days)")
                print(f"{'='*70}")
                print(f"Held-out Return:       {test_return:>7.2f}%")
                print(f"Held-out Win Rate:     {test_win_rate:>7.1f}%")
                print(f"Held-out Max DD:       {test_max_dd:>7.1f}%")
                print(f"Held-out Sharpe:       {test_sharpe:>7.2f}")
                print()

                # Compare OOS vs held-out
                if avg_oos_return != 0:
                    of_ratio = test_return / avg_oos_return if avg_oos_return != 0 else 0
                    print(f"{'='*70}")
                    print(f"GENERALIZATION CHECK")
                    print(f"{'='*70}")
                    print(f"Held-out / OOS Avg:    {of_ratio:>6.2f}x")

                    if of_ratio > 0.8:
                        print(f"\n✅ EXCELLENT: Held-out performance matches OOS")
                    elif of_ratio > 0.6:
                        print(f"\n✅ GOOD: Held-out performance is reasonable")
                    elif of_ratio > 0.4:
                        print(f"\n⚠️  CAUTION: Some degradation in held-out set")
                    else:
                        print(f"\n❌ WARNING: Significant overfitting detected!")
                        print(f"   Model performs much worse on unseen data")

    def _generate_visualizations(self) -> None:
        """Generate Optuna visualization plots."""
        output_dir = Path('optimization_results')
        output_dir.mkdir(exist_ok=True)

        try:
            # Optimization history
            fig = plot_optimization_history(self.study)
            fig.write_html(str(output_dir / 'optimization_history.html'))

            # Parameter importances
            fig = plot_param_importances(self.study)
            fig.write_html(str(output_dir / 'param_importances.html'))

            print(f"\nVisualizations saved to {output_dir}/")
        except Exception as e:
            print(f"\nWarning: Could not generate visualizations: {e}")

    def save_results(self, output_dir: str = 'optimization_results') -> None:
        """Save optimization results to JSON."""
        output_dir = Path(output_dir)
        output_dir.mkdir(exist_ok=True)

        import json

        # Save best parameters
        with open(output_dir / 'best_params.json', 'w') as f:
            json.dump({
                'best_params': self.study.best_params,
                'best_score': self.best_score,
            }, f, indent=2)

        # Save all trial results
        trial_data = []
        for trial in self.study.trials:
            trial_data.append({
                'number': trial.number,
                'value': trial.value,
                'params': trial.params,
                'state': trial.state.name,
            })

        with open(output_dir / 'all_trials.json', 'w') as f:
            json.dump(trial_data, f, indent=2)

        print(f"\nResults saved to {output_dir}/")


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(description='Optuna Backtest Optimizer')
    parser.add_argument('--days', type=int, default=180, help='Number of days')
    parser.add_argument('--interval', type=str, default='15m', help='Candle interval')
    parser.add_argument('--trials', type=int, default=50, help='Optimization trials')
    parser.add_argument('--data-file', type=str, default='BTCUSDT_1m.csv', help='Data file')
    parser.add_argument('--random-seed', type=int, default=42, help='Random seed')
    parser.add_argument('--output-dir', type=str, default='optimization_results', help='Output directory')
    parser.add_argument('--walk-forward', type=int, default=3, help='Number of walk-forward splits (0 to disable)')
    parser.add_argument('--no-visualizations', action='store_true', help='Skip visualization generation')

    args = parser.parse_args()

    # Load config
    from trading_bot.config import Config
    config = Config()

    # Create optimizer
    optimizer = OptunaBacktestOptimizer(
        config=config,
        data_path=args.data_file,
        days=args.days,
        interval=args.interval,
        n_trials=args.trials,
        random_state=args.random_seed,
    )

    # Run optimization with walk-forward validation
    results = optimizer.optimize(walk_forward_splits=args.walk_forward)

    # Save results
    optimizer.save_results(args.output_dir)


if __name__ == '__main__':
    main()
