"""Integrity freeze unit tests — trailing default, closed bars, next-open fills, startup log."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from trading_bot.config import Config
from trading_bot.measurement_integrity import (
    apply_fill_mode_to_signal,
    collect_effective_integrity_params,
    drop_incomplete_bars,
    log_effective_integrity_params,
    resolve_entry_fill_base,
)


def _ohlcv(n: int = 5, start: str = "2026-01-01 00:00:00", bar_min: int = 15) -> pd.DataFrame:
    start_ts = pd.Timestamp(start, tz="UTC")
    rows = []
    for i in range(n):
        ts = start_ts + pd.Timedelta(minutes=bar_min * i)
        o = 100.0 + i
        rows.append(
            {
                "timestamp": ts,
                "open": o,
                "high": o + 1,
                "low": o - 1,
                "close": o + 0.5,
                "volume": 10.0,
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 1. Trailing default OFF
# ---------------------------------------------------------------------------


def test_trailing_defaults_off_when_missing_from_yaml(tmp_path):
    p = tmp_path / "no_trail.yaml"
    p.write_text(
        "mode: paper\nfee_rate: 0.001\nwatchlist: [BTC/USDT]\n",
        encoding="utf-8",
    )
    cfg = Config(str(p))
    assert cfg.TRAILING_STOP_ENABLED is False


def test_trailing_explicit_on_honored(tmp_path):
    p = tmp_path / "trail_on.yaml"
    p.write_text(
        "mode: paper\ntrailing_stop:\n  enabled: true\n",
        encoding="utf-8",
    )
    cfg = Config(str(p))
    assert cfg.TRAILING_STOP_ENABLED is True


def test_h1001_frozen_config_trailing_off_and_fill_open():
    cfg = Config(
        "experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml"
    )
    assert cfg.TRAILING_STOP_ENABLED is False
    assert str(cfg.BACKTEST_FILL_MODE).lower() == "open"
    assert cfg.CLOSED_BAR_SIGNALS_ONLY is True
    assert cfg.HYPOTHESIS_ID == "H-1001"
    assert cfg.FEE_RATE == 0.001


def test_paper_stoch_minimal_v0_now_defaults_trail_off():
    """Regression: missing trailing_stop block must not silently enable trail."""
    cfg = Config("experiments/configs/paper_stoch_minimal_v0.yaml")
    assert cfg.TRAILING_STOP_ENABLED is False


# ---------------------------------------------------------------------------
# 2. Closed-bar filter
# ---------------------------------------------------------------------------


def test_drop_incomplete_last_bar_when_forming():
    df = _ohlcv(4)
    # last bar open = 00:45; close = 01:00. now = 00:50 → incomplete
    now = pd.Timestamp("2026-01-01 00:50:00", tz="UTC")
    out, meta = drop_incomplete_bars(df, bar_minutes=15, now=now)
    assert meta["dropped_incomplete"] is True
    assert len(out) == 3


def test_drop_incomplete_keeps_closed_bar():
    df = _ohlcv(4)
    # last bar open = 00:45; close = 01:00. now = 01:00 → complete
    now = pd.Timestamp("2026-01-01 01:00:00", tz="UTC")
    out, meta = drop_incomplete_bars(df, bar_minutes=15, now=now)
    assert meta["dropped_incomplete"] is False
    assert len(out) == 4


# ---------------------------------------------------------------------------
# 3. Next-open fills
# ---------------------------------------------------------------------------


def test_next_open_fill_uses_following_bar_open():
    df = _ohlcv(4)
    # Signal on bar 0 (open 100, close 100.5) → fill at bar 1 open = 101
    signal = {
        "timestamp": df["timestamp"].iloc[0],
        "price": float(df["close"].iloc[0]),
        "side": "long",
    }
    base, meta = resolve_entry_fill_base(signal, df, fill_mode="open")
    assert base == pytest.approx(101.0)
    assert meta["fill_mode"] == "open"
    assert meta["signal_price"] == pytest.approx(100.5)
    assert meta["skipped"] is False


def test_next_open_skips_last_bar_signal():
    df = _ohlcv(3)
    signal = {
        "timestamp": df["timestamp"].iloc[-1],
        "price": float(df["close"].iloc[-1]),
        "side": "long",
    }
    base, meta = resolve_entry_fill_base(signal, df, fill_mode="open")
    assert base is None
    assert meta["skip_reason"] == "no_next_bar"


def test_close_fill_mode_uses_signal_price():
    df = _ohlcv(3)
    signal = {
        "timestamp": df["timestamp"].iloc[0],
        "price": 999.0,
        "side": "long",
    }
    base, meta = resolve_entry_fill_base(signal, df, fill_mode="close")
    assert base == pytest.approx(999.0)


def test_apply_fill_mode_to_signal_with_config_open():
    class _Cfg:
        BACKTEST_FILL_MODE = "open"

    df = _ohlcv(3)
    signal = {
        "timestamp": df["timestamp"].iloc[0],
        "price": float(df["close"].iloc[0]),
        "side": "long",
        "symbol": "BTC/USDT",
    }
    out, meta = apply_fill_mode_to_signal(signal, df, _Cfg())
    assert out is not None
    assert out["price"] == pytest.approx(101.0)
    assert out["signal_price"] == pytest.approx(100.5)
    assert "fill_meta" in out


# ---------------------------------------------------------------------------
# 4. Startup effective params
# ---------------------------------------------------------------------------


def test_collect_and_log_effective_params():
    cfg = Config(
        "experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml"
    )
    params = collect_effective_integrity_params(cfg)
    assert params["trailing_stop"]["enabled"] is False
    assert params["fill_mode_economic_ok"] is True
    assert params["closed_bar_signals_only"] is True
    assert params["hypothesis_id"] == "H-1001"
    dumped = log_effective_integrity_params(cfg, also_print=False)
    assert dumped["trailing_stop"]["enabled"] is False
