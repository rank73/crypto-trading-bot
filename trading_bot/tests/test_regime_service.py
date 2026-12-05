"""Unit tests for Phase 1 LiveRegimeService."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from trading_bot.models import Signal
from trading_bot.regime_service import (
    LiveRegimeService,
    attach_regime_to_signals,
    get_live_regime_service,
    hmm_label_to_regime_info,
    reset_live_regime_service,
    should_enable_live_hmm_regime,
)


class _Cfg:
    ENABLE_LIVE_HMM_REGIME = True
    LIVE_HMM_STABILITY_BARS = 1
    HMM_MODEL_PATH = "models/hmm_regime_model.pkl"
    HMM_SCALER_PATH = "models/hmm_regime_scaler.pkl"


def _synthetic_ohlcv(n: int = 200) -> pd.DataFrame:
    ts = pd.date_range("2026-01-01", periods=n, freq="15min")
    close = 60000 + np.cumsum(np.random.randn(n) * 50)
    return pd.DataFrame(
        {
            "timestamp": ts,
            "open": close - 10,
            "high": close + 20,
            "low": close - 20,
            "close": close,
            "volume": np.random.uniform(100, 500, n),
        }
    )


def test_hmm_label_to_regime_info_canonical():
    info = hmm_label_to_regime_info(1)
    assert info["regime"] == "bear_trend"
    assert info["hmm_label"] == 1
    assert info["vol_state"] in ("low", "medium", "high")


def test_attach_regime_to_signals():
    sig = Signal(symbol="BTC/USDT", side="long", size=1.0, strategy_name="ma")
    attach_regime_to_signals([sig], hmm_label_to_regime_info(3))
    assert sig.regime == "low_vol_ranging"
    assert sig.hmm_label == 3


def test_should_enable_live_hmm_regime_gate():
    assert should_enable_live_hmm_regime(_Cfg()) is True
    assert should_enable_live_hmm_regime(None) is False
    assert should_enable_live_hmm_regime(type("C", (), {"ENABLE_LIVE_HMM_REGIME": False})()) is False


def test_predict_from_dataframe_returns_regime_or_fallback():
    svc = LiveRegimeService(_Cfg())
    df = _synthetic_ohlcv(250)
    result = svc.predict_from_dataframe(df, interval="15m")
    if result is not None:
        assert "regime" in result
        assert result["regime"] in (
            "bear_chop",
            "bear_trend",
            "high_vol_chaos",
            "low_vol_ranging",
        )


def test_stability_smoothing_delays_switch():
    svc = LiveRegimeService(type("C", (), {"LIVE_HMM_STABILITY_BARS": 3})())
    svc.last_regime = hmm_label_to_regime_info(1)
    assert svc._apply_stability(3) == 1
    assert svc._apply_stability(3) == 1
    assert svc._apply_stability(3) == 3


def test_refresh_bars_default():
    svc = LiveRegimeService(_Cfg())
    assert svc.refresh_bars == 8000


@pytest.mark.asyncio
async def test_fetch_ohlcv_capped_respects_connector_limit():
    class _Conn:
        last_limit = None

        async def fetch_ohlcv(self, symbol, timeframe, limit=100):
            _Conn.last_limit = limit
            ts = 1_700_000_000_000
            return [[ts + i * 60_000, 1, 2, 0.5, 1.5, 10] for i in range(limit)]

    svc = LiveRegimeService(_Cfg())
    bars = await svc._fetch_ohlcv_capped(_Conn(), "BTC/USDT", "15m", 8000)
    assert _Conn.last_limit == 1000
    assert len(bars) == 1000


def test_soft_failures_do_not_open_circuit():
    svc = LiveRegimeService(_Cfg())
    for _ in range(10):
        svc._record_hmm_failure("insufficient_bars")
        svc._record_hmm_failure("nan_label")
    assert not svc.is_circuit_open()
    assert svc._consecutive_failures == 0

    short_df = _synthetic_ohlcv(30)
    result = svc.predict_from_dataframe(short_df, interval="15m")
    assert result is not None
    assert not svc.is_circuit_open()


def test_reset_live_regime_service_clears_singleton():
    get_live_regime_service(_Cfg())
    reset_live_regime_service()
    from trading_bot import regime_service as mod

    assert mod._SERVICE_SINGLETON is None


def test_circuit_breaker_opens_and_holds():
    class Cfg:
        LIVE_HMM_STABILITY_BARS = 1
        LIVE_HMM_REFRESH_BARS = 8000
        LIVE_HMM_CIRCUIT_FAILURE_THRESHOLD = 3
        LIVE_HMM_CIRCUIT_COOLDOWN_SEC = 60
        HMM_MODEL_PATH = "models/hmm_regime_model.pkl"
        HMM_SCALER_PATH = "models/hmm_regime_scaler.pkl"

    svc = LiveRegimeService(Cfg())
    svc.last_regime = hmm_label_to_regime_info(2)
    svc.detector = None
    svc._detector_load_attempted = True

    for _ in range(3):
        svc._record_hmm_failure("test_failure")
    assert svc.is_circuit_open()
    held = svc.predict_from_dataframe(_synthetic_ohlcv(100), interval="15m")
    assert held is not None
    assert held.get("circuit_breaker_active") is True
    assert held.get("hmm_label") == 2