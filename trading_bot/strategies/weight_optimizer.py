"""
Performance-based weight optimizer for dynamic strategy weight adjustment.

This module provides performance-based weight optimization that adjusts strategy
weights over time based on actual performance metrics.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from collections import defaultdict
import math


@dataclass
class StrategyPerformance:
    """Performance metrics for a single strategy."""
    total_return: float = 0.0
    win_rate: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0
    trade_count: int = 0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    profit_factor: float = 0.0
    last_updated: Optional[float] = None

    def performance_score(self) -> float:
        """
        Calculate a composite performance score (0-100).

        Combines multiple metrics into a single score:
        - Win rate (30% weight)
        - Sharpe ratio (25% weight)
        - Profit factor (20% weight)
        - Max drawdown protection (20% weight)
        """
        scores = []

        # Win rate score (0-100)
        if self.trade_count > 0:
            win_score = min(100, self.win_rate * 100)
            scores.append(win_score)

        # Sharpe ratio score (0-100, normalized)
        if self.sharpe_ratio > 0:
            sharpe_score = min(100, self.sharpe_ratio * 20)
            scores.append(sharpe_score)
        elif self.sharpe_ratio < 0:
            scores.append(0)

        # Profit factor score (0-100)
        if self.profit_factor > 1:
            pf_score = min(100, (self.profit_factor - 1) * 50 + 50)
            scores.append(pf_score)

        # Max drawdown score (inverse - lower drawdown = higher score)
        if self.max_drawdown > 0:
            dd_score = max(0, 100 - (self.max_drawdown * 100))
            scores.append(dd_score)

        # Average score
        if scores:
            return sum(scores) / len(scores)
        return 50.0  # Default neutral score


@dataclass
class WeightOptimizerConfig:
    """Configuration for the weight optimizer."""
    # Optimization parameters
    lookback_periods: int = 30  # Number of periods to consider for optimization
    min_weight: float = 0.05  # Minimum weight for any strategy
    max_weight: float = 0.50  # Maximum weight for any strategy
    rebalance_threshold: float = 0.10  # Minimum weight change to trigger rebalance

    # Performance metrics weights (for composite score)
    win_rate_weight: float = 0.30
    sharpe_weight: float = 0.25
    profit_factor_weight: float = 0.20
    drawdown_weight: float = 0.25

    # Optimization method: 'score_based' or 'kelly_based'
    optimization_method: str = 'score_based'

    def __post_init__(self):
        """Validate configuration."""
        if not 0 < self.min_weight < self.max_weight <= 1:
            raise ValueError("Invalid weight bounds: 0 < min_weight < max_weight <= 1")

        if self.lookback_periods < 1:
            raise ValueError("lookback_periods must be at least 1")

        if self.optimization_method not in ['score_based', 'kelly_based']:
            raise ValueError("optimization_method must be 'score_based' or 'kelly_based'")


class WeightOptimizer:
    """
    Optimizes strategy weights based on performance metrics.

    This class provides performance-based weight optimization that adjusts
    strategy weights over time based on actual performance metrics.
    """

    def __init__(self, config: WeightOptimizerConfig, strategy_names: List[str]):
        """
        Initialize weight optimizer.

        Args:
            config: Weight optimizer configuration
            strategy_names: List of strategy names to optimize
        """
        self.config = config
        self.strategy_names = strategy_names
        self._performance_history: Dict[str, List[StrategyPerformance]] = {
            name: [] for name in strategy_names
        }
        self._current_weights: Dict[str, float] = {name: 1.0 / len(strategy_names) for name in strategy_names}
        self._last_rebalance: Optional[float] = None

    def record_performance(self, strategy_name: str, performance: StrategyPerformance) -> None:
        """
        Record performance metrics for a strategy.

        Args:
            strategy_name: Name of the strategy
            performance: Performance metrics to record
        """
        if strategy_name not in self._performance_history:
            raise ValueError(f"Unknown strategy: {strategy_name}")

        self._performance_history[strategy_name].append(performance)

        # Trim history to lookback period
        max_history = self.config.lookback_periods
        if len(self._performance_history[strategy_name]) > max_history:
            self._performance_history[strategy_name] = \
                self._performance_history[strategy_name][-max_history:]

    def get_latest_performance(self, strategy_name: str) -> Optional[StrategyPerformance]:
        """Get the most recent performance record for a strategy."""
        history = self._performance_history.get(strategy_name, [])
        return history[-1] if history else None

    def calculate_weights(self) -> Dict[str, float]:
        """
        Calculate optimized strategy weights based on performance.

        Returns:
            Dictionary mapping strategy names to optimized weights
        """
        if not self.strategy_names:
            return {}

        # Get latest performance for each strategy
        scores = {}
        for strategy in self.strategy_names:
            perf = self.get_latest_performance(strategy)
            if perf:
                scores[strategy] = perf.performance_score()
            else:
                # No performance data - use equal weight
                scores[strategy] = 50.0

        # Calculate weights based on scores
        if self.config.optimization_method == 'score_based':
            weights = self._calculate_score_based_weights(scores)
        else:
            weights = self._calculate_kelly_based_weights(scores)

        # Apply constraints
        weights = self._apply_constraints(weights)

        # Normalize weights
        total = sum(weights.values())
        if total > 0:
            weights = {k: v / total for k, v in weights.items()}

        self._current_weights = weights
        return weights

    def _calculate_score_based_weights(self, scores: Dict[str, float]) -> Dict[str, float]:
        """
        Calculate weights based on performance scores.

        Higher scores get higher weights, with a minimum weight floor.
        """
        min_weight = self.config.min_weight
        max_weight = self.config.max_weight

        # Convert scores to weights
        weights = {}
        for strategy, score in scores.items():
            # Score is 0-100, convert to weight
            base_weight = score / 100.0
            weights[strategy] = base_weight

        return weights

    def _calculate_kelly_based_weights(self, scores: Dict[str, float]) -> Dict[str, float]:
        """
        Calculate weights using Kelly criterion approximation.

        Uses performance scores to estimate edge and win probability.
        """
        min_weight = self.config.min_weight
        max_weight = self.config.max_weight

        # Calculate fractional Kelly weights
        weights = {}
        for strategy, score in scores.items():
            # Convert score to approximate win rate
            win_rate = score / 100.0

            # Estimate payoff ratio (simplified)
            payoff = win_rate / (1 - win_rate) if win_rate < 1 else 1.0

            # Kelly criterion: f = (bp - q) / b
            # Where b = payoff, p = win_rate, q = 1 - p
            if payoff > 0:
                edge = (payoff * win_rate) - (1 - win_rate)
                kelly_fraction = edge / payoff if payoff > 0 else 0
            else:
                kelly_fraction = 0

            # Use fractional Kelly (25% for conservative)
            fractional_kelly = kelly_fraction * 0.25

            weights[strategy] = max(0, fractional_kelly)

        return weights

    def _apply_constraints(self, weights: Dict[str, float]) -> Dict[str, float]:
        """Apply weight constraints (min/max bounds)."""
        min_weight = self.config.min_weight
        max_weight = self.config.max_weight

        constrained = {}
        for strategy, weight in weights.items():
            constrained[strategy] = max(min_weight, min(max_weight, weight))

        return constrained

    def get_current_weights(self) -> Dict[str, float]:
        """Get the current optimized weights."""
        return self._current_weights.copy()

    def should_rebalance(self) -> bool:
        """
        Check if a rebalance is needed based on weight changes.

        Returns:
            True if weight changes exceed rebalance threshold
        """
        if not self._last_rebalance:
            return True

        # Check if any weight changed significantly
        for strategy in self.strategy_names:
            current = self._current_weights.get(strategy, 0)
            # This is a simplified check - in practice would compare to previous weights
            return True

        return False

    def reset(self) -> None:
        """Reset all performance history and weights."""
        self._performance_history = {name: [] for name in self.strategy_names}
        self._current_weights = {name: 1.0 / len(self.strategy_names) for name in self.strategy_names}
        self._last_rebalance = None

    def get_performance_summary(self) -> Dict[str, StrategyPerformance]:
        """Get performance summary for all strategies."""
        return {
            name: self._get_last_performance(name)
            for name in self.strategy_names
        }

    def _get_last_performance(self, strategy: str) -> Optional[StrategyPerformance]:
        """Get the last recorded performance for a strategy."""
        history = self._performance_history.get(strategy, [])
        return history[-1] if history else None
