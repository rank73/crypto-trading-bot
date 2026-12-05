"""Dynamic bear_chop scale-in cap resolution."""

from __future__ import annotations

import pandas as pd
import pytest

from trading_bot.entry_guard_scale_in import (
    compute_atr_pct_from_ohlcv,
    compute_stoch_k_from_ohlcv,
    resolve_dynamic_scale_in,
)
from trading_bot.models import Position


def _ohlcv_rows(
    closes: list[float],
    *,
    lows: list[float] | None = None,
    highs: list[float] | None = None,
) -> pd.DataFrame:
    n = len(closes)
    lows = lows or [c * 0.99 for c in closes]
    highs = highs or [c * 1.01 for c in closes]
    return pd.DataFrame(
        {
            "open": closes,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": [1.0] * n,
        }
    )


def _open_long(entry_ts: str, regime: str = "bear_chop") -> dict:
    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=60000.0)
    return {
        "id": f"BTC/USDT:{entry_ts}",
        "position": pos,
        "trade": {
            "symbol": "BTC/USDT",
            "side": "long",
            "entry_timestamp": entry_ts,
            "regime": {"regime": regime},
        },
    }


class _Cfg:
    k_period = 10
    d_period = 3


def test_compute_stoch_k_oversold_at_dip():
    closes = [100.0] * 9 + [45.0]
    df = _ohlcv_rows(closes, lows=[40.0] * 10, highs=[100.0] * 10)
    k = compute_stoch_k_from_ohlcv(df, k_period=10)
    assert k is not None
    assert k < 20


def test_compute_stoch_k_insufficient_bars_returns_none():
    assert compute_stoch_k_from_ohlcv(_ohlcv_rows([1.0, 2.0]), k_period=10) is None


def test_compute_atr_pct_returns_positive():
    closes = [100.0 + i * 0.5 for i in range(20)]
    df = _ohlcv_rows(closes)
    atr_pct = compute_atr_pct_from_ohlcv(df)
    assert atr_pct is not None
    assert atr_pct > 0


def test_resolve_dynamic_scale_in_disabled_returns_base_caps():
    rules = {"max_same_side_in_regime": 2, "max_open_in_regime": 3}
    out = resolve_dynamic_scale_in(
        rules,
        opens=[],
        symbol="BTC/USDT",
        side_key="LONG",
        signal_ts=pd.Timestamp("2026-07-06T13:00:00+00:00"),
        market_window=_ohlcv_rows([100.0] * 15),
        config=_Cfg(),
    )
    assert out["qualified"] is False
    assert out["effective_same_side_cap"] == 2
    assert out["effective_open_cap"] == 3


def test_resolve_dynamic_scale_in_qualifies_on_low_stoch_and_spacing():
    closes = [100.0] * 14 + [45.0]
    df = _ohlcv_rows(closes, lows=[40.0] * 15, highs=[100.0] * 15)
    rules = {
        "max_same_side_in_regime": 2,
        "max_open_in_regime": 3,
        "dynamic_scale_in": {
            "enabled": True,
            "extended_same_side_cap": 4,
            "extended_open_cap": 4,
            "extended_global_same_side_symbol": 4,
            "max_stoch_k": 15,
            "min_spacing_minutes": 15,
            "min_atr_pct": 0.001,
        },
    }
    opens = [
        _open_long("2026-07-05T10:15:00+00:00"),
        _open_long("2026-07-05T10:30:00+00:00"),
    ]
    out = resolve_dynamic_scale_in(
        rules,
        opens=opens,
        symbol="BTC/USDT",
        side_key="LONG",
        signal_ts=pd.Timestamp("2026-07-06T13:00:00+00:00"),
        market_window=df,
        config=_Cfg(),
    )
    assert out["qualified"] is True
    assert out["stoch_k"] is not None
    assert out["stoch_k"] <= 15
    assert out["effective_same_side_cap"] == 4
    assert out["effective_global_symbol_cap"] == 4


def test_resolve_dynamic_scale_in_rejects_high_stoch():
    closes = [100.0] * 15
    df = _ohlcv_rows(closes)
    rules = {
        "max_same_side_in_regime": 2,
        "dynamic_scale_in": {
            "enabled": True,
            "extended_same_side_cap": 4,
            "max_stoch_k": 15,
            "min_spacing_minutes": 15,
        },
    }
    out = resolve_dynamic_scale_in(
        rules,
        opens=[_open_long("2026-07-05T10:30:00+00:00")],
        symbol="BTC/USDT",
        side_key="LONG",
        signal_ts=pd.Timestamp("2026-07-06T13:30:00+00:00"),
        market_window=df,
        config=_Cfg(),
    )
    assert out["qualified"] is False
    assert out["effective_same_side_cap"] == 2


def test_resolve_dynamic_scale_in_rejects_tight_spacing():
    closes = [100.0] * 14 + [45.0]
    df = _ohlcv_rows(closes, lows=[40.0] * 15, highs=[100.0] * 15)
    rules = {
        "max_same_side_in_regime": 2,
        "dynamic_scale_in": {
            "enabled": True,
            "extended_same_side_cap": 4,
            "max_stoch_k": 15,
            "min_spacing_minutes": 15,
        },
    }
    out = resolve_dynamic_scale_in(
        rules,
        opens=[_open_long("2026-07-06T13:00:00+00:00")],
        symbol="BTC/USDT",
        side_key="LONG",
        signal_ts=pd.Timestamp("2026-07-06T13:10:00+00:00"),
        market_window=df,
        config=_Cfg(),
    )
    assert out["qualified"] is False
    assert out["minutes_since_last"] is not None
    assert out["minutes_since_last"] < 15

def test_resolve_dynamic_scale_in_requires_min_confidence_when_configured():
    closes = [100.0] * 14 + [45.0]
    df = _ohlcv_rows(closes, lows=[40.0] * 15, highs=[100.0] * 15)
    rules = {
        "max_same_side_in_regime": 4,
        "max_open_in_regime": 4,
        "dynamic_scale_in": {
            "enabled": True,
            "extended_same_side_cap": 5,
            "extended_open_cap": 5,
            "min_confidence": 0.80,
            "max_stoch_k": 15,
            "min_spacing_minutes": 15,
            "require_stoch_k": True,
        },
    }
    kwargs = dict(
        opens=[_open_long("2026-07-05T10:30:00+00:00")],
        symbol="BTC/USDT",
        side_key="LONG",
        signal_ts=pd.Timestamp("2026-07-06T13:00:00+00:00"),
        market_window=df,
        config=_Cfg(),
    )
    low = resolve_dynamic_scale_in(rules, signal_confidence=0.55, **kwargs)
    assert low["qualified"] is False
    assert low["effective_open_cap"] == 4
    high = resolve_dynamic_scale_in(rules, signal_confidence=0.85, **kwargs)
    assert high["qualified"] is True
    assert high["effective_open_cap"] == 5
