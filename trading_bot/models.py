from datetime import datetime
"""
Core data models for the trading bot.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, Literal, Dict, Any
import pandas as pd


class TradingBotError(Exception):
    """Base exception for trading bot errors."""
    pass


class PositionError(TradingBotError):
    """Exception raised for position-related errors."""
    pass


class SignalError(TradingBotError):
    """Exception raised for signal-related errors."""
    pass


class RiskError(TradingBotError):
    """Exception raised for risk management errors."""
    pass


class DataError(TradingBotError):
    """Exception raised for data loading/processing errors."""
    pass


@dataclass
class Position:
    """Represents a trading position."""
    symbol: str
    side: Literal["long", "short"]
    size: float
    entry_price: float
    current_price: float = field(default=0.0, init=False)
    unrealized_pnl: float = field(default=0.0, init=False)

    # Exit levels
    stop_loss: Optional[float] = field(default=None, init=False)
    take_profit: Optional[float] = field(default=None, init=False)

    # Trailing stop fields
    trailing_stop_active: bool = field(default=False, init=False)
    trailing_stop_price: Optional[float] = field(default=None, init=False)
    highest_price_long: Optional[float] = field(default=None, init=False)  # For long positions
    lowest_price_short: Optional[float] = field(default=None, init=False)   # For short positions

    def update_price(self, price: float) -> None:
        """Update current price and calculate unrealized PnL."""
        self.current_price = price
        self.unrealized_pnl = (price - self.entry_price) * self.size if self.side == "long" else (self.entry_price - price) * self.size

    def set_stop_loss(self, price: float) -> None:
        """Set hard stop-loss price."""
        self.stop_loss = price

    def set_take_profit(self, price: float) -> None:
        """Set hard take-profit price."""
        self.take_profit = price

    def check_tp_hit(self, current_price: float) -> bool:
        """Check if take-profit has been hit."""
        if self.take_profit is None:
            return False
        if self.side == "long":
            return current_price >= self.take_profit
        else:
            return current_price <= self.take_profit

    # Trailing stop methods
    def activate_trailing_stop(self, activation_threshold_pct: float, trail_distance_pct: float) -> None:
        """Activate trailing stop when profit threshold is met."""
        if self.side == "long":
            profit_pct = (self.current_price - self.entry_price) / self.entry_price * 100
            if profit_pct >= activation_threshold_pct:
                self.trailing_stop_active = True
                self.trailing_stop_price = self.current_price * (1 - trail_distance_pct / 100)
                self.highest_price_long = self.current_price
        else:  # short
            profit_pct = (self.entry_price - self.current_price) / self.entry_price * 100
            if profit_pct >= activation_threshold_pct:
                self.trailing_stop_active = True
                self.trailing_stop_price = self.current_price * (1 + trail_distance_pct / 100)
                self.lowest_price_short = self.current_price

    def update_trailing_stop(self, current_price: float, max_trail_distance_pct: float) -> None:
        """Update trailing stop price based on new highs/lows."""
        if not self.trailing_stop_active:
            return

        if self.side == "long":
            if self.highest_price_long is None or current_price > self.highest_price_long:
                self.highest_price_long = current_price
                new_stop = self.highest_price_long * (1 - max_trail_distance_pct / 100)
                if new_stop > self.trailing_stop_price:
                    self.trailing_stop_price = new_stop
        else:  # short
            if self.lowest_price_short is None or current_price < self.lowest_price_short:
                self.lowest_price_short = current_price
                new_stop = self.lowest_price_short * (1 + max_trail_distance_pct / 100)
                if new_stop < self.trailing_stop_price:
                    self.trailing_stop_price = new_stop

    def check_trailing_stop_hit(self, current_price: float) -> bool:
        """Check if trailing stop has been hit."""
        if not self.trailing_stop_active or self.trailing_stop_price is None:
            return False

        if self.side == "long":
            return current_price <= self.trailing_stop_price
        else:
            return current_price >= self.trailing_stop_price

    def check_stop_hit(self, current_price: float) -> bool:
        """Check if stop-loss has been hit."""
        if self.stop_loss is None:
            return False
        if self.side == "long":
            return current_price <= self.stop_loss
        else:
            return current_price >= self.stop_loss

    def check_tp_hit(self, current_price: float) -> bool:
        """Check if take-profit has been hit."""
        if self.take_profit is None:
            return False
        if self.side == "long":
            return current_price >= self.take_profit
        else:
            return current_price <= self.take_profit


@dataclass
class Signal:
    """Trade signal with symbol, side, size, and optional metadata."""
    symbol: str
    side: str  # "long" or "short"
    size: float
    price: Optional[float] = None
    confidence: float = 1.0
    strategy_name: str = ""
    timestamp: Optional[datetime] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    slot_release_position_id: Optional[str] = None

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Signal":
        """Construct Signal from dict with type safety."""
        return cls(
            symbol=str(d.get('symbol', '')),
            side=str(d.get('side', '')),
            size=float(d.get('size', 0)),
            price=float(d['price']) if d.get('price') is not None else None,
            confidence=float(d.get('confidence', 1.0)),
            strategy_name=str(d.get('strategy_name', '')),
            timestamp=d.get('timestamp'),
            stop_loss=float(d['stop_loss']) if d.get('stop_loss') is not None else None,
            take_profit=float(d['take_profit']) if d.get('take_profit') is not None else None,
        )


class Strategy(ABC):
    """Abstract base class for trading strategies."""

    def __init__(self, config, warmup_signals: int = 0):
        """Initialize strategy with warm-up period support."""
        self._signals_received = 0
        self.warmup_signals = warmup_signals

    def is_in_warmup(self) -> bool:
        """Check if strategy is still in warm-up period."""
        return self.warmup_signals > 0 and self._signals_received < self.warmup_signals

    def mark_signal_received(self) -> None:
        """Called when a signal is successfully processed (increments warm-up counter)."""
        self._signals_received += 1

    @abstractmethod
    async def generate_signals(
        self,
        df: "pd.DataFrame",  # DataFrame with columns: timestamp, open, high, low, close, volume
        symbol: str,  # Symbol for this candle (no longer in df)
        current_positions: dict[str, Position],  # dict[str, Position] or dict[str, dict] for backward compatibility
        risk_manager: "RiskManager"
    ) -> list[Signal]:
        """
        Generate trade signals based on market data.

        Args:
            df: DataFrame with OHLCV data (loaded from CSV)
            symbol: Symbol for this candle (passed explicitly, not from df)
            current_positions: Current open positions (dict[str, Position] or dict[str, dict])
            risk_manager: Risk manager for position sizing

        Returns:
            List of trade signals to execute
        """
        if self.is_in_warmup():
            return []
        pass

    @abstractmethod
    def get_name(self) -> str:
        """Get the name of the strategy."""
        pass


def execute_signal(
    signal: Signal,
    fill_price: float,
    fee_rate: float = 0.001,
    leverage: float = 1.0,
    initial_balance: float = 10000.0
) -> tuple[Position, float, dict]:
    """Execute a trade signal. Returns (position, new_balance, trade_record)."""
    symbol = signal.symbol
    side = signal.side
    size = signal.size
    confidence = signal.confidence

    if side.lower() == 'long':
        cost = fill_price * size
        fee = cost * fee_rate
        new_balance = initial_balance - (cost + fee)
    else:
        margin = (fill_price * size) / leverage
        fee = margin * fee_rate
        new_balance = initial_balance - (margin + fee)

    position = Position(
        symbol=symbol,
        side='long' if side.lower() == 'long' else 'short',
        size=size,
        entry_price=fill_price
    )

    # Set current_price to entry price so trailing stop activation works correctly
    position.update_price(fill_price)

    # Set SL/TP if provided in signal
    if hasattr(signal, 'stop_loss') and signal.stop_loss:
        position.set_stop_loss(signal.stop_loss)
    if hasattr(signal, 'take_profit') and signal.take_profit:
        position.set_take_profit(signal.take_profit)

    trade = {
        'timestamp': signal.timestamp,
        'symbol': symbol,
        'side': side,
        'size': size,
        'entry_price': fill_price,
        'exit_price': None,
        'pnl': 0.0,
        'realized_pnl': 0.0,
        'unrealized_pnl': 0.0,
        'confidence': confidence
    }

    return position, new_balance, trade


def compute_return_pct(
    side: str,
    entry_price: float,
    exit_price: float,
    *,
    as_percentage: bool = False,
) -> float:
    """Side-aware price return. Decimal by default; multiply by 100 when as_percentage=True."""
    if not entry_price:
        return 0.0
    side_norm = str(side).lower()
    if side_norm in ("short", "sell"):
        raw = (entry_price - exit_price) / entry_price
    else:
        raw = (exit_price - entry_price) / entry_price
    return raw * 100 if as_percentage else raw


def exit_position(
    position: Position,
    trade: dict,
    exit_price: float,
    fee_rate: float = 0.001,
    current_balance: float = 10000.0,
    exit_timestamp: Optional[pd.Timestamp] = None
) -> tuple[float, dict]:
    """Exit a position. Returns (new_balance, updated_trade)."""
    from trading_bot.fee_math import compute_short_trade_fees, compute_trade_fees

    entry_px = float(trade['entry_price'])
    qty = float(trade['size'])
    if position.side == 'long':
        gross, fees, net = compute_trade_fees(
            entry_price=entry_px,
            exit_price=exit_price,
            size=qty,
            fee_rate=fee_rate,
        )
    else:
        gross, fees, net = compute_short_trade_fees(
            entry_price=entry_px,
            exit_price=exit_price,
            size=qty,
            fee_rate=fee_rate,
        )

    trade['exit_price'] = exit_price
    trade['exit_timestamp'] = exit_timestamp
    trade['gross_pnl'] = gross
    trade['fees_paid'] = fees
    trade['pnl'] = net
    trade['realized_pnl'] = net
    trade['net_pnl'] = net
    trade['unrealized_pnl'] = 0.0
    trade['fee_rate'] = fee_rate

    new_balance = current_balance + gross - fees

    return new_balance, trade
