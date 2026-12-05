"""
Execution module for trade execution logic.
Handles order placement, fill polling, position creation, SL/TP exits, and PnL.
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from .models import Position, Signal, exit_position

if TYPE_CHECKING:
    import pandas as pd
from .connector import ExchangeConnector
from .risk_manager import RiskManager
from .order_tracker import OrderTracker
from .persistence import PositionPersistence
from .performance_tracker import PerformanceTracker
from .validators import ExchangeValidator
from .execution_helpers import check_exit_conditions_for_position
from .live_execution_adapter import (
    apply_entry_slippage,
    apply_regime_sl_tp_to_signal,
    signal_to_helper_dict,
    trailing_params_for_regime,
)
from .soak_metrics import SoakMetrics

if TYPE_CHECKING:
    from .soak_persistence import OpenPositionsLedger, OpsCountersStore, SoakLedger

logger = logging.getLogger(__name__)


class ExecutionEngine:
    """Handles trade execution: entries, regime SL/TP, exits, and realized PnL."""

    ORDER_CONFIRMATION_TIMEOUT = 10

    def __init__(
        self,
        connector: ExchangeConnector,
        risk_manager: RiskManager,
        order_tracker: OrderTracker,
        persistence: PositionPersistence,
        market_data_interval: int = 60,
        performance_tracker: Optional[PerformanceTracker] = None,
        min_signal_confidence: float = 0.55,
        config: Optional[Any] = None,
    ):
        self.connector = connector
        self.risk_manager = risk_manager
        self.order_tracker = order_tracker
        self.persistence = persistence
        self.config = config
        # List of open positions (backtest-style); each entry is independent.
        self._open_positions: list[dict] = []
        self._next_position_id: int = 0
        self._positions_lock = asyncio.Lock()
        self._market_data_interval = market_data_interval
        self._pnl_history: list[dict] = []
        self._realized_pnl: float = 0.0
        self._closed_trades: list[dict] = []
        self.performance_tracker = performance_tracker
        self.min_signal_confidence = min_signal_confidence
        self._regime_info: Optional[Dict[str, Any]] = None
        self._harness_bridge: Optional[Any] = None
        self._harness_position_ids: Dict[int, str] = {}
        self.soak_metrics = SoakMetrics()
        self.soak_ledger: Optional["SoakLedger"] = None
        self.open_ledger: Optional["OpenPositionsLedger"] = None
        self._ops_counters_store: Optional["OpsCountersStore"] = None
        self._reserved_position_ids: set[str] = set()

    def set_soak_ledger(self, ledger: Optional["SoakLedger"]) -> None:
        self.soak_ledger = ledger
        self._refresh_reserved_position_ids()

    def set_open_ledger(self, ledger: Optional["OpenPositionsLedger"]) -> None:
        self.open_ledger = ledger
        self._refresh_reserved_position_ids()

    def set_ops_counters_store(self, store: Optional["OpsCountersStore"]) -> None:
        self._ops_counters_store = store

    def _refresh_reserved_position_ids(self) -> None:
        from .soak_persistence import collect_reserved_position_ids

        reserved, max_suffix = collect_reserved_position_ids(
            soak_ledger=self.soak_ledger,
            open_ledger=self.open_ledger,
        )
        self._reserved_position_ids = reserved
        if max_suffix > self._next_position_id:
            self._next_position_id = max_suffix

    def _floor_position_id_counter(self) -> None:
        """Align position-id counter with ledger reserved IDs before restore."""
        self._refresh_reserved_position_ids()

    def _bump_position_id_counter(self, position_id: str) -> None:
        from .soak_persistence import _position_id_suffix

        pid = str(position_id or "")
        if pid:
            self._reserved_position_ids.add(pid)
        suffix = _position_id_suffix(pid)
        if suffix is not None:
            self._next_position_id = max(self._next_position_id, suffix)

    def _get_funding_store(self):
        """Lazy FundingRateStore when enable_funding_accrual (Wave 1 PR4)."""
        if not getattr(self.config, "ENABLE_FUNDING_ACCRUAL", False):
            return None
        store = getattr(self, "_funding_store", None)
        if store is not None:
            return store
        try:
            from trading_bot.funding import maybe_create_funding_store

            self._funding_store = maybe_create_funding_store(self.config, None)
        except Exception as err:
            logger.warning("[Execution] funding store init failed: %s", err)
            self._funding_store = None
        return self._funding_store

    def _record_open_in_ledger(
        self,
        *,
        position_id: str,
        position: Position,
        trade: Dict[str, Any],
        harness_free_cash: Optional[float] = None,
        open_slots: Optional[int] = None,
        max_slots: Optional[int] = None,
    ) -> None:
        if self.open_ledger is None:
            return
        # Wave 1 PR2: freeze SL/TP/trailing on every open before persist
        try:
            from trading_bot.execution_helpers import ensure_trade_exit_freeze

            trade = ensure_trade_exit_freeze(trade, position, self.config)
        except Exception:
            pass
        self.open_ledger.append_open(
            position_id=position_id,
            position=position,
            trade=trade,
            harness_free_cash=harness_free_cash,
            open_slots=open_slots,
            max_slots=max_slots,
        )
        self._reserved_position_ids.add(position_id)

    def _record_close_in_ledger(self, position_id: str, exit_reason: str) -> None:
        if self.open_ledger is not None:
            self.open_ledger.append_close(position_id, exit_reason=exit_reason)
        if position_id:
            self._reserved_position_ids.discard(position_id)
        if self._ops_counters_store is not None:
            self._ops_counters_store.note_round_trip(exit_reason)

    def sync_cash_from_ledger(self) -> None:
        """Align risk_manager cash/drawdown with restored soak ledger realized PnL."""
        cash = self._resolve_cash_balance()
        self._sync_cash_balance(cash)
        self.risk_manager.reconcile_drawdown_peak(cash)

    def _register_closed_trade(self, closed_record: dict) -> bool:
        """Record a close in memory and optional soak ledger (deduped)."""
        pnl = float(closed_record.get("pnl") or 0)
        if self.soak_ledger is not None:
            if not self.soak_ledger.append_closed_trade(closed_record):
                return False
        self._realized_pnl += pnl
        self._closed_trades.append(closed_record)
        self._record_pnl()
        return True

    def set_regime_info(self, regime_info: Optional[Dict[str, Any]]) -> None:
        """Set current regime context for trailing/exit helpers."""
        self._regime_info = regime_info

    def _resolve_exit_timestamp(self) -> datetime:
        """Use replay bar time when available; otherwise wall clock."""
        from .connector import MockConnector

        if isinstance(self.connector, MockConnector):
            bar_ts = self.connector.get_replay_bar_timestamp()
            if bar_ts is not None:
                return bar_ts
        return datetime.now()

    def _replay_bar_extremes(self) -> tuple[Optional[float], Optional[float]]:
        """Return (high, low) for intrabar SL/TP when in replay mode."""
        from .connector import MockConnector

        if not isinstance(self.connector, MockConnector) or not getattr(
            self.connector, "_replay_mode", False
        ):
            return None, None
        bar = self.connector.get_replay_bar_ohlc()
        if not bar:
            return None, None
        return bar.get("high"), bar.get("low")

    def _fee_rate(self) -> float:
        if self.config is not None:
            return float(getattr(self.config, "FEE_RATE", 0.001))
        return 0.001

    def _is_exit_signal(self, signal: Signal) -> bool:
        return signal.strategy_name == "RiskManager"

    def _max_concurrent_positions(self) -> int:
        if self.config is None:
            return 10
        val = getattr(self.config, "MAX_CONCURRENT_POSITIONS", None)
        if val is None:
            yaml_cfg = getattr(self.config, "_yaml_config", None) or {}
            val = yaml_cfg.get("max_concurrent_positions", 10)
        return max(1, int(val))

    def _new_position_id(self, symbol: str) -> str:
        self._next_position_id += 1
        return f"{symbol}:{self._next_position_id}"

    def _open_position_count(self) -> int:
        return len(self._open_positions)

    def _has_open_position(self, symbol: str, side: str) -> bool:
        norm = self.connector._normalize_symbol(symbol)
        side = side.lower()
        return any(
            self.connector._normalize_symbol(e["position"].symbol) == norm
            and e["position"].side == side
            for e in self._open_positions
        )

    def _snapshot_open_entries(self) -> list[dict]:
        return [
            {"id": e["id"], "position": e["position"], "trade": dict(e.get("trade", {}))}
            for e in self._open_positions
        ]

    def _max_restored_position_age_hours(self) -> float:
        """Max age for ledger-restored opens before startup purge (0 = disabled).

        Resolution order:
        1. Explicit env/attr ``MAX_RESTORED_POSITION_AGE_HOURS`` or yaml
           ``soak.max_restored_position_age_hours`` (0 disables purge).
        2. Else ``MAX_HOLD_HOURS`` when configured and > 0 (aligns restore
           hygiene with intentional max-hold so long soaks are not purged early).
        3. Else 48h fallback.
        """
        if self.config is None:
            return 48.0
        val = getattr(self.config, "MAX_RESTORED_POSITION_AGE_HOURS", None)
        if val is None:
            yaml_cfg = getattr(self.config, "_yaml_config", None) or {}
            soak_cfg = yaml_cfg.get("soak") or {}
            val = soak_cfg.get("max_restored_position_age_hours")
        if val is not None:
            return max(0.0, float(val))
        max_hold = getattr(self.config, "MAX_HOLD_HOURS", None)
        if max_hold is None:
            yaml_cfg = getattr(self.config, "_yaml_config", None) or {}
            max_hold = yaml_cfg.get("max_hold_hours")
        try:
            max_hold_f = float(max_hold) if max_hold is not None else 0.0
        except (TypeError, ValueError):
            max_hold_f = 0.0
        if max_hold_f > 0:
            return max_hold_f
        return 48.0

    def _position_age_hours(self, entry: dict, now: datetime) -> float:
        trade = entry.get("trade") or {}
        entry_ts = trade.get("entry_timestamp") or trade.get("timestamp")
        if entry_ts is None:
            return 0.0
        try:
            if hasattr(entry_ts, "to_pydatetime"):
                entry_dt = entry_ts.to_pydatetime()
            elif isinstance(entry_ts, datetime):
                entry_dt = entry_ts
            else:
                entry_dt = datetime.fromisoformat(str(entry_ts).replace("Z", "+00:00"))
            if entry_dt.tzinfo is None:
                entry_dt = entry_dt.replace(tzinfo=timezone.utc)
            return max(0.0, (now - entry_dt).total_seconds() / 3600.0)
        except (TypeError, ValueError):
            return 0.0

    async def purge_stale_restored_positions(self) -> int:
        """
        Close ledger-restored opens older than configured max age at startup.

        Returns the number of positions purged.
        """
        max_age_h = self._max_restored_position_age_hours()
        if max_age_h <= 0:
            return 0

        now = datetime.now(timezone.utc)
        async with self._positions_lock:
            entries = self._snapshot_open_entries()

        stale: list[tuple[str, float, dict]] = []
        for entry in entries:
            age_h = self._position_age_hours(entry, now)
            if age_h > max_age_h:
                stale.append((entry["id"], age_h, entry))

        if not stale:
            return 0

        symbols = list(
            dict.fromkeys(
                self.connector._normalize_symbol(item[2]["position"].symbol)
                for item in stale
            )
        )
        prices: dict[str, float] = {}
        for symbol in symbols:
            try:
                ticker = await self.connector.fetch_ticker(symbol)
                current_price = float(
                    ticker.get("last")
                    or ticker.get("last_price")
                    or ticker.get("close")
                    or 0
                )
                if current_price > 0:
                    prices[symbol] = current_price
            except Exception as err:
                logger.warning(
                    "[Startup] stale-ledger purge price fetch failed for %s: %s",
                    symbol,
                    err,
                )

        purged = 0
        for position_id, age_h, entry in stale:
            position = entry["position"]
            norm_symbol = self.connector._normalize_symbol(position.symbol)
            exit_price = (
                prices.get(norm_symbol)
                or position.current_price
                or position.entry_price
            )
            logger.warning(
                "[Startup] Purging stale ledger open %s (age=%.1fh > %.1fh)",
                position_id,
                age_h,
                max_age_h,
            )
            await self._close_position_by_id(
                position_id,
                float(exit_price),
                "stale_restored_purge",
            )
            purged += 1
        return purged

    def _positions_for_persistence(self) -> dict[str, Position]:
        return {entry["id"]: entry["position"] for entry in self._open_positions}

    def _use_harness_execution_path(self) -> bool:
        from .harness_execution_bridge import harness_execution_enabled

        return harness_execution_enabled(self.config)

    def _initial_balance(self) -> float:
        cfg = self.config
        if cfg is None:
            return 10000.0
        return float(
            getattr(cfg, "INITIAL_BALANCE", None)
            or getattr(cfg, "initial_balance", None)
            or getattr(cfg, "BALANCE", None)
            or getattr(cfg, "balance", None)
            or 10000.0
        )

    def _resolve_cash_balance(self) -> float:
        """Free cash for Kelly/sizing — not full equity when margin is deployed."""
        if self._use_harness_execution_path() and self._harness_bridge is not None:
            return float(self._harness_bridge.state.capital)
        return self._initial_balance() + float(self._realized_pnl)

    def _deployed_notional(self) -> float:
        """Margin/notional locked in open positions (harness free-cash is post-deduct)."""
        total = 0.0
        for entry in self._open_positions:
            pos = entry["position"]
            total += float(getattr(pos, "entry_price", 0) or 0) * float(
                getattr(pos, "size", 0) or 0
            )
        return total

    def _unrealized_pnl_total(self) -> float:
        open_positions = getattr(self, "_open_positions", None) or []
        if open_positions:
            return round(
                sum(
                    float(getattr(e["position"], "unrealized_pnl", 0) or 0)
                    for e in open_positions
                ),
                4,
            )
        if self._pnl_history:
            return float(self._pnl_history[-1].get("unrealized_pnl", 0.0))
        return 0.0

    def _total_equity(self) -> float:
        """
        Economic equity for drawdown/daily-loss: initial + realized + unrealized.

        Harness free cash omits returned margin after closes when stacking positions,
        so cash + deployed can understate equity by ~one deploy chunk. PnL sums are
        invariant to margin lock accounting.
        """
        unrealized = self._unrealized_pnl_total()
        economic = self._initial_balance() + float(self._realized_pnl) + unrealized
        if self._use_harness_execution_path() and self._harness_bridge is not None:
            cash_deployed = (
                self._resolve_cash_balance() + self._deployed_notional() + unrealized
            )
            return max(economic, cash_deployed)
        cash = self._resolve_cash_balance()
        return max(economic, cash + unrealized)

    def _sync_cash_balance(self, cash: float) -> None:
        """Keep risk_manager cash + drawdown marks aligned after harness/live closes."""
        self.risk_manager.set_balance(cash)
        self.risk_manager.update_balance(cash)

    def _harness_free_cash_estimate(self) -> float:
        """Best-effort harness free cash when bridge not yet hydrated."""
        if self._harness_bridge is not None:
            return float(self._harness_bridge.state.capital)
        return self._initial_balance() + float(self._realized_pnl) - self._deployed_notional()

    async def _harness_market_df(self, symbol: str) -> "pd.DataFrame":
        """OHLCV frame for harness bridge init (mark-to-market polls)."""
        import pandas as pd

        from trading_bot.ohlcv_time import parse_ohlcv_timestamps

        cfg = self.config
        timeframe = getattr(cfg, "BACKTEST_INTERVAL", None) or getattr(cfg, "TIMEFRAME", "15m")
        try:
            ohlcv = await self.connector.fetch_ohlcv(symbol, timeframe, limit=500)
            df = pd.DataFrame(
                ohlcv,
                columns=["timestamp", "open", "high", "low", "close", "volume"],
            )
            # Connector returns epoch **seconds**; never parse with unit=ms first.
            df["timestamp"] = parse_ohlcv_timestamps(df["timestamp"])
            return df
        except Exception as err:
            self.soak_metrics.record_connector_error()
            logger.warning("Harness mark-to-market OHLCV fallback for %s: %s", symbol, err)
            try:
                ticker = await self.connector.fetch_ticker(symbol)
                price = float(
                    ticker.get("last")
                    or ticker.get("last_price")
                    or ticker.get("close")
                    or 0
                )
            except Exception:
                price = 0.0
            ts = pd.Timestamp.now(tz="UTC")
            return pd.DataFrame(
                [
                    {
                        "timestamp": ts,
                        "open": price,
                        "high": price,
                        "low": price,
                        "close": price,
                        "volume": 0.0,
                    }
                ]
            )

    async def _run_harness_mark_to_market(
        self,
        *,
        prices: Dict[str, float],
        open_entries: List[Dict[str, Any]],
        regime_info: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Periodic harness exit evaluation without a strategy signal."""
        if not open_entries or not prices:
            return

        if regime_info is not None:
            self.set_regime_info(regime_info)

        symbol = self.connector._normalize_symbol(open_entries[0]["position"].symbol)
        mark_price = prices.get(symbol)
        if not mark_price or mark_price <= 0:
            return

        import pandas as pd

        df = await self._harness_market_df(symbol)
        bridge = self._ensure_harness_bridge(df)
        bridge.sync_open_positions_from_engine(
            open_entries,
            capital=self._harness_free_cash_estimate(),
        )

        # Intrabar protective stops: use current (often incomplete) 15m bar H/L.
        # Last-only probes miss TP/SL wicks that never print on the poll's last price.
        bar_high = None
        bar_low = None
        if df is not None and len(df) > 0:
            try:
                if "high" in df.columns:
                    bar_high = float(df["high"].iloc[-1])
                if "low" in df.columns:
                    bar_low = float(df["low"].iloc[-1])
            except (TypeError, ValueError, IndexError):
                bar_high = None
                bar_low = None

        mark = {
            "symbol": open_entries[0]["position"].symbol,
            "price": float(mark_price),
            "timestamp": pd.Timestamp.now(tz="UTC"),
            "regime": regime_info or self._regime_info or {},
            "bar_high": bar_high,
            "bar_low": bar_low,
            "high": bar_high,
            "low": bar_low,
        }
        newly_closed = bridge.process_mark_to_market(mark)
        if not newly_closed:
            return

        self.soak_metrics.exits_triggered += len(newly_closed)
        for trade in newly_closed:
            await self._record_harness_closed_trade(trade)

    def _ensure_harness_bridge(self, df: "pd.DataFrame") -> Any:
        from .harness_execution_bridge import HarnessExecutionBridge

        if self._harness_bridge is not None:
            # Keep market frame fresh; funding_store survives df updates.
            try:
                self._harness_bridge.update_market_df(df)
            except Exception as err:
                logger.debug("[Execution] harness df refresh non-fatal: %s", err)
            return self._harness_bridge
        cfg = self.config
        restored_cash = self._harness_free_cash_estimate()
        self._harness_bridge = HarnessExecutionBridge(
            cfg,
            df,
            initial_capital=restored_cash,
            commission=float(getattr(cfg, "FEE_RATE", 0.001)),
            use_regime_adaptation=getattr(cfg, "USE_REGIME_ADAPTATION", True),
            slippage_basis_pct=getattr(cfg, "SLIPPAGE_BASIS_PCT", 0.08),
            slippage_high_vol_multiplier=getattr(cfg, "SLIPPAGE_HIGH_VOL_MULTIPLIER", 1.5),
            slippage_extreme_vol_multiplier=getattr(cfg, "SLIPPAGE_EXTREME_VOL_MULTIPLIER", 2.0),
            exit_on_opposite_signal=getattr(cfg, "EXIT_ON_OPPOSITE_SIGNAL", False),
            check_protective_stops_per_candle=getattr(
                cfg, "CHECK_PROTECTIVE_STOPS_PER_CANDLE", True
            ),
            performance_tracker=self.performance_tracker,
        )
        self._sync_cash_balance(restored_cash)
        return self._harness_bridge

    # Fill-integrity skips that should allow emit-once retry on a later poll.
    _RETRIABLE_FILL_SKIP_REASONS = frozenset(
        {
            "no_next_bar",
            "no_ohlcv_for_next_open",
            "unparseable_signal_timestamp",
        }
    )

    @staticmethod
    def _entry_skip_rejection_reason(skip_reason: str) -> str:
        """Map runtime last_entry_skip_reason to soak_metrics rejection key."""
        raw = str(skip_reason or "").strip()
        if not raw:
            return "entry_skip_unknown"
        # Already namespaced (rails / sleeve / funding).
        if raw.startswith("safety_rails") or raw in (
            "research_bear_chop_sleeve",
            "funding_regime_gate",
            "tp_structure_no_room",
            "tp_structure_geo_above",
            "tp_structure_extended_block",
        ):
            return raw
        # Fill integrity: fill_no_next_bar preferred; others fill_skip:<reason>.
        if raw == "no_next_bar":
            return "fill_no_next_bar"
        if raw.startswith("tp_structure"):
            return raw
        return f"fill_skip:{raw}"

    def _record_harness_entry_skip(
        self,
        skip_reason: Optional[str],
        *,
        signal: Optional[Any] = None,
    ) -> None:
        """Record soak rejection + unmark emit-once fingerprint for retriable fills."""
        if not skip_reason:
            return
        reason_key = self._entry_skip_rejection_reason(skip_reason)
        self.soak_metrics.record_rejection(reason_key)
        logger.info(
            "Harness entry skipped (%s): %s",
            reason_key,
            getattr(signal, "symbol", None) or "",
        )
        if str(skip_reason) not in self._RETRIABLE_FILL_SKIP_REASONS:
            return
        if signal is None:
            return
        try:
            from trading_bot.live_signal_filters import (
                get_live_filter_state,
                unmark_live_signal_cooldown,
                unmark_live_signal_emit_once,
            )

            state = get_live_filter_state()
            unmark_live_signal_emit_once(signal, state)
            # Cooldown advances when the signal passes filters, before fill.
            # Without rewind, same-bar retry is permanently blocked by cooldown.
            unmark_live_signal_cooldown(signal, state)
        except Exception as err:
            logger.debug("emit-once/cooldown unmark failed: %s", err)

    def _execution_dry_run_active(self) -> bool:
        """True when config or env forbids real exchange private orders."""
        import os

        def _truthy_flag(raw: Any) -> bool:
            # Strict checks — MagicMock attrs are truthy under bool() and must not
            # force dry-run in unit tests that leave the attribute unset.
            if raw is True:
                return True
            if isinstance(raw, str) and raw.strip().lower() in (
                "1",
                "true",
                "yes",
                "on",
            ):
                return True
            return False

        if self.config is not None:
            if _truthy_flag(getattr(self.config, "EXECUTION_DRY_RUN", None)):
                return True
            if _truthy_flag(getattr(self.config, "execution_dry_run", None)):
                return True
        env = str(os.environ.get("EXECUTION_DRY_RUN", "") or "").strip().lower()
        if env in ("1", "true", "yes", "on"):
            return True
        if _truthy_flag(getattr(self.connector, "execution_dry_run", None)):
            return True
        return False

    async def process_harness_signal_dict(
        self,
        signal_dict: Dict[str, Any],
        df: "pd.DataFrame",
        *,
        regime_info: Optional[Dict[str, Any]] = None,
        source_signal: Optional[Any] = None,
    ) -> None:
        """
        Process one pre-filtered harness signal through execute_trades-equivalent helpers.
        """
        if regime_info is not None:
            self.set_regime_info(regime_info)

        bridge = self._ensure_harness_bridge(df)
        open_before = len(bridge.state.open_positions)
        newly_closed = bridge.process_signal(signal_dict)
        for trade in newly_closed:
            await self._record_harness_closed_trade(trade)
        await self._sync_harness_open_positions(bridge)

        open_after = len(bridge.state.open_positions)
        # Entry failed: open book did not grow (closes may shrink it).
        if open_after <= open_before:
            skip = getattr(bridge, "last_entry_skip_reason", None)
            if skip is None:
                skip = getattr(bridge.state.runtime, "last_entry_skip_reason", None)
            if skip:
                self._record_harness_entry_skip(skip, signal=source_signal)

    async def _record_harness_closed_trade(self, trade: Dict[str, Any]) -> None:
        """Mirror harness closed trade into ExecutionEngine ledger."""
        pos_key = trade.get("_harness_position_id")
        if pos_key is None:
            position = trade.get("position")
            pos_key = id(position) if position is not None else None
        position_id = self._harness_position_ids.pop(pos_key, None) if pos_key else None

        async with self._positions_lock:
            entry = None
            if position_id:
                entry = next(
                    (e for e in self._open_positions if e["id"] == position_id), None
                )
            if entry is None and trade.get("symbol"):
                norm = self.connector._normalize_symbol(str(trade.get("symbol")))
                side = str(trade.get("side", "")).lower()
                for e in self._open_positions:
                    if (
                        self.connector._normalize_symbol(e["position"].symbol) == norm
                        and e["position"].side == side
                    ):
                        entry = e
                        position_id = e["id"]
                        break
            if entry is not None:
                self._open_positions = [
                    e for e in self._open_positions if e["id"] != entry["id"]
                ]
                self.risk_manager.remove_exposure_for_position(entry["position"])

        pnl = float(trade.get("pnl", 0))
        new_balance = None
        if self._harness_bridge is not None:
            new_balance = self._harness_bridge.state.capital
        if new_balance is not None:
            self._sync_cash_balance(new_balance)

        if pnl < 0:
            self.risk_manager.record_loss()
        else:
            self.risk_manager.record_win()

        regime = trade.get("regime", {})
        regime_name = regime.get("regime", "unknown") if isinstance(regime, dict) else str(regime)
        side = str(trade.get("side", "")).lower()
        entry_px = float(trade.get("entry_price", 0))
        exit_px = float(trade.get("exit_price", 0))
        if entry_px:
            if side == "long":
                return_pct = (exit_px - entry_px) / entry_px * 100
            else:
                return_pct = (entry_px - exit_px) / entry_px * 100
        else:
            return_pct = 0.0

        exit_reason = str(trade.get("exit_reason", "unknown"))
        if position_id:
            self._record_close_in_ledger(position_id, exit_reason)

        closed_record = {
            "position_id": position_id or f"HARNESS:{len(self._closed_trades) + 1}",
            "symbol": trade.get("symbol", ""),
            "side": side,
            "size": trade.get("position_size") or trade.get("size"),
            "entry_price": entry_px,
            "exit_price": exit_px,
            "stop_loss": trade.get("sl_price") or trade.get("stop_loss"),
            "take_profit": trade.get("tp_price") or trade.get("take_profit"),
            "exit_reason": exit_reason,
            "pnl": round(pnl, 4),
            "gross_pnl": trade.get("gross_pnl", round(pnl, 4)),
            "fees_paid": round(float(trade.get("fees_paid", 0.0) or 0.0), 4),
            "fee_rate": trade.get("fee_rate", self._fee_rate()),
            "funding_paid": trade.get("funding_paid", 0.0),
            "net_pnl": trade.get("net_pnl", round(pnl, 4)),
            "hold_hours": trade.get("hold_hours"),
            "return_pct": round(return_pct, 4),
            "strategy": trade.get("strategy") or trade.get("signal_type"),
            "confidence": trade.get("confidence"),
            "regime": regime_name,
            "entry_timestamp": str(trade.get("timestamp", trade.get("entry_timestamp", ""))),
            "exit_timestamp": str(trade.get("exit_timestamp", "")),
        }
        if not self._register_closed_trade(closed_record):
            return

    async def _sync_harness_open_positions(self, bridge: Any) -> None:
        """Add newly opened harness positions to engine open-position ledger."""
        for pos_entry in bridge.state.open_positions:
            position = pos_entry["position"]
            trade = pos_entry["trade"]
            pos_key = id(position)
            if pos_key in self._harness_position_ids:
                continue

            symbol = getattr(position, "symbol", trade.get("symbol", ""))
            position_id = self._new_position_id(symbol)
            self._harness_position_ids[pos_key] = position_id

            entry_ts = trade.get("timestamp") or trade.get("entry_timestamp")
            engine_entry = {
                "id": position_id,
                "position": position,
                "trade": {
                    "position_id": position_id,
                    "symbol": symbol,
                    "side": position.side,
                    "size": position.size,
                    "entry_price": position.entry_price,
                    "entry_timestamp": entry_ts,
                    "strategy": trade.get("strategy") or trade.get("signal_type"),
                    "confidence": trade.get("confidence"),
                    "regime": trade.get("regime", self._regime_info or {}),
                    "entry_balance": bridge.state.capital,
                    "stop_loss": trade.get("stop_loss") or getattr(position, "stop_loss", None),
                    "take_profit": trade.get("take_profit") or getattr(position, "take_profit", None),
                },
            }
            async with self._positions_lock:
                self._open_positions.append(engine_entry)
            self.risk_manager.add_exposure_for_position(position)
            self._sync_cash_balance(bridge.state.capital)
            self._record_open_in_ledger(
                position_id=position_id,
                position=position,
                trade=engine_entry["trade"],
                harness_free_cash=bridge.state.capital,
            )

    async def check_exits_for_incoming_signals(
        self,
        signals: List[Signal],
        regime_info: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Check SL/TP/trailing and opposite-signal exits before processing new entries."""
        if self._use_harness_execution_path():
            return
        if not signals:
            return

        cfg = self.config
        use_regime = getattr(cfg, "USE_REGIME_ADAPTATION", True) if cfg else True
        check_stops = getattr(cfg, "CHECK_PROTECTIVE_STOPS_PER_CANDLE", True) if cfg else True
        exit_opposite = getattr(cfg, "EXIT_ON_OPPOSITE_SIGNAL", False) if cfg else False
        trail = trailing_params_for_regime(cfg, regime_info or self._regime_info) if cfg else {
            "activation_pct": 1.0,
            "trail_distance_pct": 2.0,
            "max_trail_distance_pct": 5.0,
        }
        bar_high, bar_low = self._replay_bar_extremes()

        async with self._positions_lock:
            open_entries = self._snapshot_open_entries()

        for entry in open_entries:
            position = entry["position"]
            trade = entry["trade"]
            position_id = entry["id"]
            norm_symbol = self.connector._normalize_symbol(position.symbol)
            for signal in signals:
                sig_symbol = self.connector._normalize_symbol(signal.symbol)
                if sig_symbol != norm_symbol:
                    continue
                price = signal.price
                if price is None or price <= 0:
                    continue
                regime = trade.get("regime", regime_info or self._regime_info or {})
                trail_enabled = bool(
                    trail.get("enabled")
                    if "enabled" in trail
                    else getattr(cfg, "TRAILING_STOP_ENABLED", False)
                ) if cfg else False
                exit_result = check_exit_conditions_for_position(
                    position=position,
                    trade=trade,
                    signal_price=price,
                    regime=regime if isinstance(regime, dict) else {"regime": regime},
                    use_regime_adaptation=use_regime,
                    check_protective_stops_per_candle=check_stops,
                    trailing_stop_trail_distance_pct=trail["trail_distance_pct"],
                    trailing_stop_activation_pct=trail["activation_pct"],
                    trailing_stop_max_trail_distance_pct=trail["max_trail_distance_pct"],
                    trailing_stop_enabled=trail_enabled,
                    exit_on_opposite_signal=exit_opposite,
                    signal_side=signal.side,
                    bar_high=bar_high,
                    bar_low=bar_low,
                )
                if exit_result:
                    self.soak_metrics.exits_triggered += 1
                    await self._close_position_by_id(
                        position_id,
                        exit_result["exit_price"],
                        exit_result["exit_reason"],
                    )
                    break

    async def execute_signals(self, signals: List[Signal]) -> None:
        """Execute trade signals after checking risk limits."""
        if self._use_harness_execution_path():
            await self._execute_signals_harness(signals)
            return
        opened_this_batch: set[tuple[str, str]] = set()

        for signal in signals:
            if self._is_exit_signal(signal):
                await self._process_exit_signal(signal)
                continue
            if signal.confidence < self.min_signal_confidence:
                self.soak_metrics.record_rejection("low_confidence")
                logger.debug(
                    f"Skipping low-confidence signal: {signal.symbol} {signal.side} "
                    f"(conf={signal.confidence:.2f})"
                )
                continue
            try:
                self.soak_metrics.entries_attempted += 1
                opened_before = len(self._open_positions)
                await self._process_entry_signal(signal, opened_this_batch)
                if len(self._open_positions) > opened_before:
                    self.soak_metrics.entries_opened += len(self._open_positions) - opened_before
            except Exception as e:
                self.soak_metrics.record_loop_error()
                logger.error(f"Error executing signal: {e}")

    async def _execute_signals_harness(self, signals: List[Signal]) -> None:
        """Delegate live signals to harness bridge (parity with replay)."""
        import pandas as pd

        if not signals:
            return

        cfg = self.config
        symbol = self.connector._normalize_symbol(signals[0].symbol)
        timeframe = getattr(cfg, "BACKTEST_INTERVAL", None) or getattr(cfg, "TIMEFRAME", "15m")
        try:
            from trading_bot.ohlcv_time import parse_ohlcv_timestamps

            ohlcv = await self.connector.fetch_ohlcv(symbol, timeframe, limit=500)
            df = pd.DataFrame(
                ohlcv,
                columns=["timestamp", "open", "high", "low", "close", "volume"],
            )
            # Connector returns epoch **seconds**; unit=ms first maps 2026→1970 and
            # makes next-open fill always resolve signal_bar=last → no_next_bar.
            df["timestamp"] = parse_ohlcv_timestamps(df["timestamp"])
        except Exception as e:
            self.soak_metrics.record_connector_error()
            logger.error(f"Harness path OHLCV fetch failed for {symbol}: {e}")
            return

        regime_info = self._regime_info
        from trading_bot.live_signal_filters import (
            allow_short_trading_enabled,
            _is_short_entry_signal,
        )

        for signal in signals:
            if self._is_exit_signal(signal):
                continue
            if _is_short_entry_signal(signal) and not allow_short_trading_enabled(cfg):
                self.soak_metrics.record_rejection("short_trading_disabled")
                logger.info(
                    f"Short entry blocked (allow_short_trading=false): "
                    f"{signal.symbol} {signal.side}"
                )
                continue
            self.soak_metrics.entries_attempted += 1
            if signal.confidence < self.min_signal_confidence:
                self.soak_metrics.record_rejection("low_confidence")
                continue

            helper = signal_to_helper_dict(signal, regime_info)
            if signal.stop_loss is not None:
                helper["stop_loss"] = signal.stop_loss
                helper["sl_price"] = signal.stop_loss
            if signal.take_profit is not None:
                helper["take_profit"] = signal.take_profit
                helper["tp_price"] = signal.take_profit

            open_before = len(self._open_positions)
            closed_before = len(self._closed_trades)
            try:
                await self._maybe_execute_slot_release(signal)
                await self.process_harness_signal_dict(
                    helper,
                    df,
                    regime_info=regime_info,
                    source_signal=signal,
                )
            except Exception as e:
                self.soak_metrics.record_loop_error()
                logger.error(f"Harness signal processing failed: {e}")
                continue

            if len(self._open_positions) > open_before:
                self.soak_metrics.entries_opened += len(self._open_positions) - open_before
            if len(self._closed_trades) > closed_before:
                self.soak_metrics.exits_triggered += len(self._closed_trades) - closed_before

    async def _process_exit_signal(self, signal: Signal) -> None:
        """Close open positions for symbol (from RiskManager or explicit exit)."""
        symbol = self.connector._normalize_symbol(signal.symbol)
        async with self._positions_lock:
            matching = [
                e for e in self._open_positions
                if self.connector._normalize_symbol(e["position"].symbol) == symbol
            ]
        for entry in matching:
            position = entry["position"]
            exit_price = signal.price or position.current_price or position.entry_price
            await self._close_position_by_id(entry["id"], exit_price, "risk_manager")

    async def _maybe_execute_slot_release(self, signal: Signal) -> None:
        """Close a fee-positive idle leg to free cap before a flagged entry."""
        release_id = getattr(signal, "slot_release_position_id", None)
        if not release_id:
            return
        async with self._positions_lock:
            entry = next(
                (e for e in self._open_positions if e["id"] == release_id),
                None,
            )
            if entry is None:
                return
            position = entry["position"]
            exit_price = (
                signal.price
                or position.current_price
                or position.entry_price
            )
        release_upnl = float(getattr(position, "unrealized_pnl", 0) or 0)
        try:
            from trading_bot.trade_notify import notify_slot_release

            notify_slot_release(
                release_position_id=release_id,
                release_exit_price=float(exit_price),
                signal=signal,
                release_pnl=release_upnl,
            )
        except Exception:
            pass
        await self._close_position_by_id(release_id, float(exit_price), "slot_release")
        if hasattr(self.soak_metrics, "record_slot_release"):
            self.soak_metrics.record_slot_release()
        try:
            from trading_bot.status_snapshot import append_soak_event

            append_soak_event(
                "slot_release",
                f"Released {release_id} @ {float(exit_price):.2f} before entry on {signal.symbol}",
                extra={"position_id": release_id, "symbol": signal.symbol},
            )
        except Exception:
            pass
        logger.info(
            "Slot release closed %s @ %.2f before entry on %s",
            release_id,
            float(exit_price),
            signal.symbol,
        )

    async def _process_entry_signal(
        self,
        signal: Signal,
        opened_this_batch: Optional[set[tuple[str, str]]] = None,
    ) -> None:
        """Open a new position from an entry signal (up to max concurrent)."""
        from trading_bot.live_signal_filters import (
            allow_short_trading_enabled,
            _is_short_entry_signal,
        )

        await self._maybe_execute_slot_release(signal)

        if _is_short_entry_signal(signal) and not allow_short_trading_enabled(self.config):
            self.soak_metrics.record_rejection("short_trading_disabled")
            logger.info(
                f"Short entry blocked (allow_short_trading=false): "
                f"{signal.symbol} {signal.side}"
            )
            return

        symbol = self.connector._normalize_symbol(signal.symbol)
        side = signal.side.lower()
        size = signal.size
        price = signal.price
        batch_key = (symbol, side)

        if opened_this_batch is not None:
            if batch_key in opened_this_batch:
                self.soak_metrics.record_rejection("duplicate_batch")
                logger.debug(f"Already opened {side} for {symbol} this batch, skipping duplicate")
                return

        allow_same_side_stack = bool(
            self.config and getattr(self.config, "ALLOW_CONCURRENT_SAME_SIDE", False)
        )
        async with self._positions_lock:
            if not allow_same_side_stack and self._has_open_position(symbol, side):
                self.soak_metrics.record_rejection("duplicate_side")
                logger.debug(
                    f"Open {side} already exists for {symbol} — wait for exit before re-entry"
                )
                return
            if self._open_position_count() >= self._max_concurrent_positions():
                self.soak_metrics.record_rejection("max_concurrent")
                logger.debug(
                    f"Max concurrent positions reached "
                    f"({self._max_concurrent_positions()}), skipping entry for {symbol}"
                )
                return

        is_valid, error_msg = self.risk_manager.check_risk_limits(symbol, size, price)
        if not is_valid:
            self.soak_metrics.record_rejection(error_msg or "risk")
            logger.warning(f"Risk limit check failed for {symbol}: {error_msg}")
            return

        rate_allowed, time_until_allowed = self.order_tracker.check_rate_limit(symbol)
        if not rate_allowed:
            self.soak_metrics.record_rejection("rate_limit")
            logger.warning(
                f"Rate limit for {symbol}: waiting {time_until_allowed:.1f}s since last order"
            )
            return

        if not self._validate_order_size(symbol, size, price):
            self.soak_metrics.record_rejection("order_size")
            logger.warning(f"Order size {size} for {symbol} fails exchange validation")
            return

        try:
            if self._execution_dry_run_active():
                # Paper / dry-run: simulate fill locally; never call exchange private API.
                fill_price = float(price) if price is not None else float(
                    getattr(signal, "price", 0) or 0
                )
                if fill_price <= 0:
                    try:
                        ticker = await self.connector.fetch_ticker(symbol)
                        fill_price = float(
                            ticker.get("last")
                            or ticker.get("last_price")
                            or ticker.get("close")
                            or 0
                        )
                    except Exception:
                        fill_price = 0.0
                if fill_price <= 0:
                    logger.warning(
                        "Dry-run entry skipped for %s: no fill price available", symbol
                    )
                    return
                if self.config:
                    fill_price = apply_entry_slippage(
                        fill_price, side, self.config, self._regime_info
                    )
                logger.info(
                    "Dry-run entry fill %s %s size=%s @ %s (no exchange place_order)",
                    side,
                    symbol,
                    size,
                    fill_price,
                )
                await self._open_position_from_fill(
                    symbol, side, size, fill_price, signal
                )
                if opened_this_batch is not None:
                    opened_this_batch.add(batch_key)
                return

            order = await self.connector.place_order(
                symbol=symbol,
                side=side,
                order_type="market" if price is None else "limit",
                price=price,
                size=size,
            )
            logger.info(f"Order placed: {order}")

            order_id = str(order.get("id", ""))
            if not order_id:
                logger.error("Order placed without ID - cannot track fill status")
                return

            try:
                confirmation = await asyncio.wait_for(
                    self._confirm_order_placed(order_id, symbol),
                    timeout=self.ORDER_CONFIRMATION_TIMEOUT,
                )
                if not confirmation:
                    logger.error(f"Order {order_id} confirmation failed")
                    return
            except asyncio.TimeoutError:
                logger.error(f"Order {order_id} confirmation timed out")
                return

            self.order_tracker.record_order(
                symbol=symbol,
                order_id=order_id,
                side=side,
                price=float(order.get("price", 0)),
                size=size,
            )

            filled, fill_price = await self._poll_order_fill(order_id, symbol, size)
            if not filled:
                self.order_tracker.cleanup_pending_orders(symbol)
                return

            if self.config:
                fill_price = apply_entry_slippage(
                    fill_price, side, self.config, self._regime_info
                )

            await self._open_position_from_fill(symbol, side, size, fill_price, signal)
            if opened_this_batch is not None:
                opened_this_batch.add(batch_key)

        except Exception as e:
            logger.error(f"Error executing order for {symbol}: {e}")
            raise

    async def _poll_order_fill(
        self, order_id: str, symbol: str, size: float
    ) -> tuple[bool, float]:
        max_poll_attempts = 60
        poll_interval = 2
        for _ in range(max_poll_attempts):
            order_status = await self.connector.fetch_order_status(order_id, symbol)
            status = order_status.get("status", "")
            filled_qty = order_status.get("filled", 0)

            if status in ("closed", "filled"):
                fill_price = float(order_status.get("price", 0) or 0)
                self.order_tracker.update_order_status(symbol, order_id, "filled")
                logger.info(f"Order filled: {order_id} @ {fill_price}")
                return True, fill_price

            if status in ("canceled", "rejected", "expired"):
                self.order_tracker.update_order_status(symbol, order_id, status)
                return False, 0.0

            if filled_qty > 0:
                logger.info(f"Order {order_id} partially filled: {filled_qty}/{size}")

            await asyncio.sleep(poll_interval)

        logger.warning(f"Order {order_id} did not fill within timeout")
        return False, 0.0

    async def _open_position_from_fill(
        self,
        symbol: str,
        side: str,
        size: float,
        fill_price: float,
        signal: Signal,
    ) -> None:
        """Create position with SL/TP and trade record after confirmed fill."""
        position = Position(symbol=symbol, side=side, size=size, entry_price=fill_price)
        position.update_price(fill_price)

        if self.config:
            apply_regime_sl_tp_to_signal(
                signal, self.config, self._regime_info, entry_price=fill_price
            )
        if signal.stop_loss:
            position.set_stop_loss(signal.stop_loss)
        if signal.take_profit:
            position.set_take_profit(signal.take_profit)

        # Backtest parity: trailing activates only after profit threshold in exit checks.
        position.trailing_stop_active = False
        position.trailing_stop_price = None
        if position.side == "long":
            position.highest_price_long = position.current_price
            position.lowest_price_short = None
        else:
            position.lowest_price_short = position.current_price
            position.highest_price_long = None

        position_id = self._new_position_id(symbol)
        entry_ts = signal.timestamp if getattr(signal, "timestamp", None) else datetime.now()
        trade_record = {
            "position_id": position_id,
            "symbol": symbol,
            "side": side,
            "size": size,
            "entry_price": fill_price,
            "entry_timestamp": entry_ts,
            "strategy": signal.strategy_name,
            "confidence": signal.confidence,
            "regime": self._regime_info or {},
            "entry_balance": self.risk_manager.balance,
            "stop_loss": signal.stop_loss,
            "take_profit": signal.take_profit,
        }

        async with self._positions_lock:
            self._open_positions.append({
                "id": position_id,
                "position": position,
                "trade": trade_record,
            })

        self.risk_manager.add_exposure_for_position(position)

        from .connector import MockConnector

        if isinstance(self.connector, MockConnector):
            self.connector.notify_position_update(symbol, side, size, fill_price)

        self.persistence.save_positions(self._positions_for_persistence())
        self._record_pnl()
        open_n = self._open_position_count()
        self._record_open_in_ledger(
            position_id=position_id,
            position=position,
            trade=trade_record,
            open_slots=open_n,
            max_slots=self._max_concurrent_positions(),
        )

        sl_str = f"{signal.stop_loss:.2f}" if signal.stop_loss else "None"
        tp_str = f"{signal.take_profit:.2f}" if signal.take_profit else "None"
        logger.info(
            f"Position opened: {position_id} {symbol} {side} size={size:.6f} @ {fill_price:.2f} "
            f"SL={sl_str} TP={tp_str} (open={open_n}/{self._max_concurrent_positions()})"
        )

    async def _close_position_by_id(
        self,
        position_id: str,
        exit_price: float,
        exit_reason: str,
    ) -> None:
        """Close one open position by id, realize PnL, and sync risk manager."""
        async with self._positions_lock:
            entry = next((e for e in self._open_positions if e["id"] == position_id), None)
            if entry is None:
                return
            position = entry["position"]
            trade = dict(entry.get("trade", {}))
            symbol = position.symbol

        if not trade:
            trade = {
                "symbol": symbol,
                "side": position.side,
                "size": position.size,
                "entry_price": position.entry_price,
                "entry_timestamp": datetime.now(),
            }
        else:
            trade.setdefault("size", position.size)
            trade.setdefault("entry_price", position.entry_price)
            trade.setdefault("side", position.side)
            trade.setdefault("symbol", symbol)

        exit_ts = self._resolve_exit_timestamp()
        balance = self.risk_manager.balance or 0.0
        new_balance, updated_trade = exit_position(
            position=position,
            trade=trade,
            exit_price=exit_price,
            fee_rate=self._fee_rate(),
            current_balance=balance,
            exit_timestamp=exit_ts,
        )
        updated_trade["exit_reason"] = exit_reason

        # Wave 1 PR4: apply funding on engine-only closes (purge/slot/manual/etc.)
        store = self._get_funding_store()
        if store is not None:
            try:
                from trading_bot.funding import (
                    apply_funding_to_closed_trade,
                    init_trade_funding_fields,
                )

                init_trade_funding_fields(
                    updated_trade,
                    updated_trade.get("entry_timestamp")
                    or trade.get("entry_timestamp")
                    or trade.get("timestamp"),
                )
                before_net = float(updated_trade.get("pnl") or 0)
                apply_funding_to_closed_trade(
                    updated_trade,
                    position,
                    exit_ts=exit_ts,
                    mark_price=float(exit_price),
                    store=store,
                )
                after_net = float(updated_trade.get("pnl") or 0)
                funding_delta = before_net - after_net  # funding reduces net
                if funding_delta:
                    new_balance = float(new_balance) - funding_delta
            except Exception as err:
                logger.warning(
                    "[Execution] funding on close failed for %s: %s", position_id, err
                )

        pnl = float(updated_trade["pnl"])
        self._sync_cash_balance(new_balance)

        close_side = "sell" if position.side == "long" else "buy"
        if self._execution_dry_run_active():
            logger.info(
                "Dry-run close for %s %s size=%s (local remove only; no place_order)",
                close_side,
                symbol,
                position.size,
            )
        else:
            try:
                await self.connector.place_order(
                    symbol=symbol,
                    side=close_side,
                    order_type="market",
                    price=None,
                    size=position.size,
                )
            except Exception as e:
                logger.warning(
                    f"Close order for {symbol} failed (position removed locally): {e}"
                )

        async with self._positions_lock:
            self._open_positions = [e for e in self._open_positions if e["id"] != position_id]
            remaining_entries = list(self._open_positions)
            remaining_for_symbol = any(
                self.connector._normalize_symbol(e["position"].symbol)
                == self.connector._normalize_symbol(symbol)
                for e in remaining_entries
            )

        # Wave 1 PR2: keep harness open book aligned after engine-only closes
        if self._use_harness_execution_path() and self._harness_bridge is not None:
            try:
                self._harness_bridge.sync_open_positions_from_engine(
                    remaining_entries,
                    capital=self._resolve_cash_balance(),
                )
            except Exception as err:
                logger.warning(
                    "[Execution] harness sync after engine close failed: %s", err
                )

        self.risk_manager.remove_exposure_for_position(position)
        if not remaining_for_symbol:
            self.order_tracker.cleanup(symbol)

        if pnl < 0:
            self.risk_manager.record_loss()
        else:
            self.risk_manager.record_win()

        if self.performance_tracker:
            self.performance_tracker.record_trade(
                signal_id=f"{symbol}_{exit_reason}",
                entry_price=trade["entry_price"],
                entry_timestamp=trade.get("entry_timestamp", datetime.now()),
                exit_price=exit_price,
                exit_timestamp=exit_ts,
                pnl=pnl,
                realized_pnl=pnl,
                size=trade.get("size", position.size),
            )

        regime_type = (trade.get("regime") or {}).get("regime", "unknown")
        if isinstance(trade.get("regime"), str):
            regime_type = trade["regime"]
        entry_px = trade["entry_price"]
        if entry_px:
            if position.side == "long":
                return_pct = (exit_price - entry_px) / entry_px * 100
            else:
                return_pct = (entry_px - exit_price) / entry_px * 100
        else:
            return_pct = 0.0

        funding_paid = float(updated_trade.get("funding_paid", 0) or 0)
        closed_record = {
            "position_id": position_id,
            "symbol": symbol,
            "side": position.side,
            "size": position.size,
            "entry_price": trade["entry_price"],
            "exit_price": exit_price,
            "stop_loss": trade.get("stop_loss") or position.stop_loss,
            "take_profit": trade.get("take_profit") or position.take_profit,
            "exit_reason": exit_reason,
            "pnl": round(pnl, 4),
            "gross_pnl": updated_trade.get(
                "gross_pnl", trade.get("gross_pnl", round(pnl, 4))
            ),
            "fees_paid": round(
                float(
                    updated_trade.get("fees_paid", trade.get("fees_paid", 0.0)) or 0.0
                ),
                4,
            ),
            "fee_rate": trade.get("fee_rate", self._fee_rate()),
            "funding_paid": round(funding_paid, 4),
            "net_pnl": round(
                float(updated_trade.get("net_pnl", pnl) or pnl), 4
            ),
            "hold_hours": updated_trade.get("hold_hours") or trade.get("hold_hours"),
            "return_pct": round(return_pct, 4),
            "strategy": trade.get("strategy"),
            "confidence": trade.get("confidence"),
            "regime": regime_type,
            "entry_timestamp": str(trade.get("entry_timestamp", "")),
            "exit_timestamp": str(updated_trade.get("exit_timestamp", exit_ts)),
        }
        self._record_close_in_ledger(position_id, exit_reason)
        if not self._register_closed_trade(closed_record):
            return

        # Wave 1 PR5: trail-off violation event
        if (
            exit_reason == "trailing_stop"
            and not bool(getattr(self.config, "TRAILING_STOP_ENABLED", False))
        ):
            try:
                from trading_bot.status_snapshot import append_soak_event, resolve_status_path

                append_soak_event(
                    "trailing_config_violation",
                    f"trailing_stop exit while TRAILING_STOP_ENABLED=false ({position_id})",
                    status_path=resolve_status_path(self.config),
                    extra={"position_id": position_id, "exit_reason": exit_reason},
                )
            except Exception:
                pass

        sl_val = closed_record["stop_loss"]
        tp_val = closed_record["take_profit"]
        sl_str = f"{sl_val:.2f}" if sl_val is not None else "None"
        tp_str = f"{tp_val:.2f}" if tp_val is not None else "None"
        logger.info(
            f"EXIT TRIGGERED: {exit_reason.upper()} | {position_id} | Regime: {regime_type} | "
            f"Entry: ${trade['entry_price']:,.2f} -> Exit: ${exit_price:,.2f} | "
            f"SL={sl_str} TP={tp_str} | PnL: ${pnl:,.2f} ({return_pct:.2f}%)"
        )

        self.persistence.save_positions(self._positions_for_persistence())

    def get_closed_trades(self) -> list[dict]:
        """Return all closed trades with SL/TP/PnL for reporting."""
        return list(self._closed_trades)

    async def _confirm_order_placed(self, order_id: str, symbol: str) -> bool:
        try:
            order_status = await self.connector.fetch_order_status(order_id, symbol)
            if order_status.get("status") == "canceled":
                return False
            status = order_status.get("status", "").lower()
            return status in ("open", "new", "pending", "closed", "filled")
        except Exception as e:
            logger.error(f"Failed to confirm order {order_id}: {e}")
            return False

    def _validate_order_size(self, symbol: str, size: float, price: Optional[float]) -> bool:
        if price is None or price <= 0:
            return False
        is_valid, _ = ExchangeValidator.validate_order_size(symbol, size, price)
        return is_valid

    async def _fetch_market_data(self) -> None:
        """Poll prices and check protective SL/TP/trailing exits for all open positions."""
        async with self._positions_lock:
            open_entries = self._snapshot_open_entries()

        if not open_entries:
            return

        cfg = self.config
        use_regime = getattr(cfg, "USE_REGIME_ADAPTATION", True) if cfg else True
        check_stops = getattr(cfg, "CHECK_PROTECTIVE_STOPS_PER_CANDLE", True) if cfg else True
        trail = trailing_params_for_regime(cfg, self._regime_info) if cfg else {
            "activation_pct": 1.0,
            "trail_distance_pct": 2.0,
            "max_trail_distance_pct": 5.0,
        }
        bar_high, bar_low = self._replay_bar_extremes()

        symbols = list(dict.fromkeys(
            self.connector._normalize_symbol(e["position"].symbol) for e in open_entries
        ))
        prices: dict[str, float] = {}
        for symbol in symbols:
            try:
                ticker = await self.connector.fetch_ticker(symbol)
                current_price = float(
                    ticker.get("last")
                    or ticker.get("last_price")
                    or ticker.get("close")
                    or 0
                )
                if current_price > 0:
                    prices[symbol] = current_price
            except Exception as e:
                self.soak_metrics.record_connector_error()
                logger.error(f"Error fetching market data for {symbol}: {e}")

        harness_exits = self._use_harness_execution_path()

        if harness_exits:
            await self._run_harness_mark_to_market(
                prices=prices,
                open_entries=open_entries,
                regime_info=self._regime_info,
            )

        for entry in open_entries:
            position = entry["position"]
            trade = entry["trade"]
            position_id = entry["id"]
            norm_symbol = self.connector._normalize_symbol(position.symbol)
            current_price = prices.get(norm_symbol)
            if not current_price:
                continue

            position.update_price(current_price)

            if harness_exits:
                continue

            regime = trade.get("regime", self._regime_info or {})
            exit_result = check_exit_conditions_for_position(
                position=position,
                trade=trade,
                signal_price=current_price,
                regime=regime if isinstance(regime, dict) else {"regime": regime},
                use_regime_adaptation=use_regime,
                check_protective_stops_per_candle=check_stops,
                trailing_stop_trail_distance_pct=trail["trail_distance_pct"],
                trailing_stop_activation_pct=trail["activation_pct"],
                trailing_stop_max_trail_distance_pct=trail["max_trail_distance_pct"],
                exit_on_opposite_signal=False,
                signal_side=None,
                bar_high=bar_high,
                bar_low=bar_low,
            )
            if exit_result:
                self.soak_metrics.exits_triggered += 1
                await self._close_position_by_id(
                    position_id,
                    exit_result["exit_price"],
                    exit_result["exit_reason"],
                )

    def _record_pnl(self) -> None:
        import time

        unrealized_pnl = 0.0
        for entry in self._open_positions:
            unrealized_pnl += entry["position"].unrealized_pnl

        self._pnl_history.append({
            "timestamp": time.time(),
            "unrealized_pnl": unrealized_pnl,
            "realized_pnl": self._realized_pnl,
            "total_pnl": unrealized_pnl + self._realized_pnl,
        })

    def get_pnl(self) -> dict:
        cash = self._resolve_cash_balance()
        current_equity = self._total_equity()
        if abs((self.risk_manager.balance or 0.0) - cash) > 0.001:
            self.risk_manager.set_balance(cash)
        self.risk_manager.reconcile_daily_start_balance(current_equity)
        total_unrealized = self._unrealized_pnl_total()
        total_realized = float(self._realized_pnl)
        self.risk_manager.reconcile_drawdown_peak(current_equity)

        return {
            "total_unrealized_pnl": total_unrealized,
            "total_realized_pnl": total_realized,
            "total_pnl": total_unrealized + total_realized,
            "total_balance": current_equity,
        }

    async def close_all_positions(self) -> None:
        async with self._positions_lock:
            entries = self._snapshot_open_entries()

        if not entries:
            logger.info("No positions to close")
            return

        logger.info(f"Closing {len(entries)} positions")
        for entry in entries:
            position = entry["position"]
            exit_price = position.current_price or position.entry_price
            try:
                await self._close_position_by_id(entry["id"], exit_price, "manual_close")
            except Exception as e:
                logger.error(f"Error closing position {entry['id']}: {e}")

    async def get_positions(self) -> dict:
        """Return open positions keyed by unique position id."""
        async with self._positions_lock:
            return {entry["id"]: entry["position"] for entry in self._open_positions}

    async def get_positions_by_symbol(self) -> dict:
        """Return latest open position per symbol (for strategy generation)."""
        async with self._positions_lock:
            by_symbol: dict[str, Position] = {}
            for entry in self._open_positions:
                by_symbol[entry["position"].symbol] = entry["position"]
            return by_symbol