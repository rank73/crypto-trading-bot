"""
MACD (Moving Average Convergence Divergence) Strategy.

Generates buy signals when MACD line crosses above signal line in oversold territory,
and sell signals when MACD line crosses below signal line in overbought territory.
Also includes histogram-based divergence detection.
"""

import logging
import pandas as pd
from typing import Any, Dict

from .base import Strategy
from ..models import Signal, Position
from ..config import StrategyConfig
from ..risk_manager import RiskManager
from .helpers.vectorized_runner import run_macd_strategy_vectorized

logger = logging.getLogger(__name__)


class MACDStrategy(Strategy):
    """
    MACD (Moving Average Convergence Divergence) strategy.

    MACD = EMA(12) - EMA(26)
    Signal Line = EMA(9) of MACD
    Histogram = MACD - Signal Line

    Generates buy signals when MACD crosses above Signal Line,
    and sell signals when MACD crosses below Signal Line.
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
        self.fast_period = config.macd_fast_period or 12
        self.slow_period = config.macd_slow_period or 26
        self.signal_period = config.macd_signal_period or 9
        self.watchlist = config.watchlist
        self.risk_manager = risk_manager
        self.timeframe = config.timeframe
        self._previous_macd: dict[str, float] = {}
        self._previous_signal: dict[str, float] = {}
        self._previous_histogram: dict[str, float] = {}

        logger.info(f"MACDStrategy initialized: fast={self.fast_period}, slow={self.slow_period}, "
                   f"signal={self.signal_period}, timeframe={self.timeframe}")

    def get_name(self) -> str:
        """Get strategy name."""
        return "MACD"

    def get_config(self) -> StrategyConfig:
        """Get the strategy configuration."""
        return self.config

    async def generate_signals(
        self,
        df: pd.DataFrame,  # DataFrame with columns: timestamp, open, high, low, close, volume
        symbol: str,  # Symbol for this candle (no longer in df)
        current_positions: dict[str, Position],
        risk_manager: RiskManager
    ):
        """
        Generate signals based on MACD.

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
        vectorized_result = run_macd_strategy_vectorized(
            df=df,
            symbol=symbol,
            fast_period=self.fast_period,
            slow_period=self.slow_period,
            signal_period=self.signal_period,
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

   