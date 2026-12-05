"""
Trading engine for the crypto trading bot.
Orchestrates execution, signal processing, position management, and WebSocket.
"""

import asyncio
import logging
import threading
from typing import Optional, Union, TYPE_CHECKING

from .models import Signal
from .connector import ExchangeConnector, MockConnector, BinanceConnector
from .risk_manager import RiskManager
from .strategy import Strategy
from .strategy_manager import StrategyManager
from .config import Config
from .persistence import PositionPersistence
from .order_tracker import OrderTracker
from .signal_processor import SignalProcessor
from .position_manager import PositionManager
from .websocket import WebSocketHandler
from .performance_tracker import PerformanceTracker
from . import observability
from . import status_snapshot

if TYPE_CHECKING:
    from .execution import ExecutionEngine

logger = logging.getLogger(__name__)


class TradeEngine:
    """Main orchestration class for the trading engine."""

    # Timeout for operations (seconds) - if exceeded, bot may be stuck
    OPERATION_TIMEOUT = 30
    # Seconds between heartbeat checks
    HEARTBEAT_INTERVAL = 5

    def __init__(
        self,
        config: Config,
        risk_manager: RiskManager,
        strategy: Optional[Union[Strategy, StrategyManager]] = None,
        market_data_interval: int = 60,
        strategy_signal_interval: int = 10,
        connector: Optional[ExchangeConnector] = None,
        performance_tracker: Optional[PerformanceTracker] = None
    ):
        """
        Initialize TradeEngine.

        Args:
            config: Config instance with all settings
            risk_manager: Risk manager instance
            strategy: Optional strategy or StrategyManager for generating trade signals
            market_data_interval: Seconds between market data fetches
            strategy_signal_interval: Seconds between strategy signal generations
            connector: Optional connector to use. If None, selected based on config.MODE
            performance_tracker: Optional performance tracker instance
        """
        self.config = config
        self.risk_manager = risk_manager
        self.strategy = strategy
        self.performance_tracker = performance_tracker

        # Connector selection
        if connector is not None:
            self.connector = connector
            logger.info(f"Using passed connector: {connector.__class__.__name__}")
        elif (
            config.EXCHANGE_TYPE == "binance"
            or getattr(config, "ENABLE_LIVE_EXECUTION_MODEL", False)
        ):
            self.connector = BinanceConnector(
                use_public_only=config.USE_PUBLIC_ONLY,
                use_testnet=config.USE_TESTNET,
                ohlcv_cache_ttl_seconds=getattr(config, "OHLCV_CACHE_TTL_SECONDS", 0.0),
                ohlcv_fetch_timeout_seconds=getattr(config, "OHLCV_FETCH_TIMEOUT_SECONDS", 30.0),
            )
            if hasattr(self.connector, "execution_dry_run"):
                self.connector.execution_dry_run = bool(
                    getattr(config, "EXECUTION_DRY_RUN", False)
                    or (
                        config.USE_PUBLIC_ONLY
                        and not getattr(config, "BINANCE_TESTNET_API_KEY", None)
                    )
                )
            logger.info(
                "Using BinanceConnector (testnet=%s, public_only=%s, dry_run=%s)",
                config.USE_TESTNET,
                config.USE_PUBLIC_ONLY,
                getattr(self.connector, "execution_dry_run", False),
            )
        else:
            self.connector = MockConnector(
                initial_balance=config.INITIAL_BALANCE,
                fee_rate=config.FEE_RATE,
                ohlcv_cache_ttl_seconds=getattr(config, "OHLCV_CACHE_TTL_SECONDS", 0.0),
                ohlcv_fetch_timeout_seconds=getattr(config, "OHLCV_FETCH_TIMEOUT_SECONDS", 30.0),
            )
            logger.info("Using MockConnector (paper trading mode)")

        # ShadowRunner wiring (MVP spike, guarded by config flag, defensive)
        # Uses getattr so missing attr (pre-flag config) safely disables (identical behavior).
        self.shadow_runner = None
        if getattr(config, "ENABLE_SHADOW_MODE", False):
            try:
                from .shadow import ShadowRunner  # lazy, only when explicitly enabled
                self.shadow_runner = ShadowRunner(config=config, connector=self.connector)
                logger.info("[Shadow] ShadowRunner attached (MVP spike - after real signals)")
            except Exception as _shadow_init_err:
                logger.warning(f"[Shadow] Init failed (non-fatal, continuing without): {_shadow_init_err}")
                self.shadow_runner = None

        # Initialize sub-engines
        from .execution import ExecutionEngine  # Local import to avoid circular dependency

        self.persistence = PositionPersistence(config=config)
        self.order_tracker = OrderTracker(min_order_interval=5)
        self.risk_manager.config = config
        self.execution = ExecutionEngine(
            connector=self.connector,
            risk_manager=self.risk_manager,
            order_tracker=self.order_tracker,
            persistence=self.persistence,
            market_data_interval=market_data_interval,
            performance_tracker=self.performance_tracker,
            # DEFAULT floor only; regime-aware live filters own tighter floors.
            min_signal_confidence=self.config.REGIME_CONFIDENCE_DEFAULT,
            config=config,
        )
        self._soak_ledger = None
        self._ops_counters_store = None
        self._cumulative_soak_started_at: Optional[str] = None
        mode = getattr(config, "MODE", getattr(config, "mode", ""))
        if str(mode).lower() == "paper":
            try:
                from .soak_persistence import (
                    ledger_for_config,
                    open_ledger_for_config,
                    ops_counters_for_config,
                    soak_ledger_enabled,
                )

                if not soak_ledger_enabled(config, connector=self.connector):
                    logger.info(
                        "[SoakLedger] disabled (replay/offline mode — live ledger untouched)"
                    )
                else:
                    self._soak_ledger = ledger_for_config(config)
                    self.execution.set_soak_ledger(self._soak_ledger)
                    self._open_ledger = open_ledger_for_config(config)
                    self.execution.set_open_ledger(self._open_ledger)
                    self._ops_counters_store = ops_counters_for_config(config)
                    self._ops_counters_store.restore_session(
                        self.execution.soak_metrics,
                        self.risk_manager,
                    )
                    self.execution.set_ops_counters_store(self._ops_counters_store)
                    restored = self._soak_ledger.restore_into_execution(self.execution)
                    if restored:
                        self.execution.sync_cash_from_ledger()
                        self._cumulative_soak_started_at = self._soak_ledger.cumulative_started_at
                    else:
                        self._soak_ledger.begin_session()
                        self._cumulative_soak_started_at = self._soak_ledger.cumulative_started_at
                    if self._open_ledger.open_count == 0:
                        self._open_ledger.import_from_persistence_file(
                            self.persistence._file_path
                        )
                    open_restored = self._open_ledger.restore_into_execution(self.execution)
                    if open_restored:
                        self.execution.sync_cash_from_ledger()
                    if self._ops_counters_store is not None:
                        if self._ops_counters_store.rebaseline_inflated_signals_batches(
                            self.execution.soak_metrics
                        ):
                            self._ops_counters_store.persist(
                                self.execution.soak_metrics,
                                ledger=self._soak_ledger,
                                risk_manager=self.risk_manager,
                            )
                        self._ops_counters_store.reset_session_counters()
            except Exception as err:
                logger.warning("[SoakLedger] init failed (non-fatal): %s", err)
        self.position_manager = PositionManager(
            persistence=self.persistence,
            initial_balance=config.INITIAL_BALANCE
        )
        self.signal_processor = SignalProcessor(
            connector=self.connector,
            risk_manager=self.risk_manager,
            strategy=strategy,
            strategy_signal_interval=strategy_signal_interval,
            position_manager=self.position_manager,
            engine_config=config,
        )
        self._ws_handler: Optional[WebSocketHandler] = None
        from trading_bot.micro_confirmation import (
            MicroConfirmationService,
            micro_confirmation_enabled,
        )

        self.micro_confirmation = (
            MicroConfirmationService(config)
            if micro_confirmation_enabled(config)
            else None
        )
        if self.micro_confirmation is not None:
            config._micro_confirmation_service = self.micro_confirmation

        self._running = False
        self._market_data_interval = market_data_interval
        self._strategy_signal_interval = strategy_signal_interval
        self._last_summary_time = 0
        self._iteration_count = 0
        self._max_iterations: Optional[int] = None
        self._positions: dict[str, object] = {}
        self._positions_lock = threading.Lock()
        self._last_heartbeat = 0
        self._operation_start_time = 0
        self._last_status_snapshot_time = 0.0

    async def run(self, max_iterations: Optional[int] = None) -> None:
        """
        Main async loop for the trading engine.

        Args:
            max_iterations: Optional maximum number of iterations for testing
        """
        self._running = True
        self._max_iterations = max_iterations
        self._iteration_count = 0
        self._last_heartbeat = asyncio.get_event_loop().time()

        # Load saved positions — execution open ledger is authoritative when present
        restored_opens = len(getattr(self.execution, "_open_positions", []) or [])
        if restored_opens:
            for entry in self.execution._open_positions:
                await self.position_manager.add_position(entry["position"])
        else:
            await self.position_manager.load_positions()

        if getattr(self.config, "ENABLE_LIVE_EXECUTION_MODEL", False):
            try:
                from trading_bot.live_reconcile import startup_reconcile
                from trading_bot.status_snapshot import append_soak_event, resolve_status_path

                report = await startup_reconcile(
                    self.connector,
                    getattr(self, "_open_ledger", None),
                    execution_opens=self.execution._open_positions,
                    dry_run=bool(getattr(self.config, "EXECUTION_DRY_RUN", True)),
                )
                logger.info("[LiveReconcile] %s", report.summary())
                if report.alerts or report.halts:
                    append_soak_event(
                        "live_reconcile",
                        report.summary(),
                        status_path=resolve_status_path(self.config),
                        extra=report.to_dict(),
                    )
                for msg in report.halts:
                    logger.critical(msg)
                    self._running = False
                    return
            except Exception as err:
                logger.warning("[LiveReconcile] startup failed (non-fatal): %s", err)

        if self.execution._open_positions:
            try:
                purged = await self.execution.purge_stale_restored_positions()
                if purged:
                    logger.warning(
                        "[Startup] Purged %d stale restored position(s) from open ledger",
                        purged,
                    )
                    self.position_manager._positions.clear()
                    await self.position_manager.load_positions()
            except Exception as err:
                logger.warning("[Startup] stale-ledger purge failed (non-fatal): %s", err)

        # Start WebSocket
        await self._start_websocket()

        logger.info("Starting TradeEngine...")

        try:
            while self._running:
                current_time = asyncio.get_event_loop().time()

                # Check iteration limit
                if self._max_iterations and self._iteration_count >= self._max_iterations:
                    logger.info(f"Reached max iterations ({self._max_iterations})")
                    break

                # Heartbeat check - detect if bot is stuck
                if current_time - self._last_heartbeat >= self.HEARTBEAT_INTERVAL:
                    if (
                        self._operation_start_time > 0
                        and current_time - self._operation_start_time > self.OPERATION_TIMEOUT
                    ):
                        elapsed = current_time - self._operation_start_time
                        msg = (
                            f"HEARTBEAT TIMEOUT: Operation took {elapsed:.1f}s "
                            f"(exceeds {self.OPERATION_TIMEOUT}s threshold). Bot may be stuck."
                        )
                        mode = str(
                            getattr(self.config, "MODE", getattr(self.config, "mode", ""))
                        ).lower()
                        if mode == "paper":
                            logger.warning(msg)
                        else:
                            logger.error(msg)
                    self._last_heartbeat = current_time

                # Fetch market data
                if current_time - self._last_summary_time >= self._market_data_interval:
                    self._operation_start_time = current_time
                    try:
                        await asyncio.wait_for(
                            self.execution._fetch_market_data(),
                            timeout=self.OPERATION_TIMEOUT
                        )
                    except asyncio.TimeoutError:
                        if hasattr(self.execution, "soak_metrics"):
                            self.execution.soak_metrics.record_connector_error()
                        logger.error(f"Market data fetch timed out after {self.OPERATION_TIMEOUT}s")
                    finally:
                        self._operation_start_time = 0
                    self._last_summary_time = current_time
                    await self._maybe_record_soak_1m_bars()
                    if self.micro_confirmation is not None:
                        try:
                            await self.micro_confirmation.refresh_intrabar(
                                self.connector,
                                list(self.config.WATCHLIST),
                            )
                        except Exception as micro_err:
                            logger.debug(
                                "[MicroConfirm] intrabar refresh non-fatal: %s",
                                micro_err,
                            )

                # Run strategy to get signals
                try:
                    regime_info = None
                    if hasattr(self.strategy, "current_regime"):
                        regime_info = getattr(self.strategy, "current_regime", None)

                    signals = await asyncio.wait_for(
                        self.signal_processor.get_strategy_signals(
                            live_regime=regime_info,
                        ),
                        timeout=self.OPERATION_TIMEOUT
                    )
                    # current_regime is set inside generate_all_signals; refresh so
                    # observability + SL/TP/filters see the regime from this cycle.
                    if hasattr(self.strategy, "current_regime"):
                        updated_regime = getattr(self.strategy, "current_regime", None)
                        if updated_regime is not None:
                            regime_info = updated_regime
                    if signals:
                        if hasattr(self.execution, "soak_metrics"):
                            self.execution.soak_metrics.signals_batches += 1
                        from trading_bot.live_execution_adapter import (
                            apply_execution_helpers_to_signal,
                            apply_regime_sl_tp_to_signal,
                            resolve_account_balance,
                        )

                        self.execution.set_regime_info(regime_info)
                        for sig in signals:
                            apply_regime_sl_tp_to_signal(sig, self.config, regime_info=regime_info)

                        if getattr(self.config, "ENABLE_EXECUTION_HELPERS_PARITY", False):
                            from trading_bot.live_signal_filters import (
                                apply_live_pre_execution_filters,
                            )

                            signals = await apply_live_pre_execution_filters(
                                signals,
                                self.config,
                                self.connector,
                                regime_info,
                                open_positions=self.execution._open_positions,
                                soak_metrics=self.execution.soak_metrics,
                            )
                            balance = resolve_account_balance(
                                self.config, self.risk_manager, execution=self.execution
                            )
                            for sig in signals:
                                apply_execution_helpers_to_signal(
                                    sig, self.config, balance, regime_info=regime_info
                                )

                        if signals and hasattr(self.execution, "soak_metrics"):
                            self.execution.soak_metrics.record_signals_emitted(signals)

                        await self.execution.check_exits_for_incoming_signals(
                            signals, regime_info=regime_info
                        )

                        logger.info(f"Strategy generated {len(signals)} signals: {signals}")

                        # Phase 0 Paper/Live Integration hook (safe, decoupled, gated)
                        try:
                            if observability.should_enable_rich_observability(self.config):
                                soak_arm = (
                                    getattr(self.config, "PAPER_SOAK_ARM", None)
                                    or getattr(self.config, "paper_soak_arm", None)
                                )
                                observability.log_rich_paper_signals(
                                    signals=signals,
                                    regime_info=regime_info,
                                    extra_context={
                                        "mode": getattr(self.config, "mode", "unknown"),
                                        "paper_soak_arm": soak_arm,
                                    },
                                    enabled=True,
                                )
                        except Exception as obs_err:
                            logger.debug(f"[RichObs] Hook failed (non-fatal): {obs_err}")

                        # Shadow MVP spike trigger (after real signals, before execution)
                        # Uses create_task so heavy shadow work (HMM on window) never blocks real path.
                        if getattr(self, "shadow_runner", None) is not None:
                            try:
                                asyncio.create_task(self.shadow_runner.tick())
                            except Exception as _shadow_trigger_err:
                                logger.debug(f"[Shadow] Trigger non-fatal: {_shadow_trigger_err}")

                        from trading_bot.live_signal_filters import apply_allow_short_trading_filter

                        signals_to_execute = apply_allow_short_trading_filter(
                            signals,
                            self.config,
                            soak_metrics=self.execution.soak_metrics,
                        )
                        await self.execution.execute_signals(signals_to_execute)
                except asyncio.TimeoutError:
                    if hasattr(self.execution, "soak_metrics"):
                        self.execution.soak_metrics.record_loop_error()
                    logger.error(f"Strategy signal generation timed out after {self.OPERATION_TIMEOUT}s")

                # Status snapshot for paper soak monitoring (Lane 1)
                if (
                    current_time - self._last_status_snapshot_time
                    >= status_snapshot.DEFAULT_INTERVAL_S
                ):
                    status_snapshot.write_status_snapshot(self)
                    self._last_status_snapshot_time = current_time

                # Periodic summary every 10 minutes
                if current_time - self._last_summary_time >= 600:
                    self._print_summary()
                    self._last_summary_time = current_time

                # Check daily loss limit
                pnl_summary = self.get_pnl()
                if self.risk_manager.check_daily_loss_limit(pnl_summary['total_balance']):
                    if self._ops_counters_store is not None:
                        self._ops_counters_store.note_daily_loss_triggered()
                    logger.critical("DAILY LOSS LIMIT BREACHED - FLATTENING POSITIONS AND STOPPING")
                    await self._close_all_positions()
                    self._running = False
                    break

                self._iteration_count += 1
                await asyncio.sleep(1)

        except asyncio.CancelledError:
            logger.info("TradeEngine cancelled")
        except Exception as e:
            logger.error(f"Error in TradeEngine run loop: {e}")
            raise
        finally:
            logger.info(f"TradeEngine stopped after {self._iteration_count} iterations")
            self.persistence.save_positions(await self.position_manager.get_all_positions())
            logger.info("Positions saved to persistence")

    def _print_summary(self) -> None:
        """Print periodic performance summary."""
        pnl_summary = self.get_pnl()
        if self.performance_tracker:
            summary = self.performance_tracker.get_performance_summary()
            logger.info(
                f"=== RUNTIME SUMMARY === "
                f"PnL: ${pnl_summary['total_pnl']:.2f} | "
                f"Win Rate: {summary.win_rate:.1f}% | "
                f"Trades: {summary.total_trades} | "
                f"Drawdown: {summary.max_drawdown:.1f}%"
            )

    async def _start_websocket(self) -> None:
        """Start WebSocket if enabled."""
        if not self.config.USE_WEBSOCKET:
            return
        symbols = list(self.config.WATCHLIST)
        if not symbols:
            return
        try:
            self._ws_handler = WebSocketHandler(
                symbols=symbols,
                on_ticker_update=self._on_ticker_update
            )
            await self._ws_handler.start()
            logger.info(f"WebSocket started for {len(symbols)} symbols")
        except RuntimeError as e:
            logger.warning(f"WebSocket not available: {e}")

    async def _on_ticker_update(self, data: dict) -> None:
        """Handle WebSocket ticker update."""
        symbol = data.get('symbol', '')
        last_price = data.get('last_price', 0)
        if self.micro_confirmation is not None:
            self.micro_confirmation.on_ws_tick(data)
        await self.position_manager.update_position_price(symbol, last_price)
        self.risk_manager.update_trailing_stop(symbol, last_price)

    async def _maybe_record_soak_1m_bars(self) -> None:
        """Sample latest 1m candles during paper soak for backtest supplement store."""
        mode = str(getattr(self.config, "MODE", getattr(self.config, "mode", ""))).lower()
        if mode != "paper":
            return
        try:
            from trading_bot.soak_bar_recorder import append_rows, soak_recording_enabled

            if not soak_recording_enabled():
                return
            watchlist = getattr(self.config, "WATCHLIST", None) or []
            if not watchlist:
                return
            symbol = watchlist[0]
            rows = await self.connector.fetch_ohlcv(symbol, "1m", limit=3)
            append_rows(symbol, "1m", rows)
        except Exception as exc:
            logger.debug("Soak 1m bar record skipped: %s", exc)

    async def _close_all_positions(self) -> None:
        """Close all open positions."""
        symbols = await self.execution.close_all_positions() or []
        for symbol in symbols:
            await self.position_manager.remove_position(symbol)
            self.order_tracker.cleanup(symbol)

    async def stop(self) -> None:
        """Stop the trading engine."""
        logger.info("Stopping TradeEngine...")
        self._running = False
        if self._ws_handler:
            await self._ws_handler.stop()
        await self._close_all_positions()
        self.order_tracker.cleanup()
        logger.info("TradeEngine stopped")

    def get_positions(self) -> dict:
        """Return current positions."""
        with self._positions_lock:
            return self._positions.copy()

    def get_pnl(self) -> dict:
        """Return PnL summary."""
        return self.execution.get_pnl()


async def run_bot(
    config: Config,
    risk_manager: RiskManager,
    strategy: Optional[Union[Strategy, StrategyManager]] = None,
    market_data_interval: int = 60,
    strategy_signal_interval: int = 10,
    max_iterations: int = 100,
    persistence_enabled: bool = True
) -> None:
    """
    Run the trading bot with custom configuration.

    Args:
        config: Config instance with all settings
        risk_manager: Risk manager instance
        strategy: Strategy instance or StrategyManager for generating signals
        market_data_interval: Seconds between market data fetches
        strategy_signal_interval: Seconds between strategy signal generations
        max_iterations: Maximum number of iterations (for testing)
        persistence_enabled: Whether to enable position persistence
    """
    engine = TradeEngine(
        config=config,
        risk_manager=risk_manager,
        strategy=strategy,
        market_data_interval=market_data_interval,
        strategy_signal_interval=strategy_signal_interval
    )
    if not persistence_enabled:
        engine.persistence.persistence_enabled = False
    try:
        await engine.run(max_iterations=max_iterations)
    finally:
        positions = await engine.execution.get_positions_by_symbol()
        for symbol in positions.keys():
            engine.order_tracker.cleanup(symbol)
        logger.info("Order tracker cleaned up on shutdown")