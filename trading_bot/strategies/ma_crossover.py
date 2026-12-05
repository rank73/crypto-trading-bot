"""
Moving Average Crossover Strategy.

Generates buy signals when short MA crosses above long MA,
and sell signals when short MA crosses below long MA.
"""

import logging
import pandas as pd
from typing import Any, Dict
from .base import Strategy
from ..config import StrategyConfig
from ..models import Position, Signal
from ..risk_manager import RiskManager
from .helpers.vectorized_runner import run_ma_strategy_vectorized

logger = logging.getLogger(__name__)


class MovingAverageCrossoverStrategy(Strategy):
    """
    Simple moving average crossover strategy.

    Generates buy signals when short MA crosses above long MA,
    and sell signals when short MA crosses below long MA.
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
        self.short_period = config.short_period
        self.long_period = config.long_period
        self.min_crossover_pct = config.min_crossover_pct
        self.watchlist = config.watchlist
        self.risk_manager = risk_manager
        self.timeframe = config.timeframe
        self._previous_ma_short: dict[str, float] = {}
        self._previous_ma_long: dict[str, float] = {}

        logger.info(f"MovingAverageCrossoverStrategy initialized: short={self.short_period}, long={self.long_period}, "
                   f"min_crossover={self.min_crossover_pct}%, timeframe={self.timeframe}")

    def get_name(self) -> str:
        """Get strategy name."""
        return "MA_Crossover"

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
        Generate signals based on MA crossover.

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
        vectorized_result = run_ma_strategy_vectorized(
            df=df,
            symbol=symbol,
            short_period=self.short_period,
            long_period=self.long_period,
            min_crossover_pct=self.min_crossover_pct,
            logger=logger,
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
