"""
Kelly-style position sizing module for dynamic position sizing based on regime risk.

This module provides Kelly criterion-based position sizing that adjusts position
sizes based on strategy performance and regime risk levels.
"""

from dataclasses import dataclass
from typing import Dict, Optional
from enum import Enum


class RegimeType(str):
    """Market regime types for risk adjustment."""
    LOW_RANGING = "low_ranging"
    MEDIUM_RANGING = "medium_ranging"
    HIGH_RANGING = "high_ranging"
    STRONG_TREND = "strong_trend"
    MEAN_REVERTING = "mean_reverting"
    HIGH_VOLATILITY = "high_volatility"


@dataclass
class KellyConfig:
    """Configuration for Kelly position sizing."""
    # Kelly fraction (conservative multiplier)
    # 1.0 = full Kelly, 0.5 = half-Kelly, 0.25 = quarter-Kelly (recommended)
    kelly_fraction: float = 0.25

    # Regime risk multipliers (adjust Kelly based on regime)
    # Lower values reduce position size in risky regimes
    regime_risk_multipliers: Dict[str, float] = None

    # Position size bounds
    min_position_pct: float = 0.01  # 1% minimum
    max_position_pct: float = 0.20  # 20% maximum

    # Minimum win rate required to use Kelly
    min_win_rate: float = 0.45

    # Minimum Sharpe ratio required
    min_sharpe_ratio: float = 0.5

    def __post_init__(self):
        """Validate configuration."""
        if not 0 < self.kelly_fraction <= 1:
            raise ValueError("kelly_fraction must be between 0 and 1")

        if self.min_position_pct >= self.max_position_pct:
            raise ValueError("min_position_pct must be less than max_position_pct")

        if self.regime_risk_multipliers is None:
            self.regime_risk_multipliers = {
                'low_ranging': 1.0,
                'medium_ranging': 1.0,
                'high_ranging': 0.8,
                'strong_trend': 0.9,
                'mean_reverting': 1.0,
                'high_volatility': 0.6
            }

    def get_regime_multiplier(self, regime: str) -> float:
        """Get risk multiplier for a specific regime."""
        regime_key = regime.lower().replace(' ', '_')
        return self.regime_risk_multipliers.get(regime_key, 1.0)


@dataclass
class StrategyStats:
    """Performance statistics for Kelly calculation."""
    win_rate: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    profit_factor: float = 0.0
    sharpe_ratio: float = 0.0
    trade_count: int = 0

    @property
    def payoff_ratio(self) -> float:
        """Calculate payoff ratio (avg win / avg loss)."""
        if self.avg_loss == 0:
            return 0.0
        return self.avg_win / self.avg_loss


