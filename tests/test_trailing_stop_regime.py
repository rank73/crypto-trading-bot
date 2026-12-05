"""Regime-aware trailing stop resolver and freeze-at-entry tests."""

from __future__ import annotations

from trading_bot.execution_helpers import (
    TrailingStopParams,
    check_exit_conditions_for_position,
    freeze_trailing_params_on_trade,
    resolve_trailing_stop_params,
    trailing_params_from_trade,
)
from trading_bot.models import Position


class _TrailConfig:
    TRAILING_STOP_ACTIVATION_THRESHOLD_PCT = 0.01
    TRAILING_STOP_TRAIL_DISTANCE_PCT = 0.02
    TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT = 0.05
    TRAILING_STOP_USE_REGIME_ADJUSTMENTS = False
    TRAILING_STOP_FREEZE_AT_ENTRY = True
    TRAILING_STOP_REGIME_ADJUSTMENTS = {}


class _GlobalOffConfig(_TrailConfig):
    TRAILING_STOP_ENABLED = False


class _RegimeTrailConfig(_TrailConfig):
    TRAILING_STOP_USE_REGIME_ADJUSTMENTS = True
    TRAILING_STOP_REGIME_ADJUSTMENTS = {
        "bear_chop": {
            "enabled": True,
            "activation_threshold_pct": 0.015,
            "trail_distance_pct": 0.0125,
            "max_trail_distance_pct": 0.025,
        },
        "bear_trend": {
            "enabled": False,
            "activation_threshold_pct": 0.025,
            "trail_distance_pct": 0.015,
            "max_trail_distance_pct": 0.03,
        },
        "low_vol_ranging": {
            "enabled": True,
            "activation_threshold_pct": 0.035,
            "trail_distance_pct": 0.03,
            "max_trail_distance_pct": 0.06,
        },
        "default": {
            "enabled": True,
            "activation_threshold_pct": 0.01,
            "trail_distance_pct": 0.02,
            "max_trail_distance_pct": 0.05,
        },
    }


def test_resolve_global_defaults_when_regime_adjustments_off():
    params = resolve_trailing_stop_params(_TrailConfig(), {"regime": "bear_trend"})
    assert params == TrailingStopParams(True, 1.0, 2.0, 5.0)


def test_resolve_global_disabled_when_top_level_enabled_false():
    params = resolve_trailing_stop_params(_GlobalOffConfig(), {"regime": "bear_trend"})
    assert params.enabled is False
    assert params.activation_pct == 1.0


def test_resolve_bear_trend_disabled_when_regime_adjustments_on():
    params = resolve_trailing_stop_params(
        _RegimeTrailConfig(), {"regime": "bear_trend"}
    )
    assert params.enabled is False
    assert params.activation_pct == 2.5
    assert params.trail_distance_pct == 1.5
    assert params.max_trail_distance_pct == 3.0


def test_resolve_legacy_high_strong_trend_alias_maps_to_bear_trend():
    cfg = _RegimeTrailConfig()
    cfg.TRAILING_STOP_REGIME_ADJUSTMENTS = {
        "high_strong_trend": {
            "enabled": False,
            "activation_threshold_pct": 0.025,
            "trail_distance_pct": 0.015,
            "max_trail_distance_pct": 0.03,
        }
    }
    params = resolve_trailing_stop_params(cfg, {"regime": "bear_trend"})
    assert params.enabled is False


def test_freeze_trailing_params_on_trade():
    trade = {"entry_price": 100.0, "regime": {"regime": "bear_trend"}}
    freeze_trailing_params_on_trade(trade, _RegimeTrailConfig())
    assert trade["trailing_params"]["enabled"] is False
    assert trade["trailing_params"]["activation_pct"] == 2.5


def test_frozen_params_prevent_trailing_activation_when_disabled():
    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=100.0)
    trade = {
        "entry_price": 100.0,
        "entry_timestamp": "2026-01-01T00:00:00+00:00",
        "trailing_params": {
            "enabled": False,
            "activation_pct": 1.0,
            "trail_distance_pct": 2.0,
            "max_trail_distance_pct": 5.0,
        },
    }
    pos.update_price(102.0)
    check_exit_conditions_for_position(
        position=pos,
        trade=trade,
        signal_price=102.0,
        regime={"regime": "bear_trend"},
        use_regime_adaptation=True,
        check_protective_stops_per_candle=True,
        trailing_stop_trail_distance_pct=2.0,
        trailing_stop_activation_pct=1.0,
        trailing_stop_max_trail_distance_pct=5.0,
        exit_on_opposite_signal=False,
    )
    assert pos.trailing_stop_active is False


def test_trailing_params_from_trade_uses_frozen_over_fallback():
    trade = {
        "trailing_params": {
            "enabled": True,
            "activation_pct": 3.5,
            "trail_distance_pct": 3.0,
            "max_trail_distance_pct": 6.0,
        }
    }
    params = trailing_params_from_trade(
        trade,
        fallback_activation_pct=1.0,
        fallback_trail_distance_pct=2.0,
        fallback_max_trail_distance_pct=5.0,
    )
    assert params.activation_pct == 3.5
    assert params.max_trail_distance_pct == 6.0