"""
Regime allocator module for dynamic strategy selection based on market regime.

This module provides regime-to-strategy mapping that dynamically selects and weights
strategies based on the detected market regime type.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional
from enum import Enum


class RegimeType(Enum):
    """Market regime types for strategy allocation."""
    LOW_RANGING = "low_ranging"
    STRONG_TREND = "strong_trend"
    HIGH_RANGING = "high_ranging"
    MEAN_REVERTING = "mean_reverting"
    HIGH_VOLATILITY = "high_volatility"
    MEDIUM_RANGING = "medium_ranging"


@dataclass
class RegimeStrategyConfig:
    """Configuration for strategies active in a specific regime."""
    enabled_strategies: List[str]
    weights: Dict[str, float]
    confidence_threshold: float

    def __post_init__(self):
        """Validate strategy configuration."""
        if not self.enabled_strategies:
            raise ValueError("enabled_strategies cannot be empty")

        if not self.weights:
            raise ValueError("weights cannot be empty")

        # Normalize weights to sum to 1.0
        total = sum(self.weights.values())
        if total == 0:
            raise ValueError("Strategy weights must sum to non-zero value")

        normalized = {k: v / total for k, v in self.weights.items()}
        self.weights = normalized

        # Validate confidence threshold
        if not 0 <= self.confidence_threshold <= 1:
            raise ValueError("confidence_threshold must be between 0 and 1")


class RegimeAllocator:
    """
    Allocates strategies based on detected market regime.

    This class provides regime-to-strategy mapping that dynamically selects
    and weights strategies based on the detected market regime type.
    """

    def __init__(self, allocation_config: Dict):
        """
        Initialize regime allocator with allocation configuration.

        Args:
            allocation_config: Dictionary mapping regime types to strategy configs
        """
        self.allocation_config = allocation_config
        self._regime_configs: Dict[str, RegimeStrategyConfig] = {}
        self._load_config()

    def _load_config(self) -> None:
        """Load and validate regime strategy configurations."""
        for regime_name, config in self.allocation_config.items():
            try:
                regime_config = RegimeStrategyConfig(
                    enabled_strategies=config.get('enabled_strategies', []),
                    weights=config.get('weights', {}),
                    confidence_threshold=config.get('confidence_threshold', 0.60)
                )
                self._regime_configs[regime_name] = regime_config
            except (ValueError, KeyError) as e:
                raise ValueError(f"Invalid configuration for regime '{regime_name}': {e}")

    def get_strategies_for_regime(self, regime: str) -> RegimeStrategyConfig:
        """
        Get the strategy configuration for a specific regime.

        Args:
            regime: The detected market regime type

        Returns:
            RegimeStrategyConfig for the specified regime
        """
        if regime not in self._regime_configs:
            # Fall back to default configuration
            return self._regime_configs.get('default', self._get_default_config())

        return self._regime_configs[regime]

    def _get_default_config(self) -> RegimeStrategyConfig:
        """Get default strategy configuration."""
        return RegimeStrategyConfig(
            enabled_strategies=['ma', 'rsi', 'macd'],
            weights={'ma': 0.4, 'rsi': 0.35, 'macd': 0.25},
            confidence_threshold=0.60
        )

    def get_enabled_strategies(self, regime: str) -> List[str]:
        """
        Get list of enabled strategies for a specific regime.

        Args:
            regime: The detected market regime type

        Returns:
            List of enabled strategy names
        """
        config = self.get_strategies_for_regime(regime)
        return config.enabled_strategies

    def get_strategy_weights(self, regime: str) -> Dict[str, float]:
        """
        Get normalized strategy weights for a specific regime.

        Args:
            regime: The detected market regime type

        Returns:
            Dictionary mapping strategy names to normalized weights
        """
        config = self.get_strategies_for_regime(regime)
        return config.weights

    def get_confidence_threshold(self, regime: str) -> float:
        """
        Get the minimum confidence threshold for a specific regime.

        Args:
            regime: The detected market regime type

        Returns:
            Minimum confidence threshold (0.0 to 1.0)
        """
        config = self.get_strategies_for_regime(regime)
        return config.confidence_threshold

    def allocate_strategies(self, regime: str) -> Dict[str, float]:
        """
        Allocate strategies for a specific regime with normalized weights.

        Args:
            regime: The detected market regime type

        Returns:
            Dictionary mapping strategy names to their allocated weights
        """
        enabled = self.get_enabled_strategies(regime)
        weights = self.get_strategy_weights(regime)

        # Return only weights for enabled strategies
        return {strategy: weights[strategy] for strategy in enabled if strategy in weights}

    def get_all_regimes(self) -> List[str]:
        """Get list of all configured regime types."""
        return list(self._regime_configs.keys())

    def validate_regime(self, regime: str) -> bool:
        """
        Validate if a regime is configured.

        Args:
            regime: The regime type to validate

        Returns:
            True if regime is configured, False otherwise
        """
        return regime in self._regime_configs or regime == 'default'
