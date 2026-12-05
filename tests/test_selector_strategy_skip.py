"""Selector zero-weight skip + undersized position soft-fail (P1 RSI ERROR spam)."""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pandas as pd
import pytest

from trading_bot.models import RiskError, Signal
from trading_bot.risk_manager import RiskManager
from trading_bot.strategy_manager import StrategyManager
from trading_bot.validators import ExchangeValidator


def _minimal_ohlc(n: int = 30) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2024-08-01", periods=n, freq="15min"),
            "open": [100.0] * n,
            "high": [101.0] * n,
            "low": [99.0] * n,
            "close": [100.5] * n,
            "volume": [1000.0] * n,
        }
    )


def _mock_strategy(name: str, signals=None) -> MagicMock:
    strat = MagicMock()
    strat.get_name.return_value = name
    strat.timeframe = "15m"
    strat.warmup_signals = 0
    strat._signals_received = 0
    strat.generate_signals = AsyncMock(return_value=list(signals or []))
    strat.mark_signal_received = MagicMock()
    return strat


def _test_config(**extra) -> SimpleNamespace:
    """Minimal config so generate_all_signals reaches strategy loop safely."""
    base = dict(
        ENABLE_LIVE_HMM_REGIME=False,
        ENABLE_REGIME_SELECTOR=False,
        CLOSED_BAR_SIGNALS_ONLY=False,
        ENABLE_EXECUTION_HELPERS_PARITY=False,
        PAPER_SHADOW_CONVICTION_FILTER=False,
        REGIME_COOLDOWN_DEFAULT_ALT=0,
        REGIME_COOLDOWN_TRENDING_HIGH_VOL=0,
        REGIME_COOLDOWN_HIGH_VOL_RANGING_ALT=0,
        REGIME_COOLDOWN_HIGH_VOL_WEAK_TREND_ALT=0,
        REGIME_COOLDOWN_MEDIUM_RANGING=0,
        REGIME_COOLDOWN_LOW_VOL_RANGING_ALT=0,
        SIGNAL_COOLDOWN_MINUTES=0,
    )
    base.update(extra)
    return SimpleNamespace(**base)


# ---------------------------------------------------------------------------
# A) Zero-weight / non-enabled strategy skip
# ---------------------------------------------------------------------------


def test_should_invoke_strategy_no_selector_runs_all():
    mgr = StrategyManager()
    assert mgr._should_invoke_strategy("RSI") is True
    assert mgr._should_invoke_strategy("Stochastic") is True


def test_should_invoke_strategy_zero_weight_skipped():
    mgr = StrategyManager()
    mgr._selector_active_weights = {"Stochastic": 1.0, "RSI": 0.0}
    mgr._selector_enabled_strategy_names = {"Stochastic"}
    assert mgr._should_invoke_strategy("Stochastic") is True
    assert mgr._should_invoke_strategy("RSI") is False


def test_should_invoke_strategy_not_in_enabled_skipped():
    mgr = StrategyManager()
    mgr._selector_enabled_strategy_names = {"Stochastic"}
    mgr._selector_active_weights = {"Stochastic": 1.0, "RSI": 0.0}
    assert mgr._should_invoke_strategy("RSI") is False
    assert mgr._should_invoke_strategy("MACD") is False


def test_should_invoke_strategy_missing_from_weights_is_zero():
    mgr = StrategyManager()
    mgr._selector_active_weights = {"Stochastic": 1.0}
    # Name not in weights → treated as weight 0
    assert mgr._should_invoke_strategy("RSI") is False


def test_generate_all_signals_skips_zero_weight_strategy():
    stoch = _mock_strategy(
        "Stochastic",
        [Signal("BTC/USDT", "long", 0.01, 100.0, strategy_name="Stochastic")],
    )
    rsi = _mock_strategy(
        "RSI",
        [Signal("BTC/USDT", "long", 0.01, 100.0, strategy_name="RSI")],
    )
    mgr = StrategyManager(
        strategies=[stoch, rsi],
        watchlist=["BTC/USDT"],
        signal_cooldown_minutes=0,
    )
    mgr._selector_active_weights = {"Stochastic": 1.0, "RSI": 0.0}
    mgr._selector_enabled_strategy_names = {"Stochastic"}
    mgr.config = _test_config()

    # historical_df path with symbol column so symbol_dfs builds
    hist = _minimal_ohlc()
    hist["symbol"] = "BTC/USDT"

    asyncio.run(
        mgr.generate_all_signals(
            connector=None,
            current_positions={},
            risk_manager=None,
            config=mgr.config,
            historical_df=hist,
        )
    )

    stoch.generate_signals.assert_awaited()
    rsi.generate_signals.assert_not_awaited()


def test_generate_all_signals_live_regime_applies_selector_before_invoke(monkeypatch):
    """P1 one-poll lag: live_regime bear_trend applies selector before strategy loop.

    research_bt_promoted_v1 is stoch-only → RSI must not be invoked on first call.
    """
    from trading_bot.strategy_manager import _HAS_REGIME_SELECTOR

    if not _HAS_REGIME_SELECTOR:
        pytest.skip("regime_selector import unavailable")

    stoch = _mock_strategy(
        "Stochastic",
        [Signal("BTC/USDT", "long", 0.01, 100.0, strategy_name="Stochastic")],
    )
    rsi = _mock_strategy(
        "RSI",
        [Signal("BTC/USDT", "long", 0.01, 100.0, strategy_name="RSI")],
    )
    mgr = StrategyManager(
        strategies=[stoch, rsi],
        watchlist=["BTC/USDT"],
        signal_cooldown_minutes=0,
        strategy_weights={"Stochastic": 1.0, "RSI": 1.0},
    )
    # No pre-set selector weights — first poll must apply from live_regime.
    mgr.config = _test_config(ENABLE_REGIME_SELECTOR=True)

    hist = _minimal_ohlc()
    hist["symbol"] = "BTC/USDT"

    # Avoid full aggregate HMM path noise; selector pre-apply is under test.
    monkeypatch.setattr(
        mgr,
        "aggregate_signals_with_weights",
        lambda signals, *a, **k: list(signals),
    )

    asyncio.run(
        mgr.generate_all_signals(
            connector=None,
            current_positions={},
            risk_manager=None,
            config=mgr.config,
            historical_df=hist,
            live_regime={"regime": "bear_trend", "hmm_label": 1},
        )
    )

    stoch.generate_signals.assert_awaited()
    rsi.generate_signals.assert_not_awaited()
    assert mgr._last_selector_regime == "bear_trend"
    assert "Stochastic" in (mgr._selector_enabled_strategy_names or set())
    assert "RSI" not in (mgr._selector_enabled_strategy_names or set())


