"""Fee break-even math."""

from __future__ import annotations

import pytest

from trading_bot.fee_math import (
    compute_trade_fees,
    round_trip_fee_pct,
    round_trip_fee_pct_display,
)


def test_break_even_symmetric_fee():
    # 0.01% per leg → ~0.02% round trip
    assert round_trip_fee_pct(0.0001) == 0.0002
    assert round_trip_fee_pct_display(0.0001) == 0.02


def test_break_even_champion_default_fee():
    # 0.1% per leg → 0.2% round trip
    assert round_trip_fee_pct_display(0.001) == 0.2


def test_compute_trade_fees_long():
    gross, fees, net = compute_trade_fees(
        entry_price=100.0,
        exit_price=100.2,
        size=1.0,
        fee_rate=0.0001,
    )
    assert gross == pytest.approx(0.2)
    assert fees == pytest.approx(0.02002)
    assert net == gross - fees