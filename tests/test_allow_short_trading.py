"""allow_short_trading flag — long-only live entry policy."""

from __future__ import annotations

import pandas as pd

from trading_bot.live_signal_filters import (
    allow_short_trading_enabled,
    apply_allow_short_trading_filter,
)
from trading_bot.models import Signal
from trading_bot.soak_metrics import SoakMetrics


def _sig(side: str = "short") -> Signal:
    return Signal(
        symbol="BTC/USDT",
        side=side,
        timestamp=pd.Timestamp("2026-07-04T19:45:00+00:00", tz="UTC"),
        price=63000.0,
        size=0.01,
        confidence=0.7,
        strategy_name="Weighted_Vote(short=1.0)",
    )


def test_allow_short_defaults_true():
    assert allow_short_trading_enabled(type("Cfg", (), {})()) is True


def test_allow_short_false_blocks_short_keeps_long():
    cfg = type("Cfg", (), {"ALLOW_SHORT_TRADING": False})()
    metrics = SoakMetrics()
    kept = apply_allow_short_trading_filter(
        [_sig("short"), _sig("long")],
        cfg,
        soak_metrics=metrics,
    )
    assert len(kept) == 1
    assert kept[0].side == "long"
    assert metrics.rejections_other >= 1


def test_allow_short_true_passes_short():
    cfg = type("Cfg", (), {"ALLOW_SHORT_TRADING": True})()
    kept = apply_allow_short_trading_filter([_sig("short")], cfg)
    assert len(kept) == 1