def test_generate_all_signals_risk_error_is_debug_not_error(caplog, monkeypatch):
    """Defense-in-depth: RiskError from a strategy must not log at ERROR."""
    boom = _mock_strategy("Stochastic")
    boom.generate_signals = AsyncMock(side_effect=RiskError("Size 0.0009 below minimum 0.001"))

    mgr = StrategyManager(
        strategies=[boom],
        watchlist=["BTC/USDT"],
        signal_cooldown_minutes=0,
    )
    mgr.config = _test_config()
    hist = _minimal_ohlc()
    hist["symbol"] = "BTC/USDT"

    # Force DEBUG on the module logger so caplog sees Risk skip lines.
    import trading_bot.strategy_manager as sm_mod

    monkeypatch.setattr(sm_mod.logger, "setLevel", lambda *_a, **_k: None)
    sm_mod.logger.setLevel(logging.DEBUG)
    caplog.set_level(logging.DEBUG, logger="trading_bot.strategy_manager")

    # Completes without raising; RiskError is soft-handled.
    asyncio.run(
        mgr.generate_all_signals(
            connector=None,
            current_positions={},
            risk_manager=None,
            config=mgr.config,
            historical_df=hist,
        )
    )

    assert boom.generate_signals.await_count >= 1
    error_msgs = [
        r.getMessage() or ""
        for r in caplog.records
        if r.levelno >= logging.ERROR and r.name == "trading_bot.strategy_manager"
    ]
    assert not any("Error in Stochastic" in m for m in error_msgs)
    # Prefer seeing the dedicated soft-skip path when logging is captured.
    risk_skip = any(
        "Risk skip" in (r.getMessage() or "")
        for r in caplog.records
        if r.name == "trading_bot.strategy_manager"
    )
    error_in = any(
        "Error in Stochastic" in (r.getMessage() or "")
        for r in caplog.records
        if r.name == "trading_bot.strategy_manager"
    )
    assert risk_skip or not error_in


def test_generate_all_signals_drops_zero_size_signals():
    zero_sig = Signal("BTC/USDT", "long", 0.0, 100.0, strategy_name="Stochastic")
    good_sig = Signal("BTC/USDT", "long", 0.01, 100.0, strategy_name="Stochastic")
    stoch = _mock_strategy("Stochastic", [zero_sig, good_sig])

    mgr = StrategyManager(
        strategies=[stoch],
        watchlist=["BTC/USDT"],
        signal_cooldown_minutes=0,
    )
    mgr.config = _test_config()
    hist = _minimal_ohlc()
    hist["symbol"] = "BTC/USDT"

    # Inspect raw path via cache after generate
    asyncio.run(
        mgr.generate_all_signals(
            connector=None,
            current_positions={},
            risk_manager=None,
            config=mgr.config,
            historical_df=hist,
        )
    )
    # Cached pre-aggregate signals should exclude zero size
    _hash, cached = mgr._signal_cache["Stochastic"]
    assert all(s.size > 0 for s in cached)
    assert len(cached) == 1


# ---------------------------------------------------------------------------
# B) calculate_position_size soft-fail for undersized
# ---------------------------------------------------------------------------


def test_calculate_position_size_undersized_returns_zero():
    """Tiny balance → coin qty below exchange min → 0.0, not RiskError."""
    rm = RiskManager(
        max_position_value_usdt=50.0,
        max_total_exposure=50.0,
        balance=100.0,  # 1% risk = $1 → far below $5 notional min at high BTC price
        risk_percentage=1.0,
        kelly_config=None,
    )
    # Force fallback path (no kelly sizer) so size is risk_amount-based
    rm._kelly_sizer = None
    price = 100_000.0  # $1 risk → 0.00001 BTC ≪ 0.001 min
    size = rm.calculate_position_size("BTC/USDT", price)
    assert size == 0.0


def test_calculate_position_size_valid_size_returns_positive():
    rm = RiskManager(
        max_position_value_usdt=5000.0,
        max_total_exposure=5000.0,
        balance=100_000.0,
        risk_percentage=5.0,
        kelly_config=None,
    )
    rm._kelly_sizer = None
    # $5000 risk at $100 → 50 coins, well above mins
    size = rm.calculate_position_size("BTC/USDT", 100.0)
    assert size > ExchangeValidator.MIN_ORDER_QUANTITY
    assert size * 100.0 >= ExchangeValidator.MIN_ORDER_NOTIONAL_USDT


def test_calculate_position_size_invalid_price_still_raises():
    rm = RiskManager(balance=10_000.0, risk_percentage=1.0, kelly_config=None)
    rm._kelly_sizer = None
    with pytest.raises(RiskError, match="Invalid price"):
        rm.calculate_position_size("BTC/USDT", 0.0)
