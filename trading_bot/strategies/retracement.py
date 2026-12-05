"""
Retracement Strategy.

Generates counter-trend signals when price retraces to key support/resistance levels
after a directional swing. Uses Fibonacci retracement levels (38.2%, 50%, 61.8%)
with configurable tolerance to detect high-probability reversal entries.
"""

import logging
import pandas as pd
from typing import Any, Dict, List, Optional

from .base import Strategy
from ..config import StrategyConfig
from ..models import Position, Signal
from ..risk_manager import RiskManager
from .helpers.vectorized_runner import run_retracement_strategy_vectorized

logger = logging.getLogger(__name__)


class RetracementStrategy(Strategy):
    """
    Retracement strategy for detecting pullbacks to key levels.

    Identifies swing highs/lows and generates signals when price retraces
    to Fibonacci retracement levels (38.2%, 50%, 61.8%) with tolerance.
    Best suited for ranging and weak trend regimes.
    """

    def __init__(
        self,
        config: StrategyConfig,
        risk_manager=None
    ):
        """
        Initialize the strategy.

        Args:
            config: StrategyConfig object with all parameters
            risk_manager: Risk manager for position sizing (optional)
        """
        super().__init__(config, config.warmup_signals)
        self.config = config
        self.lookback = config.retracement_lookback or 20
        self.retracement_levels = config.retracement_levels or [0.382, 0.5, 0.618]
        self.tolerance_pct = config.retracement_tolerance_pct or 0.5
        self.min_swing_pct = config.retracement_min_swing_pct or 2.0
        self.watchlist = config.watchlist
        self.risk_manager = risk_manager
        self.timeframe = config.timeframe

        logger.info(f"RetracementStrategy initialized: lookback={self.lookback}, "
                   f"levels={self.retracement_levels}, tolerance={self.tolerance_pct}%, "
                   f"min_swing={self.min_swing_pct}%, timeframe={self.timeframe}")

    def get_name(self) -> str:
        """Get strategy name."""
        return "Retracement"

    def get_config(self) -> StrategyConfig:
        """Get the strategy configuration."""
        return self.config

    async def generate_signals(
        self,
        df: pd.DataFrame,
        symbol: str,
        current_positions: dict[str, Position],
        risk_manager: RiskManager
    ):
        """
        Generate signals based on retracement levels.

        Args:
            df: DataFrame with OHLCV data (loaded from CSV)
            symbol: Symbol for this candle (passed explicitly, not from df)
            current_positions: Current open positions
            risk_manager: Risk manager for position sizing

        Returns:
            List of trade signals
        """
        from ..models import Signal

        # Call vectorized runner for signal generation
        vectorized_result = run_retracement_strategy_vectorized(
            df=df,
            symbol=symbol,
            lookback=self.lookback,
            retracement_levels=self.retracement_levels,
            tolerance_pct=self.tolerance_pct,
            min_swing_pct=self.min_swing_pct,
            logger=logger
        )

        # Convert dict signals to Signal dataclasses and apply risk management
        signals = []
        current_price = vectorized_result['signals'][-1]['price'] if vectorized_result['signals'] else float(df['close'].iloc[-1])
        for signal_dict in vectorized_result['signals']:
            size = self.risk_manager.calculate_position_size(signal_dict['symbol'], signal_dict['price']) if self.risk_manager else 10.0
            signal_data = {
                'symbol': signal_dict['symbol'],
                'side': signal_dict['side'].lower(),
                'size': size,
                'price': signal_dict['price'],
                'confidence': signal_dict['confidence'],
                'strategy_name': self.get_name(),
                'timestamp': signal_dict['timestamp'],
            }
            signals.append(Signal.from_dict(signal_data))

        return signals
