"""Slot release passes entry guards when cap-full but leg is eligible."""

from __future__ import annotations

import pandas as pd

from trading_bot.live_signal_filters import apply_live_regime_entry_guards
from trading_bot.models import Position, Signal


def _cfg(*, slot_release: bool = True) -> object:
    """Cap-4 book with all legs counting (no stale_rotation) — mirrors Jul 7 live block."""
    return type(
        "Cfg",
        (),
        {
            "FEE_RATE": 0.001,
            "LIVE_ENTRY_GUARDS": {
                "enabled": True,
                "global": {
                    "max_same_side_symbol": 4,
                    "slot_release": {
                        "enabled": slot_release,
                        "fee_multiplier": 2.0,
                        "preserve_return_pct": 0.01,
                        "min_age_hours": 1,
                        "rotate_only_when_cap_blocked": True,
                    },
                },
                "regimes": {
                    "bear_trend": {
                        "max_open_in_regime": 4,
                        "max_same_side_in_regime": 4,
                    },
                },
            },
        },
    )()


def _long_open(entry: float, mark: float, entry_ts: str, pid: str) -> dict:
    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=entry)
    pos.update_price(mark)
    return {
        "id": pid,
        "position": pos,
        "trade": {
            "symbol": "BTC/USDT",
            "side": "long",
            "entry_timestamp": entry_ts,
            "regime": {"regime": "bear_chop"},
        },
    }


def test_cap_block_slot_release_attaches_position_id():
    # All four legs fee-positive and counting toward cap (0.4–0.6% unrealized).
    opens = [
        _long_open(63150, 63500, "2026-07-04T22:45:00+00:00", "BTC/USDT:1"),
        _long_open(63087, 63500, "2026-07-04T23:00:00+00:00", "BTC/USDT:2"),
        _long_open(63984, 64300, "2026-07-07T00:00:00+00:00", "BTC/USDT:3"),
        _long_open(63956, 64300, "2026-07-07T00:15:00+00:00", "BTC/USDT:4"),
    ]
    sig = Signal(
        symbol="BTC/USDT",
        side="long",
        size=0.01,
        price=63500.0,
        confidence=0.8,
        strategy_name="Weighted_Vote(long=1.0)",
        timestamp=pd.Timestamp("2026-07-07T14:45:00+00:00"),
    )
    kept = apply_live_regime_entry_guards(
        [sig],
        _cfg(slot_release=True),
        regime_info={"regime": "bear_trend"},
        open_positions=opens,
    )
    assert len(kept) == 1
    assert kept[0].slot_release_position_id == "BTC/USDT:1"


def test_total_cap_block_slot_release_attaches_position_id():
    opens = [
        _long_open(63150, 63500, "2026-07-04T22:45:00+00:00", "BTC/USDT:1"),
        _long_open(63087, 63500, "2026-07-04T23:00:00+00:00", "BTC/USDT:2"),
        _long_open(63984, 64300, "2026-07-07T00:00:00+00:00", "BTC/USDT:3"),
        _long_open(63956, 64300, "2026-07-07T00:15:00+00:00", "BTC/USDT:4"),
    ]
    cfg = type(
        "Cfg",
        (),
        {
            "FEE_RATE": 0.001,
            "LIVE_ENTRY_GUARDS": {
                "enabled": True,
                "global": {
                    "max_same_side_symbol": 8,
                    "max_same_side_total": 4,
                    "slot_release": {
                        "enabled": True,
                        "fee_multiplier": 2.0,
                        "preserve_return_pct": 0.01,
                        "min_age_hours": 1,
                        "rotate_only_when_cap_blocked": True,
                    },
                },
                "regimes": {"bear_trend": {}},
            },
        },
    )()
    sig = Signal(
        symbol="BTC/USDT",
        side="long",
        size=0.01,
        price=63500.0,
        confidence=0.8,
        strategy_name="Weighted_Vote(long=1.0)",
        timestamp=pd.Timestamp("2026-07-07T14:45:00+00:00"),
    )
    kept = apply_live_regime_entry_guards(
        [sig],
        cfg,
        regime_info={"regime": "bear_trend"},
        open_positions=opens,
    )
    assert len(kept) == 1
    assert kept[0].slot_release_position_id == "BTC/USDT:1"


def test_cap_block_without_slot_release_still_rejects():
    opens = [
        _long_open(63150, 63500, "2026-07-04T22:45:00+00:00", "BTC/USDT:1"),
        _long_open(63087, 63500, "2026-07-04T23:00:00+00:00", "BTC/USDT:2"),
        _long_open(63984, 64300, "2026-07-07T00:00:00+00:00", "BTC/USDT:3"),
        _long_open(63956, 64300, "2026-07-07T00:15:00+00:00", "BTC/USDT:4"),
    ]
    sig = Signal(
        symbol="BTC/USDT",
        side="long",
        size=0.01,
        price=63500.0,
        confidence=0.8,
        strategy_name="Weighted_Vote(long=1.0)",
        timestamp=pd.Timestamp("2026-07-07T14:45:00+00:00"),
    )
    kept = apply_live_regime_entry_guards(
        [sig],
        _cfg(slot_release=False),
        regime_info={"regime": "bear_trend"},
        open_positions=opens,
    )
    assert kept == []