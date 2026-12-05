"""
Phase 0 Integration Module for Vectorized Backtester.

This module integrates the Phase 0 optimization layer modules:
- RegimeAllocator: Dynamic strategy selection based on market regime
- WeightOptimizer: Performance-based weight adjustment over time
- KellyPositionSizer: Kelly criterion position sizing with regime risk

Provides a unified interface for the vectorized backtester to use all three modules.
"""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass
import logging

import pandas as pd
import numpy as np

# Use lazy imports to avoid circular dependency
# These are imported inside methods where needed
from trading_bot.config import StrategyConfig
from trading_bot.strategies.kelly_position_sizer import StrategyStats


@dataclass
class OptimizedSignal:
    """Enhanced signal with optimization layer metadata."""
    timestamp: Any
    symbol: str
    side: str
    price: float
    confidence: float
    action: str
    reason: str
    regime: str
    strategy_name: str
    strategy_weight: float
    position_size_usdt: float
    kelly_fraction: Optional[float]
    regime_multiplier: float


class Phase0Optimizer:
    """
    Unified optimizer that integrates all Phase 0 modules.

    Provides a single interface for:
    1. Regime-adaptive strategy allocation
    2. Performance-based weight optimization
    3. Kelly-style position sizing
    """

    def __init__(self, config: StrategyConfig, logger: logging.Logger = None):
        """
        Initialize the Phase 0 optimizer.

        Args:
            config: StrategyConfig with all optimization parameters
            logger: Optional logger for debug output
        """
        self.config = config
        self.logger = logger or logging.getLogger(__name__)

        # Get strategy names for initialization
        strategy_names = list(config.REGIME_STRATEGY_ALLOCATION.get('default', {}).get('enabled_strategies', ['ma', 'rsi', 'macd']))

        # Lazy initialization of modules to avoid circular imports
        self._regime_allocator = None
        self._kelly_sizer = None
        self._weight_optimizer = None

        # Performance tracking
        self._performance_history: Dict[str, List] = {
            name: [] for name in strategy_names
        }
        self._current_weights: Dict[str, float] = {name: 1.0 / len(strategy_names) for name in strategy_names}

        self.logger.info(f"Phase0Optimizer initialized with strategies: {strategy_names}")

    def _get_regime_allocator(self):
        """Lazy initialization of RegimeAllocator."""
        if self._regime_allocator is None:
            from trading_bot.strategies import RegimeAllocator
            self._regime_allocator = RegimeAllocator(self.config.REGIME_STRATEGY_ALLOCATION)
        return self._regime_allocator

    def _get_kelly_sizer(self):
        """Lazy initialization of KellyPositionSizer."""
        if self._kelly_sizer is None:
            from trading_bot.strategies import KellyPositionSizer, KellyConfig
            kelly_cfg = KellyConfig(
                kelly_fraction=self.config.KELLY_POSITION_SIZING['kelly_fraction'],
                regime_risk_multipliers=self.config.KELLY_POSITION_SIZING['regime_risk_multipliers'],
                min_position_pct=self.config.KELLY_POSITION_SIZING['min_position_pct'],
                max_position_pct=self.config.KELLY_POSITION_SIZING['max_position_pct'],
                min_win_rate=self.config.KELLY_POSITION_SIZING['min_win_rate'],
                min_sharpe_ratio=self.config.KELLY_POSITION_SIZING['min_sharpe_ratio'],
            )
            self._kelly_sizer = KellyPositionSizer(config=kelly_cfg)
        return self._kelly_sizer

    def _get_weight_optimizer(self):
        """Lazy initialization of WeightOptimizer."""
        if self._weight_optimizer is None:
            from trading_bot.strategies import WeightOptimizer, WeightOptimizerConfig
            strategy_names = list(self.config.REGIME_STRATEGY_ALLOCATION.get('default', {}).get('enabled_strategies', ['ma', 'rsi', 'macd']))
            weight_cfg = WeightOptimizerConfig(
                lookback_periods=self.config.WEIGHT_OPTIMIZER['lookback_periods'],
                min_weight=self.config.WEIGHT_OPTIMIZER['min_weight'],
                max_weight=self.config.WEIGHT_OPTIMIZER['max_weight'],
                rebalance_threshold=self.config.WEIGHT_OPTIMIZER['rebalance_threshold'],
                optimization_method=self.config.WEIGHT_OPTIMIZER['optimization_method'],
            )
            self._weight_optimizer = WeightOptimizer(
                config=weight_cfg,
                strategy_names=strategy_names,
            )
        return self._weight_optimizer

    def get_enabled_strategies(self, regime: str) -> List[str]:
        """
        Get list of enabled strategies for a specific regime.

        Args:
            regime: Current market regime type

        Returns:
            List of enabled strategy names
        """
        return self._get_regime_allocator().get_enabled_strategies(regime)

    def get_strategy_weights(self, regime: str) -> Dict[str, float]:
        """
        Get normalized strategy weights for a specific regime.

        Args:
            regime: Current market regime type

        Returns:
            Dictionary mapping strategy names to weights
        """
        return self._get_regime_allocator().get_strategy_weights(regime)

    def get_confidence_threshold(self, regime: str) -> float:
        """
        Get minimum confidence threshold for a specific regime.

        Args:
            regime: Current market regime type

        Returns:
            Minimum confidence threshold (0.0 to 1.0)
        """
        return self._get_regime_allocator().get_confidence_threshold(regime)

    def record_strategy_performance(self, strategy_name: str, performance) -> None:
        """
        Record performance metrics for a strategy.

        Args:
            strategy_name: Name of the strategy
            performance: Performance metrics to record
        """
        if strategy_name not in self._performance_history:
            self._performance_history[strategy_name] = []

        self._performance_history[strategy_name].append(performance)

        # Trim to lookback period
        max_history = self.config.WEIGHT_OPTIMIZER['lookback_periods']
        if len(self._performance_history[strategy_name]) > max_history:
            self._performance_history[strategy_name] = \
                self._performance_history[strategy_name][-max_history:]

    def calculate_optimal_weights(self) -> Dict[str, float]:
        """
        Calculate optimized strategy weights based on performance.

        Returns:
            Dictionary mapping strategy names to optimized weights
        """
        # Get latest performance for each strategy
        scores = {}
        for strategy in self._performance_history.keys():
            history = self._performance_history[strategy]
            if history:
                last_perf = history[-1]
                score = last_perf.performance_score()
                scores[strategy] = score
            else:
                scores[strategy] = 50.0

        # Calculate weights based on scores
        min_weight = self.config.WEIGHT_OPTIMIZER['min_weight']
        max_weight = self.config.WEIGHT_OPTIMIZER['max_weight']

        weights = {}
        for strategy, score in scores.items():
            # Convert score to weight
            base_weight = score / 100.0
            weights[strategy] = max(min_weight, min(max_weight, base_weight))

        # Normalize weights
        total = sum(weights.values())
        if total > 0:
            weights = {k: v / total for k, v in weights.items()}

        self._current_weights = weights
        return weights

    def get_current_weights(self) -> Dict[str, float]:
        """Get the current optimized weights."""
        return self._current_weights.copy()

    def calculate_position_size(
        self,
        strategy_name: str,
        account_balance: float,
        regime: str,
        win_rate: float = 0.0,
        avg_win: float = 0.0,
        avg_loss: float = 0.0,
        sharpe_ratio: float = 0.0,
    ) -> Dict[str, float]:
        """
        Calculate position size using Kelly criterion.

        Args:
            strategy_name: Name of the strategy
            account_balance: Current account balance in USDT
            regime: Current market regime type
            win_rate: Strategy win rate
            avg_win: Average win amount
            avg_loss: Average loss amount
            sharp_ratio: Strategy Sharpe ratio

        Returns:
            Dictionary with position sizing recommendations
        """
        stats = StrategyStats(
            win_rate=win_rate,
            avg_win=avg_win,
            avg_loss=avg_loss,
            sharpe_ratio=sharpe_ratio,
        )

        return self.kelly_sizer.get_recommended_position(
            stats=stats,
            account_balance=account_balance,
            regime=regime,
        )

    def process_signal(
        self,
        signal: Dict[str, Any],
        account_balance: float,
        regime: str,
    ) -> Optional[OptimizedSignal]:
        """
        Process a raw signal and add optimization layer metadata.

        Args:
            signal: Raw signal dict from strategy
            account_balance: Current account balance
            regime: Current market regime

        Returns:
            OptimizedSignal with metadata, or None if filtered out
        """
        strategy_name = signal.get('strategy', 'unknown')
        confidence = signal.get('confidence', 0.0)

        # Check confidence threshold
        threshold = self.get_confidence_threshold(regime)
        if confidence < threshold:
            self.logger.debug(f"Signal filtered: confidence {confidence} < threshold {threshold}")
            return None

        # Get strategy weight
        weights = self.get_strategy_weights(regime)
        strategy_weight = weights.get(strategy_name, 0.33)

        # Calculate position size using Kelly
        position_info = self.calculate_position_size(
            strategy_name=strategy_name,
            account_balance=account_balance,
            regime=regime,
        )

        position_size = position_info.get('position_value', account_balance * 0.01)

        return OptimizedSignal(
            timestamp=signal['timestamp'],
            symbol=signal['symbol'],
            side=signal['side'],
            price=signal['price'],
            confidence=signal['confidence'],
            action=signal['action'],
            reason=signal['reason'],
            regime=regime,
            strategy_name=strategy_name,
            strategy_weight=strategy_weight,
            position_size_usdt=position_size,
            kelly_fraction=position_info.get('kelly_fraction'),
            regime_multiplier=position_info.get('regime_multiplier', 1.0),
        )

    def get_performance_summary(self) -> Dict[str, Any]:
        """Get performance summary for all strategies."""
        return {
            name: self._get_last_performance(name)
            for name in self._performance_history.keys()
        }

    def _get_last_performance(self, strategy: str) -> Optional[Any]:
        """Get the last recorded performance for a strategy."""
        history = self._performance_history.get(strategy, [])
        return history[-1] if history else None
