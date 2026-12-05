"""
Stochastic Oscillator Strategy.

Generates buy signals when Stoch %K crosses above %D in oversold territory (<20),
and sell signals when Stoch %K crosses below %D in overbought territory (>80).
Faster signal generation than RSI, works well in ranging markets.
"""

import logging
import pandas as pd

from .base import Strategy
from ..config import StrategyConfig
from ..models import Position, Signal
from ..risk_manager import RiskManager
from .helpers.vectorized_runner import run_stochastic_strategy_vectorized

logger = logging.getLogger(__name__)


class StochasticStrategy(Strategy):
    """
    Stochastic Oscillator strategy.

    The Stochastic Oscillator compares a closing price to a range of prices over a
    given period. It's a momentum indicator that measures the location of the
    closing price relative to the high-low range.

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
        self.k_period = config.k_period or 14
        self.d_period = config.d_period or 3
        self.oversold_level = config.oversold_level or 20
        self.overbought_level = config.overbought_level or 80
        self.watchlist = config.watchlist
        self.risk_manager = risk_manager
        self.timeframe = config.timeframe

        logger.info(f"StochasticStrategy initialized: k_period={self.k_period}, "
                   f"d_period={self.d_period}, oversold={self.oversold_level}, "
                   f"overbought={self.overbought_level}, timeframe={self.timeframe}")

    def get_name(self) -> str:
        """Get strategy name."""
        return "Stochastic"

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
        Generate signals based on Stochastic Oscillator using vectorized operations.

        Args:
            df: DataFrame with OHLCV data (loaded from CSV)
            symbol: Symbol for this candle (passed explicitly, not from df)
            current_positions: Current open positions
            risk_manager: Risk manager for position sizing

        Returns:
            List of trade signals
        """
        from ..models import Signal

        full_config = getattr(self, "full_config", None)

        vectorized_result = run_stochastic_strategy_vectorized(
            df=df,
            symbol=symbol,
            k_period=self.k_period,
            d_period=self.d_period,
            oversold_level=self.oversold_level,
            overbought_level=self.overbought_level,
            logger=logger,
            config=full_config,
            current_bar_only=True,
        )

        signals = []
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

 