"""GRC structure gate must run when replay supplies a 15m market window."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pandas as pd
import pytest

from trading_bot.grc_research_filters import (
    build_grc_snapshot_from_df,
    slice_market_window_for_replay,
)
from trading_bot.live_signal_filters import apply_live_pre_execution_filters, reset_live_filter_state
from trading_bot.models import Signal


def _sample_ohlcv(n: int = 120) -> pd.DataFrame:
    ts = pd.date_range("2026-01-01", periods=n, freq="15min", tz="UTC")
    close = pd.Series(range(100, 100 + n), dtype=float)
    return pd.DataFrame(
        {
            "timestamp": ts,
            "open": close - 1,
            "high": close + 2,
            "low": close - 2,
            "close": close,
            "volume": 1.0,
        }
    )


def test_slice_market_window_for_replay_caps_at_signal_time():
    df = _sample_ohlcv(200)
    target = df["timestamp"].iloc[150]
    window = slice_market_window_for_replay(df, target, limit=120)
    assert window is not None
    assert len(window) == 120
    assert window["close"].iloc[-1] == pytest.approx(250.0)


@pytest.mark.asyncio
async def test_replay_market_window_enables_grc_structure_gate(monkeypatch):
    monkeypatch.setenv("PAPER_SOAK_REPLAY", "1")
    reset_live_filter_state()

    df = _sample_ohlcv(120)
    snapshot = build_grc_snapshot_from_df(df)
    assert snapshot.get("ready") is True

    cfg = SimpleNamespace(
        ENABLE_EXECUTION_HELPERS_PARITY=True,
        GRC_RESEARCH={
            "enabled": True,
            "structure_gate": {
                "enabled": True,
                "block_buys_in_resistance": True,
                "require_support_for_longs": True,
            },
            "defensive_rotation": {"mode": "off"},
        },
        ENTRY_ANTI_CHASE={"enabled": False},
        LIVE_ENTRY_GUARDS={"enabled": False},
        REGIME_STRATEGY_BLACKLIST={},
        SMC_FILTERS={"enabled": False},
        ALLOW_SHORT_TRADING=False,
    )

    sig = Signal(
        symbol="BTC/USDT",
        side="long",
        size=0.01,
        price=float(df["close"].iloc[-1]),
        confidence=0.9,
        strategy_name="test",
        timestamp=df["timestamp"].iloc[-1].to_pydatetime(),
    )

    async def _fake_fetch(*_args, **_kwargs):
        raise AssertionError("connector fetch should not run when market_window is supplied")

    import trading_bot.grc_research_filters as grc_mod

    monkeypatch.setattr(grc_mod, "fetch_grc_market_window", _fake_fetch)

    kept = await apply_live_pre_execution_filters(
        [sig],
        cfg,
        connector=object(),
        regime_info={"regime": "bear_trend"},
        now=pd.Timestamp(df["timestamp"].iloc[-1]),
        market_window=df[["open", "high", "low", "close", "volume"]].copy(),
    )

    if snapshot.get("in_support_zone"):
        assert len(kept) == 1
    else:
        assert kept == []