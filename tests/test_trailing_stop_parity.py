"""Trailing stop unit parity: harness and native paths must agree on activation thresholds."""

from __future__ import annotations

from trading_bot.execution_helpers import (
    check_exit_conditions_for_position,
    get_trailing_stop_params,
    resolve_trailing_stop_exit_pcts,
)
from trading_bot.live_execution_adapter import trailing_params_for_regime
from trading_bot.models import Position


class _MinimalConfig:
    TRAILING_STOP_ACTIVATION_THRESHOLD_PCT = 0.01
    TRAILING_STOP_TRAIL_DISTANCE_PCT = 0.02
    TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT = 0.05


def test_resolve_trailing_stop_exit_pcts_matches_yaml_decimals():
    cfg = _MinimalConfig()
    pcts = resolve_trailing_stop_exit_pcts(cfg)
    assert pcts["activation_pct"] == 1.0
    assert pcts["trail_distance_pct"] == 2.0
    assert pcts["max_trail_distance_pct"] == 5.0


def test_trailing_params_for_regime_matches_resolve_helper():
    cfg = _MinimalConfig()
    native = trailing_params_for_regime(cfg, {"regime": "bear_trend"})
    resolved = resolve_trailing_stop_exit_pcts(cfg, {"regime": "bear_trend"})
    assert native == resolved


def test_harness_style_decimals_would_activate_at_wrong_threshold():
    """Regression: raw config decimals passed as activation_pct activate at 0.01%."""
    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=100.0)
    pos.update_price(100.02)  # +0.02% — below 1% activation

    check_exit_conditions_for_position(
        position=pos,
        trade={"entry_price": 100.0, "entry_timestamp": "2026-01-01T00:00:00+00:00"},
        signal_price=100.02,
        regime={"regime": "bear_trend"},
        use_regime_adaptation=True,
        check_protective_stops_per_candle=True,
        trailing_stop_trail_distance_pct=0.05,
        trailing_stop_activation_pct=0.01,
        trailing_stop_enabled=True,  # Wave 1: must opt in; default is False
        exit_on_opposite_signal=False,
    )
    assert pos.trailing_stop_active is True


def test_percentage_activation_requires_one_percent_move():
    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=100.0)
    pos.update_price(100.5)  # +0.5% — still below 1%

    check_exit_conditions_for_position(
        position=pos,
        trade={"entry_price": 100.0, "entry_timestamp": "2026-01-01T00:00:00+00:00"},
        signal_price=100.5,
        regime={"regime": "bear_trend"},
        use_regime_adaptation=True,
        check_protective_stops_per_candle=True,
        trailing_stop_trail_distance_pct=2.0,
        trailing_stop_activation_pct=1.0,
        trailing_stop_max_trail_distance_pct=5.0,
        trailing_stop_enabled=True,
        exit_on_opposite_signal=False,
    )
    assert pos.trailing_stop_active is False

    pos.update_price(101.0)  # +1%
    check_exit_conditions_for_position(
        position=pos,
        trade={"entry_price": 100.0, "entry_timestamp": "2026-01-01T00:00:00+00:00"},
        signal_price=101.0,
        regime={"regime": "bear_trend"},
        use_regime_adaptation=True,
        check_protective_stops_per_candle=True,
        trailing_stop_trail_distance_pct=2.0,
        trailing_stop_activation_pct=1.0,
        trailing_stop_max_trail_distance_pct=5.0,
        trailing_stop_enabled=True,
        exit_on_opposite_signal=False,
    )
    assert pos.trailing_stop_active is True


def test_default_trailing_disabled_does_not_activate():
    """Wave 1: missing trailing_stop_enabled must not arm trailing."""
    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=100.0)
    pos.update_price(105.0)
    check_exit_conditions_for_position(
        position=pos,
        trade={"entry_price": 100.0, "entry_timestamp": "2026-01-01T00:00:00+00:00"},
        signal_price=105.0,
        regime={"regime": "bear_trend"},
        use_regime_adaptation=True,
        check_protective_stops_per_candle=True,
        trailing_stop_trail_distance_pct=2.0,
        trailing_stop_activation_pct=1.0,
        trailing_stop_max_trail_distance_pct=5.0,
        exit_on_opposite_signal=False,
    )
    assert pos.trailing_stop_active is False


def test_get_trailing_stop_params_converts_decimals_to_percentages():
    act, trail = get_trailing_stop_params(
        {"regime": "bear_trend"},
        activation_distance_pct=0.01,
        trail_distance_pct=0.02,
    )
    assert act == 1.0
    assert trail == 2.0