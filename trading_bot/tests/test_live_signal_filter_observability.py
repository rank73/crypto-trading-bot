"""Live filter drops are logged and counted in soak metrics."""

from __future__ import annotations

from datetime import datetime, timezone

from trading_bot.live_signal_filters import (
    apply_live_regime_confidence_filter,
    apply_live_signal_freshness_filter,
)
from trading_bot.models import Signal
from trading_bot.soak_metrics import SoakMetrics


class _Cfg:
    TIMEFRAME = "15m"
    SIGNAL_FILTERING = {"confidence_thresholds": {"low_vol_ranging": 0.9}}


def test_freshness_filter_records_rejection():
    metrics = SoakMetrics()
    stale = Signal(
        symbol="BTC/USDT",
        side="short",
        size=0.01,
        timestamp=datetime(2020, 1, 1, tzinfo=timezone.utc),
        confidence=0.8,
    )
    kept = apply_live_signal_freshness_filter([stale], _Cfg(), soak_metrics=metrics)
    assert kept == []
    assert metrics.rejections_other >= 1


def test_confidence_filter_records_rejection():
    metrics = SoakMetrics()
    sig = {
        "symbol": "BTC/USDT",
        "side": "short",
        "confidence": 0.5,
        "strategy_name": "Weighted_Vote(short=1.0)",
        "regime": "low_vol_ranging",
    }
    kept = apply_live_regime_confidence_filter(
        [sig],
        _Cfg(),
        regime_info={"regime": "low_vol_ranging"},
        soak_metrics=metrics,
    )
    assert kept == []
    assert metrics.rejections_low_confidence == 1