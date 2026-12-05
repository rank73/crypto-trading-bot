"""
Signal processor module for signal fetching and processing.
Handles strategy signal generation and market data fetching.
"""

import asyncio
import inspect
import logging
from typing import Optional, List, Dict, Any, TYPE_CHECKING

import pandas as pd

from .models import Signal, DataError
from .connector import ExchangeConnector
from .risk_manager import RiskManager
from .strategy import Strategy
from .strategy_manager import StrategyManager

if TYPE_CHECKING:
    from .position_manager import PositionManager

logger = logging.getLogger(__name__)


class SignalProcessor:
    """Handles signal fetching and processing from strategies."""

    def __init__(
        self,
        connector: ExchangeConnector,
        risk_manager: RiskManager,
        strategy: Optional[Strategy] = None,
        strategy_manager: Optional[StrategyManager] = None,
        strategy_signal_interval: int = 10,
        position_manager: Optional["PositionManager"] = None,
        engine_config: Optional[Any] = None,
    ):
        self.connector = connector
        self.risk_manager = risk_manager
        # Main Config (regime flags, IL, cooldowns). StrategyConfig on individual
        # strategies is for per-strategy params only — backtest/paper alignment
        # requires the engine-level Config here (see alignment pass 2026-06-07).
        self.engine_config = engine_config
        # TradeEngine passes StrategyManager as `strategy`; normalize both attrs.
        if isinstance(strategy, StrategyManager):
            self.strategy_manager = strategy
            self.strategy = None
        else:
            self.strategy = strategy
            self.strategy_manager = strategy_manager
        self._strategy_signal_interval = strategy_signal_interval
        self._last_strategy_run = 0
        self.position_manager = position_manager

    async def get_strategy_signals(
        self,
        per_candle_context: Optional[Dict[str, Any]] = None,
        live_regime: Optional[Dict[str, Any]] = None,
    ) -> Optional[List[Signal]]:
        """
        Get trade signals from the strategy or StrategyManager.

        Args:
            per_candle_context: Optional dense per-candle state (INTEGRATION Phase 0).
                Forwarded to StrategyManager.generate_all_signals when parity mode
                threads state from ShadowRunner before signal generation.
            live_regime: Optional HMM regime dict from LiveRegimeService (Phase 1).

        Returns:
            List of trade signals if strategy available, None otherwise
        """
        if not self.strategy and not self.strategy_manager:
            logger.debug("No strategy configured, skipping signal generation")
            raise DataError("No strategy configured")

        current_time = asyncio.get_event_loop().time()

        # Wall-clock throttle (live only). interval <= 0 disables guard (diagnostic
        # iter-limited runs). Backtest/replay bypasses SignalProcessor entirely.
        if (
            self._strategy_signal_interval > 0
            and current_time - self._last_strategy_run < self._strategy_signal_interval
        ):
            logger.debug("Signal interval not reached, skipping strategy run")
            return None

        try:
            if self.strategy_manager:
                config = self.engine_config
                if config is None:
                    first_strategy = (
                        self.strategy_manager.strategies[0]
                        if self.strategy_manager.strategies
                        else None
                    )
                    if not hasattr(first_strategy, "config") or first_strategy.config is None:
                        raise ValueError(
                            "StrategyManager must have at least one strategy with a valid config"
                        )
                    config = first_strategy.config
                    logger.debug(
                        "SignalProcessor falling back to StrategyConfig; "
                        "pass engine_config for full regime/IL parity"
                    )
                current_positions = {}
                if self.position_manager:
                    saved_positions = await self.position_manager.get_all_positions()
                    if isinstance(saved_positions, dict):
                        current_positions = saved_positions
                    else:
                        current_positions = {pos.symbol: pos for pos in saved_positions}
                signals = await self.strategy_manager.generate_all_signals(
                    self.connector,
                    current_positions,
                    self.risk_manager,
                    config,
                    per_candle_context=per_candle_context,
                    live_regime=live_regime,
                )
                if hasattr(self.strategy_manager, "mark_signal_received"):
                    self.strategy_manager.mark_signal_received()
                self._last_strategy_run = current_time
                return signals if signals else None

            if self.strategy:
                if not hasattr(self.strategy, "config") or self.strategy.config is None:
                    raise ValueError("Strategy must have a valid config")
                config = self.strategy.config
                current_positions = {}
                if self.position_manager:
                    saved_positions = await self.position_manager.get_all_positions()
                    if isinstance(saved_positions, dict):
                        current_positions = saved_positions
                    else:
                        current_positions = {pos.symbol: pos for pos in saved_positions}
                symbols_to_analyze = list(config.watchlist)
                signals: List[Signal] = []

                for symbol in symbols_to_analyze:
                    symbol_data = await self.connector.fetch_ohlcv(symbol, config.timeframe)
                    symbol_df = pd.DataFrame(
                        symbol_data,
                        columns=["timestamp", "open", "high", "low", "close", "volume"],
                    )
                    symbol_df["timestamp"] = pd.to_datetime(symbol_df["timestamp"], unit="s")

                    call_kwargs: Dict[str, Any] = {}
                    if per_candle_context is not None:
                        sig_params = inspect.signature(self.strategy.generate_signals).parameters
                        if "per_candle_context" in sig_params:
                            call_kwargs["per_candle_context"] = per_candle_context

                    symbol_signals = await self.strategy.generate_signals(
                        symbol_df,
                        symbol,
                        current_positions,
                        self.risk_manager,
                        **call_kwargs,
                    )
                    if hasattr(self.strategy, "mark_signal_received"):
                        self.strategy.mark_signal_received()
                    signals.extend(symbol_signals)

                self._last_strategy_run = current_time
                return signals if signals else None

            logger.debug("No strategy configured")
            raise DataError("No strategy configured")
        except DataError:
            raise
        except Exception as e:
            logger.error(f"Error getting strategy signals: {e}")
            raise DataError(f"Failed to get strategy signals: {e}") from e