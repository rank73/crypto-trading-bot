"""Micro confirmation overlay — fixed 15m grid, 1m/WebSocket overlay only."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from trading_bot.micro_confirmation import (
    MicroConfirmationService,
    MicroVerdict,
    floor_to_primary_bar,
    is_on_primary_bar_close,
    micro_confirmation_enabled,
)
from trading_bot.models import Signal


class _Cfg:
    MICRO_CONFIRMATION = {
        "enabled": True,
        "mode": "filter_at_close",
        "spread_bps_max": 20,
        "momentum_1m_bars": 3,
        "require_close_alignment": True,
        "close_grace_seconds": 120,
    }


def test_floor_to_primary_bar_utc():
    ts = datetime(2026, 6, 30, 14, 37, 22, tzinfo=timezone.utc)
    assert floor_to_primary_bar(ts) == datetime(2026, 6, 30, 14, 30, tzinfo=timezone.utc)


def test_is_on_primary_bar_close_within_grace():
    # Pipeline timestamps are bar *open* times. Bar 14:45–15:00 has open=14:45.
    bar_open = datetime(2026, 6, 30, 14, 45, 0, tzinfo=timezone.utc)
    now_in_grace = datetime(2026, 6, 30, 15, 0, 30, tzinfo=timezone.utc)
    assert is_on_primary_bar_close(bar_open, now=now_in_grace, grace_seconds=120)
    now_too_late = datetime(2026, 6, 30, 15, 5, 0, tzinfo=timezone.utc)
    assert not is_on_primary_bar_close(bar_open, now=now_too_late, grace_seconds=120)
    now_before_close = datetime(2026, 6, 30, 14, 50, 0, tzinfo=timezone.utc)
    assert not is_on_primary_bar_close(bar_open, now=now_before_close, grace_seconds=120)


def test_micro_confirmation_enabled_from_config():
    assert micro_confirmation_enabled(_Cfg()) is True
    assert micro_confirmation_enabled(type("C", (), {"MICRO_CONFIRMATION": {}})()) is False


@pytest.mark.asyncio
async def test_veto_on_wide_spread():
    cfg = _Cfg()
    svc = MicroConfirmationService(cfg)
    svc.on_ws_tick(
        {
            "symbol": "BTCUSDT",
            "last_price": 100000.0,
            "bid_price": 99900.0,
            "ask_price": 100300.0,
        }
    )
    # Integrity freeze: signal ts = bar *open*; evaluate with fixed wall clock in grace.
    bar_open = datetime(2026, 6, 30, 14, 45, 0, tzinfo=timezone.utc)
    now = datetime(2026, 6, 30, 15, 0, 30, tzinfo=timezone.utc)  # 30s after 15:00 close
    sig = Signal(
        symbol="BTC/USDT",
        side="long",
        size=0.01,
        price=100000.0,
        timestamp=bar_open,
    )

    class _Conn:
        async def fetch_ohlcv(self, symbol, tf, limit=100):
            base = 100000.0
            rows = []
            for i in range(limit):
                rows.append(
                    [1_700_000_000_000 + i * 60_000, base, base + 1, base - 1, base + 0.5, 1.0]
                )
            return rows

    verdict = await svc.evaluate_signal(sig, _Conn(), now=now)
    assert verdict.action == "veto"
    assert any("spread" in r for r in verdict.reasons)


@pytest.mark.asyncio
async def test_apply_micro_passes_when_close_alignment_off_path():
    cfg = type(
        "C",
        (),
        {
            "MICRO_CONFIRMATION": {
                **_Cfg.MICRO_CONFIRMATION,
                "require_close_alignment": False,
                "veto_on_wide_spread": False,
            }
        },
    )()
    svc = MicroConfirmationService(cfg)
    st = svc._state("BTCUSDT")
    st.intrabar_health = 0.9
    st.intrabar_label = "building_long"
    st.bid_price = 100000.0
    st.ask_price = 100001.0
    st.last_price = 100000.5

    sig = Signal(symbol="BTC/USDT", side="long", size=0.01, price=100000.0)
    rising = [100.0 + i for i in range(10)]

    class _Conn:
        async def fetch_ohlcv(self, symbol, tf, limit=100):
            return [
                [1_700_000_000_000 + i * 60_000, p, p + 1, p - 1, p, 1.0]
                for i, p in enumerate(rising[-limit:])
            ]

    verdict = await svc.evaluate_signal(sig, _Conn())
    assert verdict.action in ("pass", "reduce")
    assert verdict.size_multiplier > 0