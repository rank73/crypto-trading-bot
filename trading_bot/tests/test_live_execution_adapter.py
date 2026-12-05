"""Tests for live execution adapter (regime SL/TP parity)."""

from trading_bot.config import Config
from trading_bot.live_execution_adapter import (
    apply_regime_sl_tp_to_signal,
    resolve_account_balance,
    signal_to_helper_dict,
)
from trading_bot.models import Signal
from trading_bot.risk_manager import RiskManager


def test_apply_regime_sl_tp_long_defaults():
    config = Config(config_path="config.yaml")
    signal = Signal(
        symbol="BTC/USDT",
        side="long",
        size=0.01,
        price=100000.0,
        confidence=0.8,
        strategy_name="stochastic",
    )
    regime_info = {"regime": "low_vol_ranging", "hmm_label": 3}
    meta = apply_regime_sl_tp_to_signal(signal, config, regime_info=regime_info)

    assert meta["sl_tp_applied"] is True
    assert signal.stop_loss is not None
    assert signal.take_profit is not None
    assert signal.stop_loss < signal.price
    assert signal.take_profit > signal.price


def test_apply_regime_sl_tp_short():
    config = Config(config_path="config.yaml")
    signal = Signal(
        symbol="BTC/USDT",
        side="short",
        size=0.01,
        price=50000.0,
        confidence=0.8,
        strategy_name="stochastic",
    )
    regime_info = {"regime": "bear_trend", "hmm_label": 1}
    apply_regime_sl_tp_to_signal(signal, config, regime_info=regime_info)

    assert signal.stop_loss > signal.price
    assert signal.take_profit < signal.price


def test_signal_to_helper_dict_includes_regime():
    signal = Signal(
        symbol="ETH/USDT",
        side="long",
        size=0.1,
        price=3000.0,
        confidence=0.7,
        strategy_name="Weighted_Vote",
    )
    helper = signal_to_helper_dict(signal, {"regime": "bear_chop", "hmm_label": 0})
    assert helper["side"] == "LONG"
    assert helper["layer_regime"] == "bear_chop"


def test_resolve_account_balance():
    config = Config(config_path="config.yaml")
    rm = RiskManager(balance=12345.0)
    assert resolve_account_balance(config, rm) == 12345.0