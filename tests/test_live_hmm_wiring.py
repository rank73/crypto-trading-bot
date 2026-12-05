"""Integration test: StrategyManager uses canonical HMM labels when flag on."""

from __future__ import annotations

import numpy as np
import pandas as pd

from pathlib import Path

from trading_bot.config import Config
from trading_bot.models import Signal
from trading_bot.strategy_manager import StrategyManager

CHAMPION = Path(__file__).resolve().parents[1] / "experiments/configs/paper_stoch_minimal_v0.yaml"
CANONICAL = {"bear_chop", "bear_trend", "high_vol_chaos", "low_vol_ranging"}


def _synthetic_ohlcv(n: int = 300) -> pd.DataFrame:
    idx = pd.date_range("2026-01-01", periods=n, freq="15min")
    price = 60000 + np.cumsum(np.random.randn(n) * 10)
    return pd.DataFrame(
        {
            "open": price,
            "high": price + 5,
            "low": price - 5,
            "close": price,
            "volume": np.random.randint(100, 1000, n),
        },
        index=idx,
    )


def test_aggregate_signals_uses_canonical_hmm_when_flag_on():
    cfg = Config(str(CHAMPION))
    assert cfg.ENABLE_LIVE_HMM_REGIME is True
    sm = StrategyManager()
    sm.config = cfg
    ohlc = _synthetic_ohlcv(250)
    dummy = Signal(
        symbol="BTC/USDT",
        side="long",
        size=1.0,
        price=float(ohlc["close"].iloc[-1]),
        confidence=0.8,
        strategy_name="stochastic",
    )
    sm.aggregate_signals_with_weights([dummy], ohlc_data=ohlc, interval="15m")
    reg = getattr(sm, "current_regime", None)
    assert reg is not None
    assert reg.get("regime") in CANONICAL
    assert "hmm_label" in reg
    assert reg.get("source") in ("hmm_live", "live_hmm", "fallback_hold")


def test_aggregate_signals_uses_legacy_labels_when_flag_off():
    cfg = Config(str(CHAMPION))
    cfg.ENABLE_LIVE_HMM_REGIME = False
    sm = StrategyManager()
    sm.config = cfg
    ohlc = _synthetic_ohlcv(250)
    dummy = Signal(
        symbol="BTC/USDT",
        side="long",
        size=1.0,
        price=float(ohlc["close"].iloc[-1]),
        confidence=0.8,
        strategy_name="stochastic",
    )
    sm.aggregate_signals_with_weights([dummy], ohlc_data=ohlc, interval="15m")
    reg = getattr(sm, "current_regime", None)
    assert reg is not None
    assert "hmm_label" not in reg
    assert reg.get("regime") not in CANONICAL