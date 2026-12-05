"""
Stochastic RSI Strategy.

Generates buy signals when StochRSI %K crosses above %D in oversold territory (<20),
and sell signals when StochRSI %K crosses below %D in overbought territory (>80).
More sensitive than regular RSI, generates faster signals in ranging markets.
"""

import logging
import pandas as pd
from typing import Any, Dict

from .base import Strategy
from ..config import StrategyConfig
from ..models import Position, Signal
from ..risk_manager import RiskManager
from .helpers.vectorized_runner import run_stochrsi_strategy_vectorized

logger = logging.getLogger(__name__)


class StochRSIStrategy(Strategy):
    """
    Stochastic RSI strategy.

    StochRSI = Stochastic Oscillator applied to RSI values.

    Generates buy signals when %K crosses above %D in oversold territory (<20),
    and sell signals when %K crosses below %D in overbought territory (>80).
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
        self.rsi_period = config.rsi_period or 14
        self.stoch_k_period = config.stochrsi_k_period or 9
        self.stoch_d_period = config.stochrsi_d_period or 3
        self.oversold_level = config.stochrsi_oversold_level or 20
        self.overbought_level = config.stochrsi_overbought_level or 80
        self.watchlist = config.watchlist
        self.risk_manager = risk_manager
        self.timeframe = config.timeframe
        self._previous_k: dict[str, float] = {}
        self._previous_d: dict[str, float] = {}

        logger.info(f"StochRSIStrategy initialized: rsi_period={self.rsi_period}, "
                   f"k_period={self.stoch_k_period}, d_period={self.stoch_d_period}, "
                   f"oversold={self.oversold_level}, overbought={self.overbought_level}, "
                   f"timeframe={self.timeframe}")

    def get_name(self) -> str:
        """Get strategy name."""
        return "StochRSI"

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
        Generate signals based on StochRSI.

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
        vectorized_result = run_stochrsi_strategy_vectorized(
            df=df,
            symbol=symbol,
            rsi_period=self.rsi_period,
            k_period=self.stoch_k_period,
            d_period=self.stoch_d_period,
            oversold_level=self.oversold_level,
            overbought_level=self.overbought_level,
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

 