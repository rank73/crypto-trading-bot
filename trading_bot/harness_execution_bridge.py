"""
Harness execution bridge — delegates ExecutionEngine to execute_trades signal processing.

Uses process_execute_trades_signal() from vectorized_backtester for exact harness parity.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

import pandas as pd

from trading_bot.vectorized_backtester import (
    ExecuteTradesRuntime,
    init_execute_trades_runtime,
    process_execute_trades_signal,
    process_harness_mark_to_market,
)

logger = logging.getLogger(__name__)


@dataclass
class HarnessExecutionState:
    """Expose bridge state for ExecutionEngine sync."""

    runtime: ExecuteTradesRuntime
    closed_trades: List[Dict[str, Any]] = field(default_factory=list)
    _open_position_ids: Set[int] = field(default_factory=set)

    @property
    def open_positions(self) -> List[Dict[str, Any]]:
        return self.runtime.open_positions

    @property
    def capital(self) -> float:
        return self.runtime.capital


class HarnessExecutionBridge:
    """Incremental harness signal processor backed by execute_trades helpers."""

    def __init__(
        self,
        config: Any,
        df: pd.DataFrame,
        *,
        initial_capital: float,
        commission: float,
        use_regime_adaptation: bool = True,
        slippage_basis_pct: float = 0.08,
        slippage_high_vol_multiplier: float = 1.5,
        slippage_extreme_vol_multiplier: float = 2.0,
        exit_on_opposite_signal: bool = False,
        check_protective_stops_per_candle: bool = True,
        performance_tracker: Any = None,
    ):
        self.config = config
        self.df = df
        self.commission = commission
        self.use_regime_adaptation = use_regime_adaptation
        self.slippage_basis_pct = slippage_basis_pct
        self.slippage_high_vol_multiplier = slippage_high_vol_multiplier
        self.slippage_extreme_vol_multiplier = slippage_extreme_vol_multiplier
        self.exit_on_opposite_signal = exit_on_opposite_signal
        self.check_protective_stops_per_candle = check_protective_stops_per_candle
        self.performance_tracker = performance_tracker

        runtime, static = init_execute_trades_runtime(
            config,
            initial_capital=initial_capital,
            use_regime_adaptation=use_regime_adaptation,
        )
        self._static = static
        self.state = HarnessExecutionState(runtime=runtime)
        # Wave 1 PR4 / P1: always create+preload funding store when accrual ON
        # (even if df is empty/short — cache covers live window).
        if getattr(config, "ENABLE_FUNDING_ACCRUAL", False):
            try:
                from trading_bot.funding import maybe_create_funding_store

                self.state.runtime.funding_store = maybe_create_funding_store(
                    config, df if df is not None and len(df) else None
                )
            except Exception as err:
                logger.warning("[HarnessBridge] funding store init failed: %s", err)

    @property
    def last_entry_skip_reason(self) -> Optional[str]:
        """Most recent entry skip from process_execute_trades_signal (or None)."""
        return getattr(self.state.runtime, "last_entry_skip_reason", None)

    def update_market_df(self, df: Optional[pd.DataFrame]) -> None:
        """Refresh OHLCV frame; keep funding_store (preload is independent of df)."""
        if df is None:
            return
        self.df = df
        # Ensure funding store still usable after df refresh (recreate only if empty).
        if not getattr(self.config, "ENABLE_FUNDING_ACCRUAL", False):
            return
        store = getattr(self.state.runtime, "funding_store", None)
        if store is not None and getattr(store, "events", None):
            return
        try:
            from trading_bot.funding import maybe_create_funding_store

            self.state.runtime.funding_store = maybe_create_funding_store(
                self.config, df if len(df) else None
            )
        except Exception as err:
            logger.warning("[HarnessBridge] funding store refresh failed: %s", err)

    def process_signal(self, signal: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Process one pre-filtered harness signal. Returns newly closed trade dicts."""
        newly_closed = process_execute_trades_signal(
            self.state.runtime,
            signal,
            self.df,
            self.config,
            commission=self.commission,
            static=self._static,
            slippage_basis_pct=self.slippage_basis_pct,
            slippage_high_vol_multiplier=self.slippage_high_vol_multiplier,
            slippage_extreme_vol_multiplier=self.slippage_extreme_vol_multiplier,
            exit_on_opposite_signal=self.exit_on_opposite_signal,
            check_protective_stops_per_candle=self.check_protective_stops_per_candle,
            performance_tracker=self.performance_tracker,
            logger=logger,
        )
        self.state.closed_trades.extend(newly_closed)
        return newly_closed

    def sync_open_positions_from_engine(
        self,
        engine_entries: List[Dict[str, Any]],
        *,
        capital: float,
    ) -> None:
        """Align harness runtime open book with ExecutionEngine (e.g. after ledger restore)."""
        runtime = self.state.runtime
        engine_ids = {id(entry["position"]) for entry in engine_entries}
        bridge_ids = {id(entry["position"]) for entry in runtime.open_positions}
        if engine_ids == bridge_ids and len(engine_entries) == len(runtime.open_positions):
            runtime.capital = capital
            return

        from trading_bot.execution_helpers import ensure_trade_exit_freeze

        hydrated: List[Dict[str, Any]] = []
        for entry in engine_entries:
            position = entry["position"]
            trade = dict(entry.get("trade") or {})
            trade.setdefault("symbol", getattr(position, "symbol", trade.get("symbol")))
            trade.setdefault("side", getattr(position, "side", trade.get("side")))
            trade.setdefault("entry_price", getattr(position, "entry_price", trade.get("entry_price")))
            trade.setdefault(
                "position_size",
                getattr(position, "size", trade.get("position_size") or trade.get("size")),
            )
            trade.setdefault("size", trade.get("position_size"))
            trade.setdefault("stop_loss", getattr(position, "stop_loss", trade.get("stop_loss")))
            trade.setdefault("take_profit", getattr(position, "take_profit", trade.get("take_profit")))
            if trade.get("regime") is None:
                trade["regime"] = {"regime": "unknown"}
            # Wave 1 PR2: always materialize trailing freeze + SL/TP on harness book
            trade = ensure_trade_exit_freeze(trade, position, self.config)
            if "trailing_params" in trade:
                entry["trade"] = trade
            hydrated.append({"position": position, "trade": trade})

        runtime.open_positions = hydrated
        runtime.capital = capital

    def process_mark_to_market(self, mark: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Evaluate protective exits at mark price; never opens entries."""
        newly_closed = process_harness_mark_to_market(
            self.state.runtime,
            mark,
            self.config,
            commission=self.commission,
            static=self._static,
            check_protective_stops_per_candle=self.check_protective_stops_per_candle,
            performance_tracker=self.performance_tracker,
            logger=logger,
        )
        self.state.closed_trades.extend(newly_closed)
        return newly_closed


def harness_execution_enabled(config: Any) -> bool:
    """True when ExecutionEngine should delegate to harness helpers."""
    if config is None:
        return False
    if getattr(config, "USE_HARNESS_EXECUTION_PATH", False):
        return True
    return bool(getattr(config, "ENABLE_EXECUTION_HELPERS_PARITY", False))