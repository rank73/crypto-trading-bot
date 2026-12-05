"""Round-trip fee and break-even helpers for live and backtest accounting."""

from __future__ import annotations

from typing import Optional, Tuple


def round_trip_fee_pct(
    fee_rate: float,
    *,
    entry_price: float = 1.0,
    exit_price: Optional[float] = None,
) -> float:
    """
    Minimum price move (decimal, not %) to break even after entry + exit fees.

    With symmetric fee_rate on entry and exit notional:
      break_even ≈ 2 * fee_rate when entry ≈ exit.
    When exit_price is supplied, uses exact notional-weighted fees.
    """
    rate = max(0.0, float(fee_rate))
    entry = max(0.0, float(entry_price))
    if entry <= 0:
        return 2.0 * rate
    exit_px = float(exit_price) if exit_price is not None else entry
    exit_px = max(0.0, exit_px)
    # Long: (exit - entry) / entry * size = entry*rate*size + exit*rate*size
    return (entry + exit_px) * rate / entry


def technical_win_pct(
    fee_rate: float,
    *,
    multiplier: float = 2.0,
    entry_price: float = 1.0,
) -> float:
    """
    Minimum gross price move (%) to count as a fee-positive 'technical win'.

    Default multiplier=2 means net profit equals total fees paid (exchange
    and trader each keep the same dollar amount on the round trip).
    """
    return round_trip_fee_pct_display(fee_rate, entry_price=entry_price) * float(multiplier)


def round_trip_fee_pct_display(
    fee_rate: float,
    *,
    entry_price: float = 1.0,
    exit_price: Optional[float] = None,
) -> float:
    """Break-even move as a percentage (e.g. 0.02 for 0.02%)."""
    return round_trip_fee_pct(fee_rate, entry_price=entry_price, exit_price=exit_price) * 100.0


def compute_trade_fees(
    *,
    entry_price: float,
    exit_price: float,
    size: float,
    fee_rate: float,
) -> Tuple[float, float, float]:
    """
    Return (gross_pnl, fees_paid, net_pnl) for a closed leg.

    gross_pnl is price PnL before fees; net_pnl = gross_pnl - fees_paid.
    """
    entry_px = float(entry_price)
    exit_px = float(exit_price)
    qty = float(size)
    rate = max(0.0, float(fee_rate))
    gross = (exit_px - entry_px) * qty
    fees = entry_px * qty * rate + exit_px * qty * rate
    return gross, fees, gross - fees


def compute_short_trade_fees(
    *,
    entry_price: float,
    exit_price: float,
    size: float,
    fee_rate: float,
) -> Tuple[float, float, float]:
    """Short-side variant of compute_trade_fees."""
    entry_px = float(entry_price)
    exit_px = float(exit_price)
    qty = float(size)
    rate = max(0.0, float(fee_rate))
    gross = (entry_px - exit_px) * qty
    fees = entry_px * qty * rate + exit_px * qty * rate
    return gross, fees, gross - fees