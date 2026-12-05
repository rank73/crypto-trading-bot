"""Historical replay must not reject bars as stale vs wall clock."""

from __future__ import annotations

import os

import pandas as pd

from trading_bot.live_signal_filters import apply_live_signal_freshness_filter
from trading_bot.models import Signal


def test_replay_mode_uses_signal_timestamp_not_wall_clock(monkeypatch):
    monkeypatch.setenv("PAPER_SOAK_REPLAY", "1")
    old_ts = pd.Timestamp("2026-01-01 12:00:00+00:00")
    sig = Signal(
        symbol="BTC/USDT",
        side="long",
        size=0.01,
        price=50000.0,
        confidence=0.8,
        strategy_name="test",
        timestamp=old_ts.to_pydatetime(),
    )
    kept = apply_live_signal_freshness_filter([sig], object(), now=old_ts)
    assert len(kept) == 1