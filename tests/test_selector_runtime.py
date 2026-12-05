"""Live regime selector runtime integration tests."""

from __future__ import annotations

from pathlib import Path

from trading_bot.config import Config
from trading_bot.selector_runtime import (
    apply_live_selector,
    filter_signals_for_selector,
    resolve_regime_name,
)
from trading_bot.strategy_factory import get_strategies_for_config
from trading_bot.strategy_manager import StrategyManager
from trading_bot.models import Signal
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "experiments/configs/paper_stoch_minimal_v1_testnet.yaml"
V0 = ROOT / "experiments/configs/paper_stoch_minimal_v0.yaml"


def test_resolve_regime_name_from_hmm_label():
    assert resolve_regime_name({"hmm_label": 0, "regime": "low_vol_ranging"}) == "bear_chop"
    assert resolve_regime_name({"hmm_label": 3}) == "low_vol_ranging"


def test_v1_selector_builds_stoch_rsi_ens_bundle():
    config = Config(str(V1))
    strategies = get_strategies_for_config(config, risk_manager=None)
    names = {s.get_name() for s in strategies}
    assert names == {"Stochastic", "RSI"}


def test_v0_stays_stoch_minimal():
    config = Config(str(V0))
    strategies = get_strategies_for_config(config, risk_manager=None)
    assert len(strategies) == 1
    assert strategies[0].get_name() == "Stochastic"


def test_apply_live_selector_sets_weights_and_enabled():
    config = Config(str(V1))
    strategies = get_strategies_for_config(config, risk_manager=None)
    manager = StrategyManager(strategies=strategies, watchlist=config.WATCHLIST)
    manager.config = config

    result = apply_live_selector(
        manager,
        {"hmm_label": 0, "regime": "bear_chop", "source": "hmm_live"},
    )

    assert result.applied is True
    assert result.regime == "bear_chop"
    assert "Stochastic" in result.enabled_strategies
    assert "RSI" in result.enabled_strategies
    assert manager._last_selector_config
    assert manager.strategy_weights.get("Stochastic") == 0.65
    assert manager.strategy_weights.get("RSI") == 0.35
    assert manager.strategy_weights.get("RSI", 0) > 0


def test_aggregate_applies_selector_before_filter(monkeypatch):
    """Selector must run before signal filter so regime flips take effect same batch."""
    import pandas as pd
    from trading_bot.strategy_manager import StrategyManager

    config = Config(str(V1))
    strategies = get_strategies_for_config(config, risk_manager=None)
    manager = StrategyManager(strategies=strategies, watchlist=config.WATCHLIST)
    manager.config = config

    call_order = []

    def _track_apply(mgr, regime):
        call_order.append("apply")
        return apply_live_selector(mgr, regime)

    def _track_filter(sigs, mgr):
        call_order.append("filter")
        return filter_signals_for_selector(sigs, mgr)

    monkeypatch.setattr(
        "trading_bot.selector_runtime.apply_live_selector",
        _track_apply,
    )
    monkeypatch.setattr(
        "trading_bot.selector_runtime.filter_signals_for_selector",
        _track_filter,
    )

    ts = datetime.now(timezone.utc)
    signals = [
        Signal("BTC/USDT", "long", 0.8, ts, strategy_name="Stochastic"),
        Signal("BTC/USDT", "long", 0.7, ts, strategy_name="RSI"),
    ]
    ohlc = pd.DataFrame(
        {
            "open": [100.0] * 200,
            "high": [101.0] * 200,
            "low": [99.0] * 200,
            "close": [100.5] * 200,
            "volume": [1000.0] * 200,
        }
    )

    manager.aggregate_signals_with_weights(signals, ohlc_data=ohlc, interval="15m")

    assert call_order == ["apply", "filter"]


def test_filter_signals_for_selector_drops_disabled():
    config = Config(str(V1))
    strategies = get_strategies_for_config(config, risk_manager=None)
    manager = StrategyManager(strategies=strategies, watchlist=config.WATCHLIST)
    manager.config = config
    apply_live_selector(manager, {"hmm_label": 1, "regime": "bear_trend"})

    ts = datetime.now(timezone.utc)
    signals = [
        Signal("BTC/USDT", "long", 0.01, ts, strategy_name="Stochastic"),
        Signal("BTC/USDT", "long", 0.01, ts, strategy_name="RSI"),
    ]
    filtered = filter_signals_for_selector(signals, manager)
    assert len(filtered) == 1
    assert filtered[0].strategy_name == "Stochastic"