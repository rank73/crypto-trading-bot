"""Structure TP: extended_only (loose) + legacy hybrid."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import pytest

from trading_bot.structure_tp import (
    apply_structure_tp_hybrid,
    apply_structure_tp_to_prices,
    prior_nday_max_close_from_ohlcv,
    structure_tp_cfg,
)


def test_cfg_extended_only_default_mode():
    cfg = structure_tp_cfg(
        {
            "structure_tp": {"enabled": True, "lookback_days": 30},
            "exit_strategy": {"min_take_profit_pct": 0.02},
        }
    )
    assert cfg.mode == "extended_only"
    assert cfg.headroom_pct == pytest.approx(0.04)


def test_in_range_entry_full_even_if_geo_above_structure():
    """:32-class — entry below max close, 4% TP may sit above max close → FULL."""
    res = apply_structure_tp_hybrid(
        side="long",
        entry_price=64289.13,
        geo_take_profit=66860.69,
        structure_max_close=65224.8,
        min_room_pct=0.02,
        mode="extended_only",
        headroom_pct=0.04,
    )
    assert res.action == "full"
    assert res.take_profit == pytest.approx(66860.69)
    assert res.reason == "tp_structure_in_range_full"


def test_extended_entry_moon_tp_blocked():
    """:35-class — entry above max close, geo TP far above headroom ceiling → BLOCK."""
    res = apply_structure_tp_hybrid(
        side="long",
        entry_price=66363.57,
        geo_take_profit=69018.11,
        structure_max_close=65224.8,
        min_room_pct=0.02,
        mode="extended_only",
        headroom_pct=0.04,
    )
    assert res.action == "block"
    assert res.reason in ("tp_structure_extended_block", "tp_structure_no_room")
    # ceiling = 65224.8 * 1.04 ≈ 67833
    assert res.ceiling_px == pytest.approx(65224.8 * 1.04)


def test_legacy_hybrid_still_clamps():
    res = apply_structure_tp_hybrid(
        side="long",
        entry_price=60000.0,
        geo_take_profit=62400.0,
        structure_max_close=61500.0,
        min_room_pct=0.02,
        mode="hybrid",
    )
    assert res.action == "clamp"
    assert res.take_profit == pytest.approx(61500.0)


def test_legacy_hybrid_block_below_entry():
    res = apply_structure_tp_hybrid(
        side="long",
        entry_price=66363.57,
        geo_take_profit=69018.11,
        structure_max_close=65224.8,
        min_room_pct=0.02,
        mode="hybrid",
    )
    assert res.action == "block"


def test_prior_nday_max_close_no_lookahead():
    rows = []
    start = pd.Timestamp("2026-06-01", tz="UTC")
    for d in range(40):
        day = start + pd.Timedelta(days=d)
        rows.append(
            {
                "timestamp": day + pd.Timedelta(hours=23, minutes=45),
                "open": 60000 + d * 10,
                "high": 60000 + d * 10 + 5,
                "low": 60000 + d * 10 - 5,
                "close": 60000.0 + d * 10,
                "volume": 1.0,
            }
        )
    df = pd.DataFrame(rows)
    asof = start + pd.Timedelta(days=39, hours=12)
    mx = prior_nday_max_close_from_ohlcv(df, lookback_days=30, asof=asof)
    assert mx == pytest.approx(60000.0 + 38 * 10)


def test_create_blocks_extended_only():
    from trading_bot.execution_helpers import create_new_position_from_signal

    class Cfg:
        POSITION_MAX_RISK_PCT = 0.05
        POSITION_MIN_RISK_PCT = 0.01
        POSITION_MIN_POSITION_VALUE_USDT = 20.0
        POSITION_KELLY_FRACTION = 0.25
        KELLY_POSITION_SIZING = {}
        RESEARCH_BEAR_CHOP_SLEEVE = {}
        STRUCTURE_TP = {
            "enabled": True,
            "lookback_days": 30,
            "mode": "extended_only",
            "headroom_pct": 0.04,
            "min_room_pct": 0.02,
        }
        EXIT_MIN_TAKE_PROFIT_PCT = 0.02

        def to_dict(self):
            return {
                "exit_strategy": {
                    "min_take_profit_pct": 0.02,
                    "long": {
                        "bear_trend": {"stop_loss_pct": 0.05, "take_profit_pct": 0.04}
                    },
                },
                "structure_tp": self.STRUCTURE_TP,
                "atr_exits": {"enabled": False},
            }

    df = pd.DataFrame(
        [
            {
                "timestamp": pd.Timestamp("2026-07-01", tz="UTC"),
                "open": 64000,
                "high": 64100,
                "low": 63900,
                "close": 64000,
                "volume": 1,
            }
        ]
    )
    signal = {
        "symbol": "BTC/USDT",
        "side": "LONG",
        "price": 66363.57,
        "size": 0.01,
        "confidence": 0.8,
        "timestamp": datetime(2026, 7, 21, 17, 30, tzinfo=timezone.utc),
        "regime": {"regime": "bear_trend"},
        "hmm_regime_label": 1,
        "strategy_name": "test",
        "structure_max_close": 65224.8,
    }
    pos, cap, trade, scaled = create_new_position_from_signal(
        signal=signal,
        capital=10000.0,
        fill_price=66363.57,
        commission=0.001,
        config=Cfg(),
        regime={"regime": "bear_trend"},
        use_regime_adaptation=True,
        atr_value=None,
        hmm_state_history=[],
        open_positions=[],
        df=df,
    )
    assert pos is None and trade is None and not scaled
    assert signal.get("structure_tp_block") is True


def test_create_in_range_keeps_full_geo_tp():
    from trading_bot.execution_helpers import create_new_position_from_signal

    class Cfg:
        POSITION_MAX_RISK_PCT = 0.05
        POSITION_MIN_RISK_PCT = 0.01
        POSITION_MIN_POSITION_VALUE_USDT = 20.0
        POSITION_KELLY_FRACTION = 0.25
        KELLY_POSITION_SIZING = {}
        RESEARCH_BEAR_CHOP_SLEEVE = {}
        STRUCTURE_TP = {
            "enabled": True,
            "lookback_days": 30,
            "mode": "extended_only",
            "headroom_pct": 0.04,
        }
        EXIT_MIN_TAKE_PROFIT_PCT = 0.02

        def to_dict(self):
            return {
                "exit_strategy": {
                    "min_take_profit_pct": 0.02,
                    "long": {
                        "bear_trend": {"stop_loss_pct": 0.05, "take_profit_pct": 0.04}
                    },
                    "default": {"stop_loss_pct": 0.05, "take_profit_pct": 0.04},
                },
                "structure_tp": self.STRUCTURE_TP,
                "atr_exits": {"enabled": False},
            }

    df = pd.DataFrame(
        [
            {
                "timestamp": pd.Timestamp("2026-07-01", tz="UTC"),
                "open": 60000,
                "high": 61000,
                "low": 59000,
                "close": 60500,
                "volume": 1,
            }
        ]
    )
    entry = 64289.13
    structure = 65224.8
    geo_tp = entry * 1.04
    signal = {
        "symbol": "BTC/USDT",
        "side": "LONG",
        "price": entry,
        "size": 0.01,
        "confidence": 0.9,
        "timestamp": datetime(2026, 7, 21, 12, 0, tzinfo=timezone.utc),
        "regime": {"regime": "bear_trend"},
        "hmm_regime_label": 1,
        "strategy_name": "test",
        "structure_max_close": structure,
    }
    pos, cap, trade, scaled = create_new_position_from_signal(
        signal=signal,
        capital=10000.0,
        fill_price=entry,
        commission=0.001,
        config=Cfg(),
        regime={"regime": "bear_trend"},
        use_regime_adaptation=True,
        atr_value=None,
        hmm_state_history=[],
        open_positions=[],
        df=df,
    )
    assert pos is not None and trade is not None
    assert float(pos.take_profit) == pytest.approx(geo_tp, rel=1e-6)
    assert float(trade["take_profit"]) == pytest.approx(geo_tp, rel=1e-6)
