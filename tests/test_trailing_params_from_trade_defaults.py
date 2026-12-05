"""Wave 1 PR1: trailing_params_from_trade never defaults enabled=True."""

from trading_bot.execution_helpers import (
    ensure_trade_exit_freeze,
    trailing_params_from_trade,
)
from trading_bot.models import Position


class _CfgTrailOff:
    TRAILING_STOP_ENABLED = False
    TRAILING_STOP_ACTIVATION_THRESHOLD_PCT = 0.01
    TRAILING_STOP_TRAIL_DISTANCE_PCT = 0.02
    TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT = 0.05
    TRAILING_STOP_USE_REGIME_ADJUSTMENTS = False
    TRAILING_STOP_FREEZE_AT_ENTRY = True


class _CfgTrailOn:
    TRAILING_STOP_ENABLED = True
    TRAILING_STOP_ACTIVATION_THRESHOLD_PCT = 0.01
    TRAILING_STOP_TRAIL_DISTANCE_PCT = 0.02
    TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT = 0.05
    TRAILING_STOP_USE_REGIME_ADJUSTMENTS = False
    TRAILING_STOP_FREEZE_AT_ENTRY = True


def test_missing_freeze_defaults_disabled():
    p = trailing_params_from_trade(
        {},
        fallback_activation_pct=1.0,
        fallback_trail_distance_pct=2.0,
        fallback_max_trail_distance_pct=5.0,
        fallback_enabled=False,
    )
    assert p.enabled is False


def test_partial_freeze_inherits_global_false():
    p = trailing_params_from_trade(
        {"trailing_params": {"activation_pct": 1.0, "trail_distance_pct": 2.0}},
        fallback_activation_pct=1.0,
        fallback_trail_distance_pct=2.0,
        fallback_max_trail_distance_pct=5.0,
        fallback_enabled=False,
    )
    assert p.enabled is False


def test_explicit_enabled_true_honored():
    p = trailing_params_from_trade(
        {
            "trailing_params": {
                "enabled": True,
                "activation_pct": 1.0,
                "trail_distance_pct": 2.0,
                "max_trail_distance_pct": 5.0,
            }
        },
        fallback_activation_pct=1.0,
        fallback_trail_distance_pct=2.0,
        fallback_max_trail_distance_pct=5.0,
        fallback_enabled=False,
    )
    assert p.enabled is True


def test_config_global_false_when_no_freeze():
    p = trailing_params_from_trade(
        {},
        fallback_activation_pct=1.0,
        fallback_trail_distance_pct=2.0,
        fallback_max_trail_distance_pct=5.0,
        config=_CfgTrailOff(),
    )
    assert p.enabled is False


def test_ensure_trade_exit_freeze_writes_disabled_params():
    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=100.0)
    pos.set_stop_loss(95.0)
    pos.set_take_profit(110.0)
    trade = ensure_trade_exit_freeze({}, pos, _CfgTrailOff())
    assert trade["stop_loss"] == 95.0
    assert trade["take_profit"] == 110.0
    assert isinstance(trade.get("trailing_params"), dict)
    assert trade["trailing_params"]["enabled"] is False
    assert pos.trailing_stop_active is False


def test_ensure_trade_exit_freeze_respects_global_on():
    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=100.0)
    trade = ensure_trade_exit_freeze({}, pos, _CfgTrailOn())
    assert trade["trailing_params"]["enabled"] is True
