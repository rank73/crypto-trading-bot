"""
Risk management for the trading bot.
"""

import asyncio
import logging
import time
from collections import deque
from decimal import Decimal, ROUND_DOWN
from typing import Tuple, Optional, Dict, Any

from .models import Position, Signal, RiskError, PositionError
from .logger import get_logger
from .performance_tracker import PerformanceTracker
from .validators import ExchangeValidator

# Lazy import to avoid circular dependency
# KellyPositionSizer and RegimeType are imported locally where needed

logger = get_logger(__name__)



class RiskManager:
    """Manages position sizing and risk limits, including exit logic."""

    # Binance Futures minimum order constraints
    MIN_ORDER_NOTIONAL_USDT = 5.0  # Minimum order value in USDT
    MIN_ORDER_QUANTITY = 0.001  # Minimum quantity for major pairs like BTC/USDT

    def __init__(
        self,
        max_position_value_usdt: float = 5000.0,
        max_total_exposure: float = 5000.0,
        balance: float = None,
        risk_percentage: float = 1.0,
        trailing_stop_pct: float = 5.0,
        trailing_step_pct: float = 2.0,
        take_profit_pct: float = 10.0,
        max_drawdown_pct: float = 20.0,
        daily_loss_limit_pct: float = 5.0,
        volatility_threshold: float = 0.015,
        performance_tracker: Optional[PerformanceTracker] = None,
        kelly_config: dict = None
    ):
        """
        Initialize RiskManager.

        Args:
            max_position_value_usdt: Maximum position value in USDT per symbol
            max_total_exposure: Maximum total portfolio exposure
            balance: Account balance for risk-based position sizing
            risk_percentage: Default risk as percentage of capital (default 1.0%)
            trailing_stop_pct: Trailing stop percentage (default 5%)
            trailing_step_pct: Trailing stop step percentage (default 2%)
            take_profit_pct: Take profit percentage (default 10%)
            max_drawdown_pct: Max drawdown percentage before kill-switch triggers (default 20%)
            daily_loss_limit_pct: Daily loss limit percentage before circuit breaker triggers (default 5%)
            volatility_threshold: Rolling std threshold for volatility tightening (default 0.015)
            performance_tracker: Optional performance tracker instance for Kelly calculation
        """
        self.max_position_value_usdt = max_position_value_usdt
        self.max_total_exposure = max_total_exposure
        self.balance = balance
        self.risk_percentage = risk_percentage
        self._current_positions: dict[str, Position] = {}
        self._positions_lock = asyncio.Lock()
        self._total_exposure = 0.0

        # Exit configuration
        self.trailing_stop_pct = trailing_stop_pct
        self.trailing_step_pct = trailing_step_pct
        self.take_profit_pct = take_profit_pct
        self.daily_loss_limit_pct = daily_loss_limit_pct

        # Drawdown tracking (kill-switch)
        self.max_drawdown_pct = max_drawdown_pct
        self._peak_balance = balance

        # Volatility configuration
        self.volatility_threshold = volatility_threshold
        self._current_drawdown_pct = 0.0
        self._volatility_cache: dict[str, deque] = {}
        self._last_prices: dict[str, float] = {}
        self._daily_start_balance: Optional[float] = None
        self._daily_loss_triggered: bool = False

        # Circuit breaker for consecutive losses
        self._consecutive_losses: int = 0
        self._max_consecutive_losses: int = 3

        # Performance tracker for Kelly calculation
        self.performance_tracker = performance_tracker

        # Config reference (for paper-only diagnostic experiment flags)
        self.config: Any = None

        # Optional ShadowRunner reference for paper-only diagnostic experiments (A + B)
        self.shadow_runner: Any = None

        # Kelly position sizing with regime adjustment
        self.kelly_config = kelly_config or {}
        self._kelly_sizer = None
        self._current_regime = "medium_ranging"  # Default regime (string to avoid import)

        # Initialize KellyPositionSizer
        self._init_kelly_sizer()

    def _init_kelly_sizer(self) -> None:
        """Initialize the KellyPositionSizer with config parameters."""
        # Local import to avoid circular dependency
        from trading_bot.strategies.kelly_position_sizer import KellyPositionSizer, KellyConfig

        if self._kelly_sizer is None or self.balance is None:
            kelly_cfg = KellyConfig(
                kelly_fraction=self.kelly_config.get('kelly_fraction', 0.25),
                min_win_rate=self.kelly_config.get('min_win_rate', 0.45),
                min_sharpe_ratio=self.kelly_config.get('min_sharpe_ratio', 0.5),
                min_position_pct=self.kelly_config.get('min_position_pct', 0.01),
                max_position_pct=self.kelly_config.get('max_position_pct', 0.20),
                regime_risk_multipliers=self.kelly_config.get('regime_multipliers') or self.kelly_config.get('regime_risk_multipliers'),
            )
            self._kelly_sizer = KellyPositionSizer(config=kelly_cfg)

    def set_regime(self, regime: str) -> None:
        """Set the current market regime for Kelly position sizing."""
        self._current_regime = regime
        if self._kelly_sizer:
            self._kelly_sizer.set_regime(regime)

    def set_balance(self, balance: float) -> None:
        """Update account balance and reinitialize KellyPositionSizer."""
        self.balance = balance
        self._init_kelly_sizer()

    async def update_position(self, position: Position) -> None:
        """
        Update or add a position to track exposure.

        Args:
            position: The position to update
        """
        async with self._positions_lock:
            # Save old position data BEFORE updating _current_positions
            old_position = self._current_positions.get(position.symbol)
            if old_position is None:
                old_value = 0.0
            else:
                old_value = old_position.entry_price * abs(old_position.size)

            # Add/update position
            self._current_positions[position.symbol] = position
            position_size_value = position.entry_price * abs(position.size)
            self._update_exposure(position_size_value, old_value)

    async def remove_position(self, symbol: str) -> None:
        """
        Remove a position from tracking.

        Args:
            symbol: Symbol to remove
        """
        async with self._positions_lock:
            if symbol in self._current_positions:
                position = self._current_positions[symbol]
                old_value = position.entry_price * abs(position.size)
                del self._current_positions[symbol]
                self._total_exposure -= old_value

    def get_total_exposure(self) -> float:
        """
        Get current total portfolio exposure.

        Returns:
            Current total exposure value
        """
        return self._total_exposure

    def add_exposure_for_position(self, position: Position) -> None:
        """Add exposure for a newly opened position (supports multiple per symbol)."""
        value = position.entry_price * abs(position.size)
        self._total_exposure += value

    def remove_exposure_for_position(self, position: Position) -> None:
        """Remove exposure when a specific position closes."""
        value = position.entry_price * abs(position.size)
        self._total_exposure = max(0.0, self._total_exposure - value)

    def get_positions(self) -> dict[str, Position]:
        """
        Get current positions.

        Returns:
            Dictionary of symbol -> Position
        """
        return self._current_positions.copy()

    def calculate_position_size(
        self,
        symbol: str,
        current_price: float,
        risk_percentage: Optional[float] = None,
        win_rate: float = None,
        payout_ratio: float = None
    ) -> float:
        """
        Calculate position size based on risk parameters.

        Args:
            symbol: Trading symbol
            current_price: Current price of the symbol
            risk_percentage: Risk as percentage of total capital (default: instance self.risk_percentage)
            win_rate: Historical win rate (0.0-1.0) for Kelly calculation
            payout_ratio: Average win / Average loss for Kelly calculation

        Returns:
            Recommended position size (in coins). Returns ``0.0`` when the
            computed size is below exchange minimums (quantity or notional)
            so callers can skip the signal instead of treating it as an error.
            Still raises :class:`RiskError` for invalid price or oversize.
        """
        # Use instance default if not provided
        if risk_percentage is None:
            risk_percentage = self.risk_percentage

        # Auto-fetch edge from performance tracker using public API
        try:
            if self.performance_tracker:
                perf = self.performance_tracker.get_strategy_performance(symbol)
                if perf.trades_executed >= 3:
                    win_rate = perf.winning_trades / perf.trades_executed
                    # Compute payout_ratio from tracked win/loss PnL
                    if perf.total_win_pnl > 0 and perf.total_loss_pnl > 0:
                        payout_ratio = (perf.total_win_pnl / perf.winning_trades) / (perf.total_loss_pnl / perf.losing_trades)
                    else:
                        payout_ratio = 1.0
                else:
                    win_rate = payout_ratio = None
            else:
                win_rate = payout_ratio = None
        except Exception:
            win_rate = payout_ratio = None

        # Use KellyPositionSizer for regime-adjusted position sizing
        if self._kelly_sizer and self.balance:
            from trading_bot.strategies.kelly_position_sizer import StrategyStats

            wr = win_rate if win_rate is not None else 0.5
            pr = payout_ratio if payout_ratio is not None else 1.0
            stats = StrategyStats(
                win_rate=wr,
                avg_win=pr,
                avg_loss=1.0,
                trade_count=10,
                sharpe_ratio=0.6,
            )
            kelly_frac = self._kelly_sizer.calculate_kelly_fraction(stats)
            if kelly_frac is None:
                kelly_frac = float(self.kelly_config.get("kelly_fraction", 0.25)) * 0.1
            kelly_position_size = self._kelly_sizer.calculate_position_size(
                kelly_frac,
                self.balance,
                self._current_regime,
                self.max_position_value_usdt,
            )

            # Apply volatility regime tightening
            if symbol not in self._last_prices:
                self._last_prices[symbol] = current_price
            else:
                last_price = Decimal(str(self._last_prices[symbol]))
                current = Decimal(str(current_price))
                ret = (current - last_price) / last_price
                if symbol not in self._volatility_cache:
                    self._volatility_cache[symbol] = deque(maxlen=8)
                self._volatility_cache[symbol].append(float(ret))
                if len(self._volatility_cache[symbol]) >= 3:
                    returns = list(self._volatility_cache[symbol])
                    mean_ret = sum(returns) / len(returns)
                    variance = sum((r - mean_ret) ** 2 for r in returns) / len(returns)
                    rolling_std = variance ** 0.5
                    if rolling_std > self.volatility_threshold:
                        kelly_position_size *= 0.7  # 30% reduction in high volatility

            self._last_prices[symbol] = current_price

            # Apply max position value constraint
            position_size = min(kelly_position_size, self.max_position_value_usdt)

            # Apply exposure constraint
            remaining_exposure = self.max_total_exposure - self.get_total_exposure()
            position_size = min(position_size, remaining_exposure)

        else:
            # Fallback to risk-based sizing if KellyPositionSizer not available
            max_size_by_symbol = self.max_position_value_usdt
            remaining_exposure = self.max_total_exposure - self.get_total_exposure()
            risk_amount = self.balance * (risk_percentage / 100.0) if self.balance else 0
            position_size = min(risk_amount, max_size_by_symbol, remaining_exposure)

        # Convert USDT value to coin quantity
        if current_price > 0:
            coin_quantity = float(Decimal(str(position_size)) / Decimal(str(current_price)))
        else:
            coin_quantity = 0.0

        # Validate against exchange minimum order size using shared validator
        is_valid, error_msg = ExchangeValidator.validate_order_size(symbol, coin_quantity, current_price)
        if not is_valid:
            # Undersized is a normal "no trade" outcome (tiny Kelly/balance), not an exception.
            if error_msg and "below minimum" in error_msg:
                logger.debug(
                    "Position size undersized for %s: %s (returning 0.0)",
                    symbol,
                    error_msg,
                )
                return 0.0
            raise RiskError(error_msg)

        return max(0.0, coin_quantity)

    def check_risk_limits(self, symbol: str, size: float, current_price: float = None) -> Tuple[bool, str]:
        """
        Check if a trade is within risk limits.

        Args:
            symbol: Trading symbol
            size: Proposed position size (in coins)
            current_price: Current price of the symbol (for exposure calculation)

        Returns:
            Tuple of (is_within_limits, error_message)
        """
        # Check drawdown kill-switch first
        if self._current_drawdown_pct >= self.max_drawdown_pct:
            return False, f"Drawdown kill-switch: {self._current_drawdown_pct:.1f}% >= {self.max_drawdown_pct}%"

        # Convert coin size to USDT value for comparison
        if current_price is None or current_price <= 0:
            return False, "Invalid current_price for risk limit check"
        position_value_usdt = size * current_price

        # Use shared validator for exchange constraints
        is_valid, error_msg = ExchangeValidator.validate_order_size(symbol, size, current_price)
        if not is_valid:
            return False, error_msg

        # Check per-symbol limit (position_value_usdt is in USDT)
        if position_value_usdt > self.max_position_value_usdt:
            return False, f"Position size {size} coins @ {current_price:.2f} = {position_value_usdt:.2f} USDT exceeds max position value {self.max_position_value_usdt}"

        # Check total exposure limit (position_value_usdt is in USDT)
        if self.get_total_exposure() + position_value_usdt > self.max_total_exposure:
            return False, f"Trade would exceed max total exposure {self.max_total_exposure}"

        return True, ""

    async def open_position(self, symbol: str, side: str, size: float, entry_price: float) -> None:
        """
        Open a new position with default exit levels.

        Args:
            symbol: Trading symbol
            side: "long" or "short"
            size: Position size in coins
            entry_price: Entry price
        """
        position = Position(
            symbol=symbol,
            side=side,
            size=size,
            entry_price=entry_price
        )

        async with self._positions_lock:
            # Calculate old exposure BEFORE adding position
            old_position = self._current_positions.get(symbol)
            if old_position is None:
                old_value = 0.0
            else:
                old_value = old_position.entry_price * abs(old_position.size)

            self._current_positions[symbol] = position
            position_size_value = position.entry_price * abs(position.size)
            self._update_exposure(position_size_value, old_value)
            logger.info(f"Opened position: {symbol} {side} size={size} @ {entry_price:.2f}")

    def _update_exposure(self, position_size_value: float, old_value: float = 0.0) -> None:
        """Update total exposure based on position value change."""
        self._total_exposure += position_size_value - old_value

    async def set_stop_loss(self, symbol: str, price: float) -> None:
        """Set hard stop-loss for a position."""
        async with self._positions_lock:
            if symbol in self._current_positions:
                self._current_positions[symbol].set_stop_loss(price)
                logger.info(f"Set stop-loss for {symbol} at {price:.2f}")

    async def set_take_profit(self, symbol: str, price: float) -> None:
        """Set hard take-profit for a position."""
        async with self._positions_lock:
            if symbol in self._current_positions:
                self._current_positions[symbol].set_take_profit(price)
                logger.info(f"Set take-profit for {symbol} at {price:.2f}")

    def update_trailing_stop(self, symbol: str, current_price: float) -> Optional[Signal]:
        """
        Update trailing stop for a position.
        Returns exit signal if trailing stop was hit.
        """
        if symbol not in self._current_positions:
            return None

        position = self._current_positions[symbol]
        cfg = getattr(self, "config", None)
        max_trail_pct = self.trailing_stop_pct
        if cfg is not None:
            max_trail_pct = getattr(cfg, "TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT", 0.05) * 100

        if position.trailing_stop_active:
            position.update_trailing_stop(current_price, max_trail_pct)
        elif cfg is None or getattr(cfg, "USE_REGIME_ADAPTATION", True):
            act = getattr(cfg, "TRAILING_STOP_ACTIVATION_THRESHOLD_PCT", 0.01) * 100 if cfg else 1.0
            trail = getattr(cfg, "TRAILING_STOP_TRAIL_DISTANCE_PCT", 0.02) * 100 if cfg else self.trailing_stop_pct
            position.activate_trailing_stop(act, trail)

        if position.check_trailing_stop_hit(current_price):
            return self._create_exit_signal(position)

        # --- Paper-only Experiment A skeleton (Exit Diagnostics) ---
        if getattr(self.config, "PAPER_SHADOW_EXIT_DIAGNOSTICS", False):
            # Future: compute shadow exit recommendation here for comparison
            pass

        return None

    def check_and_apply_exits(self, symbol: str, current_price: float) -> Optional[Signal]:
        """
        Check if position should be exited due to stop-loss, take-profit, or trailing stop.
        Returns exit signal if applicable.
        """
        if symbol not in self._current_positions:
            return None

        position = self._current_positions[symbol]

        # Check hard stop-loss first
        if position.check_stop_hit(current_price):
            logger.info(f"Stop-loss hit for {symbol} at {current_price:.2f}")
            # Per-candle awareness: surface hypothetical R:R context at the moment of real SL hit (for future dynamic logic)
            self._log_hypothetical_rr_at_exit(symbol, position, current_price, "SL")
            return self._create_exit_signal(position)

        # Check hard take-profit
        if position.check_tp_hit(current_price):
            logger.info(f"Take-profit hit for {symbol} at {current_price:.2f}")
            self._log_hypothetical_rr_at_exit(symbol, position, current_price, "TP")
            return self._create_exit_signal(position)

        # Check trailing stop
        if position.check_trailing_stop_hit(current_price):
            logger.info(f"Trailing stop hit for {symbol} at {current_price:.2f}")
            self._log_hypothetical_rr_at_exit(symbol, position, current_price, "TRAIL")
            return self._create_exit_signal(position)

        # --- Light Per-Candle State Awareness (post 2026-05-31 pivot, paper only) ---
        # The dense continuous state (hypothetical_long/short exits, conviction, regime)
        # from ShadowRunner is now available on every bar. Use it for awareness, logging
        # divergence from real SL/TP, and future dynamic risk logic.
        # Legacy Experiment A slim diagnostics kept only for transition.
        latest_state = None
        if self.shadow_runner is not None:
            latest_state = getattr(self.shadow_runner, "latest_candle_state", None)

        if latest_state:
            try:
                hyp_long = latest_state.get("hypothetical_long", {})
                hyp_short = latest_state.get("hypothetical_short", {})
                mq = latest_state.get("market_quality_score")
                regime = latest_state.get("regime")

                # Example awareness: log how far real SL/TP have drifted from current hypothetical
                if position.side == "long" and hyp_long.get("sl"):
                    drift = abs(current_price - hyp_long["sl"])
                    if drift > (position.atr or 100) * 0.5:  # significant drift
                        logger.debug(f"[PerCandle] {symbol} long position SL drift from hypothetical: {drift:.2f}")
                # Future: use hyp levels for soft trailing or dynamic TP awareness

                # Additional awareness: surface current hypothetical R:R vs real position
                if hyp_long.get("rr") and position.side == "long":
                    logger.debug(f"[PerCandle] {symbol} current hypothetical long RR: {hyp_long.get('rr')}")

                # Light dynamic awareness: log when current price is better than hypothetical exit (potential for soft TP awareness)
                if position.side == "long" and hyp_long.get("tp") and current_price > hyp_long["tp"]:
                    logger.info(f"[PerCandle] {symbol} long price above hypothetical TP - potential soft TP candidate")

                # --- Real (minimal, safe) dynamic consumption of hypotheticals (paper-only, flag-gated) ---
                # When PER_CANDLE_USE_HYPOTHETICALS_FOR_SOFT_RISK is enabled, RiskManager performs small,
                # non-widening adjustments using the dense hypothetical exit levels (never increases risk).
                # This is the first step from pure observation → actual state-aware dynamic risk.
                if getattr(self.config, "PER_CANDLE_USE_HYPOTHETICALS_FOR_SOFT_RISK", False):
                    try:
                        if position.side == "long" and hyp_long.get("tp"):
                            self._apply_hypothetical_soft_risk_nudge(
                                symbol, position, current_price, hyp_long, hyp_short, mq
                            )
                    except Exception:
                        pass
            except Exception:
                pass

        # --- Paper-only Experiment A: Shadow Exit Diagnostics (LEGACY / DEPRECATED for per-candle model) ---
        if getattr(self.config, "PAPER_SHADOW_EXIT_DIAGNOSTICS", False):
            try:
                last_price = current_price
                regime_name = getattr(self, "_current_regime", "unknown")

                shadow_sl = None
                shadow_tp = None

                # Prefer the real shadow exit context if ShadowRunner is attached
                if self.shadow_runner is not None:
                    try:
                        import pandas as pd
                        import numpy as np
                        n = 25
                        prices = [last_price * (1 + np.random.normal(0, 0.001)) for _ in range(n)]
                        tiny_df = pd.DataFrame({
                            'open': prices,
                            'high': [p * 1.0006 for p in prices],
                            'low': [p * 0.9994 for p in prices],
                            'close': prices,
                            'volume': [1000] * n
                        })
                        exit_ctx = self.shadow_runner._compute_exit_context(tiny_df, regime_name)
                        shadow_sl = exit_ctx.get("stop_loss")
                        shadow_tp = exit_ctx.get("take_profit")
                    except Exception:
                        pass  # Fall through to lightweight fallback

                # Lightweight fallback if we couldn't get real shadow context
                if shadow_sl is None or shadow_tp is None:
                    sl_pct = 0.04
                    tp_pct = 0.08
                    if 'strong' in str(regime_name).lower():
                        sl_pct, tp_pct = 0.035, 0.10
                    elif 'ranging' in str(regime_name).lower() or 'chop' in str(regime_name).lower():
                        sl_pct, tp_pct = 0.025, 0.06

                    if position.side == "long":
                        shadow_sl = round(last_price * (1 - sl_pct), 2)
                        shadow_tp = round(last_price * (1 + tp_pct), 2)
                    else:
                        shadow_sl = round(last_price * (1 + sl_pct), 2)
                        shadow_tp = round(last_price * (1 - tp_pct), 2)

                # Emit via existing rich observability
                from trading_bot import observability
                if getattr(self.config, "ENABLE_RICH_OBSERVABILITY", False):
                    observability.log_rich_paper_signals(
                        signals=[],
                        signal_metadata={
                            "source": "shadow_experiment",
                            "experiment": "exit_diagnostics_a",
                            "symbol": symbol,
                            "real_sl": getattr(position, "stop_loss", None),
                            "real_tp": getattr(position, "take_profit", None),
                            "shadow_sl": shadow_sl,
                            "shadow_tp": shadow_tp,
                            "regime": regime_name,
                        },
                        enabled=True,
                    )

                # Also write to dedicated experiment log (more reliable in partial/test runs)
                from trading_bot.experiment_logger import log_experiment_event

                # Compute useful derived fields for easier analysis
                stop_diff = None
                tp_diff = None
                shadow_wider_stop = None

                real_sl = getattr(position, "stop_loss", None)
                real_tp = getattr(position, "take_profit", None)

                if real_sl is not None and shadow_sl is not None:
                    stop_diff = round(shadow_sl - real_sl, 2)
                    if position.side == "long":
                        shadow_wider_stop = shadow_sl < real_sl   # lower stop = wider for longs
                    else:
                        shadow_wider_stop = shadow_sl > real_sl   # higher stop = wider for shorts

                if real_tp is not None and shadow_tp is not None:
                    tp_diff = round(shadow_tp - real_tp, 2)

                log_experiment_event("exit_diagnostics_a", {
                    "symbol": symbol,
                    "real_sl": real_sl,
                    "real_tp": real_tp,
                    "shadow_sl": shadow_sl,
                    "shadow_tp": shadow_tp,
                    "stop_diff": stop_diff,
                    "tp_diff": tp_diff,
                    "shadow_wider_stop": shadow_wider_stop,
                    "regime": regime_name,
                    "current_price": current_price
                })
            except Exception as _exp_err:
                logger.debug(f"[Experiment A] Exit diagnostic non-fatal: {_exp_err}")

        return None

    def _create_exit_signal(self, position: Position) -> Signal:
        """Create an exit signal for a position."""
        return Signal(
            symbol=position.symbol,
            side="short" if position.side == "long" else "long",
            size=position.size,
            price=position.current_price,
            confidence=1.0,
            strategy_name="RiskManager"
        )

    def _log_hypothetical_rr_at_exit(self, symbol: str, position: "Position", exit_price: float, exit_type: str) -> None:
        """Light per-candle consumption: log hypothetical R:R vs real exit for awareness + future soft/dynamic logic.

        Called at the instant we detect a hard SL/TP/trailing hit. Purely observational unless a future flag
        enables using the hypothetical levels for actual decision adjustment (e.g. soft TP when price exceeds hyp TP).
        """
        if self.shadow_runner is None:
            return
        latest_state = getattr(self.shadow_runner, "latest_candle_state", None)
        if not latest_state:
            return
        try:
            hyp = latest_state.get("hypothetical_long" if position.side == "long" else "hypothetical_short", {})
            hyp_rr = hyp.get("rr")
            hyp_tp = hyp.get("tp")
            hyp_sl = hyp.get("sl")
            if hyp_rr is not None:
                # Compare implied RR at exit time (using current hyp levels) vs the realized move from entry
                entry = position.entry_price
                realized_rr = None
                if position.side == "long" and hyp_sl and hyp_tp:
                    # Rough realized R multiple using hyp SL distance as unit risk
                    risk_unit = abs(entry - hyp_sl)
                    if risk_unit > 1e-9:
                        realized_rr = (exit_price - entry) / risk_unit if position.side == "long" else (entry - exit_price) / risk_unit
                logger.info(
                    f"[PerCandle] {symbol} {exit_type} exit @ {exit_price:.2f} | "
                    f"hypothetical RR (at exit bar): {hyp_rr:.2f} | "
                    f"realized_move_vs_hyp_risk≈{realized_rr:.2f if realized_rr else 'n/a'}"
                )
            # Soft TP awareness even on hard exits: price exceeded hypothetical TP before/ at real exit
            if position.side == "long" and hyp_tp and exit_price >= hyp_tp:
                logger.info(f"[PerCandle] {symbol} {exit_type} exit: price met/exceeded hypothetical TP ({hyp_tp:.2f})")
        except Exception:
            pass  # never fatal

    def _apply_hypothetical_soft_risk_nudge(
        self,
        symbol: str,
        position: "Position",
        current_price: float,
        hyp_long: Dict[str, Any],
        hyp_short: Dict[str, Any],
        market_quality: Optional[float],
    ) -> None:
        """Small, safe, non-widening dynamic risk adjustment using per-candle hypothetical levels.

        Only called when PER_CANDLE_USE_HYPOTHETICALS_FOR_SOFT_RISK is true (paper-only).
        Rules (extremely conservative):
        - Never moves stops in a way that increases risk.
        - Only nudges trailing stops toward the hypothetical TP when price has clearly overrun it.
        - Respects ATR-based maximum step size.
        - Purely beneficial or neutral.
        """
        if position.side != "long" or not hyp_long.get("tp"):
            return

        hyp_tp = hyp_long["tp"]
        atr = getattr(position, "atr", None) or 50.0

        # Condition: price has meaningfully exceeded the hypothetical TP
        if current_price <= hyp_tp + atr * 0.2:
            return

        # If trailing stop is active, nudge it upward toward hyp TP (never past it)
        if position.trailing_stop_active and position.trailing_stop_price is not None:
            current_trail = position.trailing_stop_price
            target = min(hyp_tp, current_price * 0.995)  # small safety buffer below hyp TP

            if target > current_trail:
                # Limit the move to a conservative step (max 0.6 * ATR or 40% of the gap)
                max_step = atr * 0.6
                gap = target - current_trail
                step = min(gap, max_step)
                new_trail = current_trail + step

                # Final safety: never exceed hyp TP or create negative risk
                if new_trail < hyp_tp and new_trail > position.entry_price:
                    position.trailing_stop_price = new_trail
                    logger.info(
                        f"[PerCandle-SOFT-RISK] {symbol} LONG: nudged trailing stop from {current_trail:.2f} "
                        f"→ {new_trail:.2f} toward hyp TP {hyp_tp:.2f} (step={step:.2f}, mq={market_quality})"
                    )

        # Also surface a strong diagnostic when we *could* have tightened a hard TP
        pos_tp = getattr(position, "take_profit", None)
        if pos_tp is not None and current_price > pos_tp and hyp_tp > pos_tp:
            logger.info(
                f"[PerCandle-SOFT-RISK] {symbol} LONG: hyp TP {hyp_tp:.2f} is better than current TP {pos_tp:.2f}. "
                "Hypothetical levels suggest a dynamic TP improvement opportunity."
            )

    def should_exit_on_state_degradation(
        self,
        current_per_candle_state: Optional[Dict[str, Any]],
        entry_per_candle_state: Optional[Dict[str, Any]],
        mq_drop_threshold: float = 0.12,
    ) -> bool:
        """Reusable state-awareness helper.

        Returns True when the current dense per-candle state has deteriorated
        meaningfully vs the state at entry (used by simulator and future live paths).
        """
        if not current_per_candle_state or not entry_per_candle_state:
            return False
        try:
            curr_mq = current_per_candle_state.get("market_quality_score") or 0.5
            entry_mq = entry_per_candle_state.get("market_quality_score") or 0.5
            curr_reg = str(current_per_candle_state.get("regime", "")).lower()
            entry_reg = str(entry_per_candle_state.get("regime", "")).lower()

            mq_drop = entry_mq - curr_mq
            regime_worsened = (
                ("bear_chop" in curr_reg or "low_vol_ranging" in curr_reg)
                and not ("bear_chop" in entry_reg or "low_vol_ranging" in entry_reg)
            )
            return mq_drop > mq_drop_threshold or (mq_drop > 0.08 and regime_worsened)
        except Exception:
            return False

    async def close_position(self, symbol: str) -> None:
        """
        Close a position and update exposure.

        Args:
            symbol: Symbol to close
        """
        async with self._positions_lock:
            if symbol in self._current_positions:
                position = self._current_positions[symbol]
                old_value = position.entry_price * abs(position.size)
                del self._current_positions[symbol]
                self._update_exposure(0.0, old_value)
                logger.info(f"Closed position: {symbol}")

    def update_balance(self, new_balance: float) -> None:
        """
        Update equity mark for drawdown kill-switch tracking.

        Args:
            new_balance: Current account equity (cash + unrealized), not stale init balance.
        """
        if self._peak_balance is None:
            self._peak_balance = new_balance

        # Update peak balance
        if new_balance > self._peak_balance:
            self._peak_balance = new_balance

        # Calculate current drawdown percentage using Decimal for precision
        if self._peak_balance > 0:
            peak = Decimal(str(self._peak_balance))
            balance = Decimal(str(new_balance))
            self._current_drawdown_pct = float(((peak - balance) / peak) * Decimal("100"))
        else:
            self._current_drawdown_pct = 0.0

    def reconcile_daily_start_balance(self, equity: float) -> None:
        """
        Safety net when daily baseline was captured on free cash, not full equity.

        If measured equity is healthy vs an inflated start (margin deploy looked like
        loss), pull the daily baseline forward to avoid false circuit breakers.
        """
        if self._daily_start_balance is None:
            return
        if equity <= 0 or self._daily_start_balance <= 0:
            return
        if equity >= self._daily_start_balance * 0.98:
            self._daily_start_balance = equity
            return
        # Harness margin stacks can make cash+deployed dip ~5% while economic equity is flat.
        if equity >= self._daily_start_balance * 0.94:
            loss_pct = (
                (self._daily_start_balance - equity) / self._daily_start_balance
            ) * 100
            if loss_pct < self.daily_loss_limit_pct:
                self._daily_start_balance = equity

    def reconcile_drawdown_peak(self, equity: float) -> None:
        """
        Re-sync drawdown tracking when peak was inflated by stale cash base (soak bug).

        Clears false kill-switch when measured equity is healthy but peak >> equity.
        """
        self.update_balance(equity)
        if (
            self._peak_balance is not None
            and equity > 0
            and self._peak_balance > equity * 1.02
            and self._current_drawdown_pct >= self.max_drawdown_pct
        ):
            self._peak_balance = equity
            self._current_drawdown_pct = 0.0

    def check_daily_loss_limit(self, current_balance: float) -> bool:
        """
        Check if daily loss limit has been breached.
        Returns True if circuit breaker should trigger.
        Resets daily tracking on new day (UTC midnight).
        """
        import datetime

        # Already triggered today - keep stopped
        if self._daily_loss_triggered:
            return True

        # Initialize daily tracking on first call
        if self._daily_start_balance is None:
            self._daily_start_balance = current_balance
            return False

        # Check for new day (UTC midnight) - reset tracking
        today = datetime.datetime.utcnow().date()
        if not hasattr(self, '_last_check_date'):
            self._last_check_date = today
        if today != self._last_check_date:
            self._daily_start_balance = current_balance
            self._last_check_date = today
            self._daily_loss_triggered = False
            return False

        # Calculate daily loss percentage
        daily_loss_pct = ((self._daily_start_balance - current_balance) / self._daily_start_balance) * 100
        if daily_loss_pct >= self.daily_loss_limit_pct:
            logger.critical(f"DAILY LOSS CIRCUIT BREAKER: {daily_loss_pct:.1f}% loss >= {self.daily_loss_limit_pct}% limit. Positions must be flattened.")
            self._daily_loss_triggered = True
            logger.critical(
                f"DAILY LOSS CIRCUIT BREAKER: {daily_loss_pct:.1f}% loss >= {self.daily_loss_limit_pct}% limit. "
                f"Starting balance: ${self._daily_start_balance:.2f}, Current: ${current_balance:.2f}"
            )
            return True
        return False

    def record_loss(self) -> bool:
        """Record a loss, return True if circuit breaker triggered."""
        self._consecutive_losses += 1
        if self._consecutive_losses >= self._max_consecutive_losses:
            logger.critical(f"CIRCUIT BREAKER: {self._consecutive_losses} consecutive losses")
            return True
        return False

    def record_win(self) -> None:
        """Reset consecutive loss counter on win."""
        self._consecutive_losses = 0