class KellyPositionSizer:
    """
    Calculates position sizes using Kelly criterion with regime adjustments.

    This class provides Kelly-style position sizing that respects regime risk
    levels and adjusts position sizes based on strategy performance.
    """

    def __init__(self, config: KellyConfig):
        """
        Initialize Kelly position sizer.

        Args:
            config: Kelly configuration with risk parameters
        """
        self.config = config

    def calculate_kelly_fraction(self, stats: StrategyStats) -> Optional[float]:
        """
        Calculate Kelly fraction based on strategy statistics.

        Args:
            stats: Strategy performance statistics

        Returns:
            Kelly fraction (0-1) or None if stats don't meet minimum requirements
        """
        # Check minimum requirements
        if stats.trade_count < 10:
            return None

        if stats.win_rate < self.config.min_win_rate:
            return None

        if stats.sharpe_ratio < self.config.min_sharpe_ratio:
            return None

        # Calculate Kelly fraction
        # f = (p * b - q) / b
        # where:
        #   p = win rate
        #   b = payoff ratio (avg win / avg loss)
        #   q = 1 - p (loss rate)

        p = stats.win_rate
        q = 1 - p
        b = stats.payoff_ratio

        if b <= 0:
            return None

        # Kelly formula
        kelly = (p * b - q) / b

        # Apply conservative fraction
        kelly = kelly * self.config.kelly_fraction

        # Ensure non-negative
        return max(0, kelly)

    def calculate_position_size(
        self,
        kelly_fraction: float,
        account_balance: float,
        regime: str,
        max_position_value: float = None
    ) -> float:
        """
        Calculate position size in USDT based on Kelly fraction and regime.

        Args:
            kelly_fraction: Kelly fraction from calculate_kelly_fraction()
            account_balance: Current account balance in USDT
            regime: Current market regime type
            max_position_value: Optional maximum position value in USDT

        Returns:
            Position size in USDT
        """
        if kelly_fraction is None or kelly_fraction <= 0:
            # Use minimum position if Kelly is invalid
            min_pct = self.config.min_position_pct
            return account_balance * min_pct

        # Apply regime risk multiplier
        regime_multiplier = self.config.get_regime_multiplier(regime)
        adjusted_kelly = kelly_fraction * regime_multiplier

        # Calculate position size
        position_value = account_balance * adjusted_kelly

        # Apply bounds
        min_value = account_balance * self.config.min_position_pct
        max_value = account_balance * self.config.max_position_pct

        if max_position_value:
            max_value = min(max_value, max_position_value)

        position_value = max(min_value, min(position_value, max_value))

        return position_value

    def get_recommended_position(
        self,
        stats: StrategyStats,
        account_balance: float,
        regime: str,
        max_position_value: float = None
    ) -> Dict:
        """
        Get complete position sizing recommendation.

        Args:
            stats: Strategy performance statistics
            account_balance: Current account balance in USDT
            regime: Current market regime type
            max_position_value: Optional maximum position value in USDT

        Returns:
            Dictionary with position sizing recommendations
        """
        # Calculate Kelly fraction
        kelly = self.calculate_kelly_fraction(stats)

        if kelly is None:
            # Kelly not recommended - use conservative sizing
            return {
                'kelly_fraction': None,
                'position_value': account_balance * self.config.min_position_pct,
                'position_pct': self.config.min_position_pct,
                'regime_multiplier': self.config.get_regime_multiplier(regime),
                'recommendation': 'conservative',
                'reason': 'Insufficient statistics or poor performance'
            }

        # Calculate position size
        position_value = self.calculate_position_size(
            kelly, account_balance, regime, max_position_value
        )

        position_pct = (position_value / account_balance) * 100

        # Determine recommendation
        if position_pct <= 2:
            recommendation = 'conservative'
        elif position_pct <= 5:
            recommendation = 'moderate'
        else:
            recommendation = 'aggressive'

        return {
            'kelly_fraction': kelly,
            'position_value': position_value,
            'position_pct': position_pct,
            'regime_multiplier': self.config.get_regime_multiplier(regime),
            'recommendation': recommendation,
            'reason': f'Kelly-based sizing with {regime} regime adjustment'
        }


class KellyPositionSizerManager:
    """
    Manages Kelly position sizing across multiple strategies.
    """

    def __init__(self, config: KellyConfig):
        """
        Initialize Kelly position sizer manager.

        Args:
            config: Kelly configuration
        """
        self.config = config
        self._sizers: Dict[str, KellyPositionSizer] = {}

    def get_sizer(self, strategy_name: str) -> KellyPositionSizer:
        """Get or create a Kelly position sizer for a strategy."""
        if strategy_name not in self._sizers:
            self._sizers[strategy_name] = KellyPositionSizer(self.config)
        return self._sizers[strategy_name]

    def calculate_all_positions(
        self,
        stats_dict: Dict[str, StrategyStats],
        account_balance: float,
        regime: str
    ) -> Dict[str, Dict]:
        """
        Calculate position sizes for all strategies.

        Args:
            stats_dict: Dictionary mapping strategy names to their stats
            account_balance: Current account balance
            regime: Current market regime

        Returns:
            Dictionary mapping strategy names to position recommendations
        """
        results = {}
        for strategy_name, stats in stats_dict.items():
            sizer = self.get_sizer(strategy_name)
            results[strategy_name] = sace.get_recommended_position(
                stats, account_balance, regime
            )
        return results
