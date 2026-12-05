"""Unit tests for StrategyManager Phase B selector wiring (HMM -> best config)."""

import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from trading_bot.strategy_manager import StrategyManager, _HAS_REGIME_SELECTOR

BEAR_TREND_CONFIG = "experiments/configs/research/research_bt_promoted_v1.yaml"
BEAR_CHOP_CONFIG = "experiments/configs/research/research_phaseb_opt_bc_v3_rap.yaml"


@pytest.fixture
def hmm_config():
    return SimpleNamespace(
        ENABLE_LIVE_HMM_REGIME=True,
        enable_live_hmm_regime=True,
        ENABLE_REGIME_SELECTOR=True,
        enable_regime_selector=True,
        REGIME_CONFIDENCE_DEFAULT=0.65,
        REGIME_CONFIDENCE_TRENDING_HIGH_VOL=0.55,
        REGIME_CONFIDENCE_HIGH_VOL_RANGING_ALT=0.65,
        REGIME_CONFIDENCE_HIGH_VOL_WEAK_TREND=0.60,
        REGIME_CONFIDENCE_LOW_VOL_RANGING=0.65,
    )


@pytest.fixture
def minimal_ohlc():
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2024-08-01", periods=20, freq="15min"),
            "open": [100.0] * 20,
            "high": [101.0] * 20,
            "low": [99.0] * 20,
            "close": [100.5] * 20,
            "volume": [1000.0] * 20,
        }
    )


@pytest.mark.skipif(not _HAS_REGIME_SELECTOR, reason="regime_selector import unavailable")
def test_aggregate_wiring_bear_trend_hmm_label_1(caplog, hmm_config, minimal_ohlc):
    caplog.set_level(logging.INFO)
    manager = StrategyManager()
    manager.config = hmm_config

    mock_svc = MagicMock()
    mock_svc.refresh.return_value = {
        "regime": "bear_trend",
        "hmm_label": 1,
        "source": "live_hmm",
    }

    with patch("trading_bot.regime_service.get_live_regime_service", return_value=mock_svc):
        manager.aggregate_signals_with_weights([], minimal_ohlc, interval="15m")

    assert manager._last_selector_config == BEAR_TREND_CONFIG
    # Logging may not propagate under pytest depending on root handlers; state is SOT.
    if caplog.text:
        assert BEAR_TREND_CONFIG in caplog.text
        assert "[SelectorWiring]" in caplog.text


@pytest.mark.skipif(not _HAS_REGIME_SELECTOR, reason="regime_selector import unavailable")
def test_aggregate_wiring_bear_chop_hmm_label_0(caplog, hmm_config, minimal_ohlc):
    caplog.set_level(logging.INFO)
    manager = StrategyManager()
    manager.config = hmm_config

    mock_svc = MagicMock()
    mock_svc.refresh.return_value = {
        "regime": "bear_chop",
        "hmm_label": 0,
        "source": "live_hmm",
    }

    with patch("trading_bot.regime_service.get_live_regime_service", return_value=mock_svc):
        manager.aggregate_signals_with_weights([], minimal_ohlc, interval="15m")

    assert manager._last_selector_config == BEAR_CHOP_CONFIG
    if caplog.text:
        assert BEAR_CHOP_CONFIG in caplog.text
        assert "bear_chop ens" in caplog.text or "bear_chop" in caplog.text


@pytest.mark.skipif(not _HAS_REGIME_SELECTOR, reason="regime_selector import unavailable")
def test_early_live_regime_wiring_bear_trend(caplog):
    caplog.set_level(logging.INFO, logger="trading_bot.strategy_manager")
    manager = StrategyManager()

    asyncio.run(
        manager.generate_all_signals(
            connector=None,
            current_positions={},
            risk_manager=None,
            config=None,
            live_regime={"hmm_label": 1},
        )
    )

    assert manager._last_selector_config == BEAR_TREND_CONFIG
    if caplog.text:
        assert BEAR_TREND_CONFIG in caplog.text


@pytest.mark.skipif(not _HAS_REGIME_SELECTOR, reason="regime_selector import unavailable")
def test_early_live_regime_wiring_bear_chop(caplog):
    caplog.set_level(logging.INFO, logger="trading_bot.strategy_manager")
    manager = StrategyManager()

    asyncio.run(
        manager.generate_all_signals(
            connector=None,
            current_positions={},
            risk_manager=None,
            config=None,
            live_regime={"hmm_label": 0},
        )
    )

    assert manager._last_selector_config == BEAR_CHOP_CONFIG
    if caplog.text:
        assert BEAR_CHOP_CONFIG in caplog.text
