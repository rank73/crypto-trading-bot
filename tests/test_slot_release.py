"""Slot release policy — fee-positive cap freeing."""

from __future__ import annotations

import pandas as pd

from trading_bot.fee_math import technical_win_pct
from trading_bot.models import Position
from trading_bot.slot_release import (
    _resolve_regime_preserve_floor,
    is_release_eligible,
    select_slot_release_candidate,
    slot_release_thresholds,
)


def _long(
    entry: float,
    mark: float,
    entry_ts: str,
    pid: str = "BTC/USDT:1",
    *,
    regime: str = "bear_chop",
) -> dict:
    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=entry)
    pos.update_price(mark)
    return {
        "id": pid,
        "position": pos,
        "trade": {
            "side": "long",
            "entry_timestamp": entry_ts,
            "regime": {"regime": regime},
        },
    }


def test_technical_win_spot_regular_fee():
    # 0.1% per leg → 0.2% RT → 0.4% technical win at 2x
    assert technical_win_pct(0.001) == 0.4


def test_technical_win_bnb_discount_fee():
    assert technical_win_pct(0.00075) == 0.3


def test_release_eligible_between_technical_and_preserve():
    rules = {
        "enabled": True,
        "preserve_return_pct": 0.01,
        "min_age_hours": 1,
    }
    # +0.5% — above 0.4% tech win, below 1% preserve
    entry = _long(63000, 63315, "2026-07-04T10:00:00+00:00")
    ok, reason = is_release_eligible(
        entry,
        rules=rules,
        fee_rate=0.001,
        signal_ts=pd.Timestamp("2026-07-07T14:45:00+00:00"),
    )
    assert ok is True
    assert reason == "eligible"


def test_preserve_winner_not_eligible():
    rules = {"enabled": True, "preserve_return_pct": 0.01, "min_age_hours": 1}
    entry = _long(63000, 63700, "2026-07-04T10:00:00+00:00")  # +1.1%
    ok, reason = is_release_eligible(
        entry,
        rules=rules,
        fee_rate=0.001,
        signal_ts=pd.Timestamp("2026-07-07T14:45:00+00:00"),
    )
    assert ok is False
    assert reason == "preserve_winner"


def test_regime_preserve_floor_blocks_lvr_release_below_4pct():
    rules = {
        "enabled": True,
        "preserve_return_pct": 0.006,
        "min_age_hours": 1,
    }
    guards_cfg = {
        "regimes": {
            "low_vol_ranging": {"slot_release": {"preserve_return_pct": 0.04}},
        }
    }
    # +2% — below LVR climb floor (4%); must not be slot-released while climbing
    entry = _long(63000, 64260, "2026-07-04T10:00:00+00:00", regime="low_vol_ranging")
    ok, reason = is_release_eligible(
        entry,
        rules=rules,
        fee_rate=0.001,
        signal_ts=pd.Timestamp("2026-07-07T14:45:00+00:00"),
        guards_cfg=guards_cfg,
    )
    assert ok is False
    assert reason == "below_regime_preserve_floor"


def test_regime_slot_release_disabled_blocks_release():
    rules = {
        "enabled": True,
        "preserve_return_pct": 0.006,
        "min_age_hours": 1,
    }
    guards_cfg = {
        "regimes": {
            "low_vol_ranging": {"slot_release": {"enabled": False}},
        }
    }
    entry = _long(63000, 63315, "2026-07-04T10:00:00+00:00", regime="low_vol_ranging")
    ok, reason = is_release_eligible(
        entry,
        rules=rules,
        fee_rate=0.001,
        signal_ts=pd.Timestamp("2026-07-07T14:45:00+00:00"),
        guards_cfg=guards_cfg,
    )
    assert ok is False
    assert reason == "regime_slot_release_disabled"


def test_regime_preserve_floor_by_regime_map():
    rules = {
        "preserve_return_pct": 0.006,
        "preserve_return_pct_by_regime": {"low_vol_ranging": 0.04},
    }
    assert _resolve_regime_preserve_floor(
        rules, regime_key="low_vol_ranging"
    ) == 0.04
    assert _resolve_regime_preserve_floor(rules, regime_key="bear_chop") is None


