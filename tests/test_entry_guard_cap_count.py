"""Stale-loser cap exemption keeps winners blocking."""

from __future__ import annotations

from trading_bot.entry_guard_cap_count import (
    count_same_side_symbol_toward_cap,
    counts_toward_entry_cap,
)
from trading_bot.models import Position


def _long(entry: float, mark: float) -> dict:
    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=entry)
    pos.update_price(mark)
    return {"position": pos, "trade": {"side": "long"}}


def test_loser_exempt_from_cap_when_rotation_enabled():
    rules = {"enabled": True, "preserve_winner_return_pct": 0.003, "exempt_losers": True}
    assert counts_toward_entry_cap(_long(64000, 63000), rotation_rules=rules) is False


def test_winner_still_counts_toward_cap():
    rules = {"enabled": True, "preserve_winner_return_pct": 0.003, "exempt_losers": True}
    assert counts_toward_entry_cap(_long(63000, 63200), rotation_rules=rules) is True


def test_count_same_side_symbol_mixed_book():
    rules = {"enabled": True, "preserve_winner_return_pct": 0.003, "exempt_losers": True}
    opens = [
        _long(63150, 63500),
        _long(63087, 63500),
        _long(63984, 63000),
        _long(63956, 63000),
    ]
    assert count_same_side_symbol_toward_cap(
        opens, symbol="BTC/USDT", side_key="LONG", rotation_rules=rules
    ) == 2