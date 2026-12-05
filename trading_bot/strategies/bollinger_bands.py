"""
Bollinger Bands Strategy.

Generates buy signals when price crosses below the lower band (oversold),
and sell signals when price crosses above the upper band (overbought).
"""

import logging
import pandas as pd
from typing import Any, Dict

from .base import Strategy
from ..config import StrategyConfig
from ..models import Position, Signal
from ..risk_manager import RiskManager
from .helpers.vectorized_runner import run_bollinger_bands_strategy_vectorized

logger = logging.getLogger(__name__)


class BollingerBandsStrategy(Strategy):
    """
    Bollinger Bands strategy.

    Generates buy signals when price crosses below the lower band (oversold),
    and sell signals when price crosses above the upper band (overbought).
    Works well in ranging/sideways markets.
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
        self.bb_period = config.bb_period or 20
        self.bb_std_dev = config.bb_std_dev or 2.0
        self.watchlist = config.watchlist
        self.risk_manager = risk_manager
        self.timeframe = config.timeframe

        logger.info(f"BollingerBandsStrategy initialized: period={self.bb_period}, "
                   f"std_dev={self.bb_std_dev}, timeframe={self.timeframe}")

    def get_name(self) -> str:
        """Get strategy name."""
        return "BollingerBands"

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
        Generate signals based on Bollinger Bands using vectorized operations.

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
        vectorized_result = run_bollinger_bands_strategy_vectorized(
            df=df,
            symbol=symbol,
            bb_period=self.bb_period,
            bb_std_dev=self.bb_std_dev,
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