def test_select_oldest_eligible_candidate():
    rules = {"enabled": True, "preserve_return_pct": 0.01, "min_age_hours": 1}
    opens = [
        _long(63150, 63500, "2026-07-04T22:45:00+00:00", "BTC/USDT:1"),
        _long(63984, 64200, "2026-07-07T00:00:00+00:00", "BTC/USDT:3"),
    ]
    pick = select_slot_release_candidate(
        opens,
        symbol="BTC/USDT",
        side_key="LONG",
        rules=rules,
        fee_rate=0.001,
        signal_ts=pd.Timestamp("2026-07-07T14:45:00+00:00"),
    )
    assert pick is not None
    assert pick["id"] == "BTC/USDT:1"

def test_victim_must_be_above_break_even():
    """At fee 0.1%/leg, BE≈0.2%; +0.15% is not eligible."""
    rules = {
        "enabled": True,
        "victim_min_return": "break_even",
        "preserve_return_pct": 0.012,
        "min_age_hours": 1,
    }
    # +0.15%
    entry = _long(63000, 63094.5, "2026-07-04T10:00:00+00:00")
    ok, reason = is_release_eligible(
        entry,
        rules=rules,
        fee_rate=0.001,
        signal_ts=pd.Timestamp("2026-07-07T14:45:00+00:00"),
    )
    assert ok is False
    assert reason == "below_break_even"


def test_victim_above_break_even_eligible():
    rules = {
        "enabled": True,
        "victim_min_return": "break_even",
        "preserve_return_pct": 0.012,
        "min_age_hours": 1,
    }
    # +0.5% > 0.2% BE, < 1.2% preserve
    entry = _long(63000, 63315, "2026-07-04T10:00:00+00:00")
    ok, reason = is_release_eligible(
        entry,
        rules=rules,
        fee_rate=0.001,
        signal_ts=pd.Timestamp("2026-07-07T14:45:00+00:00"),
    )
    assert ok is True


def test_attempt_slot_release_requires_exceptional_incoming():
    from trading_bot.models import Signal
    from trading_bot.slot_release import attempt_slot_release_for_signal
    from types import SimpleNamespace

    opens = [_long(63000, 63315, "2026-07-04T10:00:00+00:00", "BTC/USDT:1")]
    cfg = SimpleNamespace(
        FEE_RATE=0.001,
        LIVE_ENTRY_GUARDS={
            "enabled": True,
            "global": {
                "slot_release": {
                    "enabled": True,
                    "require_exceptional_incoming": True,
                    "min_confidence": 0.80,
                    "max_stoch_k": 100,
                    "require_stoch_k": False,
                    "min_spacing_minutes": 0,
                    "victim_min_return": "break_even",
                    "preserve_return_pct": 0.012,
                    "min_age_hours": 1,
                    "rotate_only_when_cap_blocked": True,
                }
            },
            "regimes": {},
        },
        K_PERIOD=10,
        D_PERIOD=3,
    )
    weak = Signal("BTC/USDT", "long", 0.01, 64000.0, confidence=0.5)
    assert attempt_slot_release_for_signal(
        weak,
        config=cfg,
        opens=opens,
        side_key="LONG",
        signal_ts=pd.Timestamp("2026-07-07T14:45:00+00:00"),
        market_window=None,
    ) is False
    strong = Signal("BTC/USDT", "long", 0.01, 64000.0, confidence=0.85)
    # Without stoch required, conf alone can pass exceptional
    ok = attempt_slot_release_for_signal(
        strong,
        config=cfg,
        opens=opens,
        side_key="LONG",
        signal_ts=pd.Timestamp("2026-07-07T14:45:00+00:00"),
        market_window=None,
    )
    assert ok is True
    assert strong.slot_release_position_id == "BTC/USDT:1"
