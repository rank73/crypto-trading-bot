"""
Trading strategies package.
Contains individual strategy implementations.
"""

from .ma_crossover import MovingAverageCrossoverStrategy
from .rsi import RSIStrategy
from .stochastic import StochasticStrategy
from .stochrsi import StochRSIStrategy
from .macd import MACDStrategy
from .bollinger_bands import BollingerBandsStrategy

# Phase 0: Optimization layer modules
from .regime_allocator import RegimeAllocator
from .weight_optimizer import WeightOptimizer, WeightOptimizerConfig, StrategyPerformance
from .kelly_position_sizer import KellyPositionSizer, KellyConfig, StrategyStats

# Import RegimeType from kelly_position_sizer (where it's defined)
from .kelly_position_sizer import RegimeType

__all__ = [
    "MovingAverageCrossoverStrategy",
    "RSIStrategy",
    "StochasticStrategy",
    "StochRSIStrategy",
    "MACDStrategy",
    "BollingerBandsStrategy",
    # Phase 0: Optimization layer
    "RegimeAllocator",
    "RegimeType",
    "WeightOptimizer",
    "WeightOptimizerConfig",
    "StrategyPerformance",
    "KellyPositionSizer",
    "KellyConfig",
    "StrategyStats",
]
