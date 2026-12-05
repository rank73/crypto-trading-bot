"""Unit tests for perpetual funding accrual (Phase B)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from trading_bot.funding import (
    FundingRateStore,
    accrue_position_funding,
    apply_funding_to_closed_trade,
    funding_cashflow,
    hold_hours,
    init_trade_funding_fields,
    maybe_create_funding_store,
)


def test_long_pays_positive_rate():
    assert funding_cashflow("long", 10000.0, 0.0001) == -1.0


def test_short_receives_positive_rate():
    assert funding_cashflow("short", 10000.0, 0.0001) == 1.0


def test_accrue_one_funding_event():
    store = FundingRateStore(symbol="BTCUSDT", events=[(1_700_000_000_000, 0.0001)])
    trade = {"side": "long", "size": 1.0, "entry_price": 50000.0, "position_size": 1.0}
    init_trade_funding_fields(trade, "2023-11-14T00:00:00+00:00")
    paid = accrue_position_funding(
        trade,
        None,
        mark_price=50000.0,
        current_ts="2023-11-15T00:00:00+00:00",
        store=store,
    )
    assert paid > 0
    assert trade["funding_paid_cumulative"] > 0


def test_apply_funding_to_closed_trade_net_pnl():
    trade = {
        "side": "long",
        "size": 1.0,
        "entry_price": 100.0,
        "position_size": 1.0,
        "pnl": 10.0,
        "funding_paid_cumulative": 2.0,
        "entry_timestamp": "2024-01-01T00:00:00+00:00",
    }
    result = apply_funding_to_closed_trade(
        trade,
        None,
        exit_ts="2024-01-02T12:00:00+00:00",
        mark_price=110.0,
        store=None,
    )
    assert result["net_pnl"] == 8.0
    assert trade["pnl"] == 8.0
    assert hold_hours(trade["entry_timestamp"], "2024-01-02T12:00:00+00:00") == 36.0


def test_maybe_create_funding_store_preloads_from_cache_when_df_none(tmp_path: Path):
    """P1: empty df / None must still load rates from data/funding cache."""
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    # Two funding events inside the default live window (now-14d → now+1d)
    events = [
        {"symbol": "BTCUSDT", "fundingTime": now_ms - 8 * 3600 * 1000, "fundingRate": 0.00012},
        {"symbol": "BTCUSDT", "fundingTime": now_ms - 16 * 3600 * 1000, "fundingRate": 0.00008},
    ]
    cache = tmp_path / "BTCUSDT_funding_rates.json"
    cache.write_text(json.dumps(events))

    cfg = SimpleNamespace(
        ENABLE_FUNDING_ACCRUAL=True,
        FUNDING_SYMBOL="BTCUSDT",
        FUNDING_CACHE_FILE=str(cache),
    )
    store = maybe_create_funding_store(cfg, None)
    assert store is not None
    assert len(store.events) >= 1
    rate = store.rate_at(now_ms)
    assert rate > 0.0

    # Closed-trade path must set funding_paid non-zero when rates exist.
    entry_ts = datetime.fromtimestamp((now_ms - 24 * 3600 * 1000) / 1000, tz=timezone.utc)
    exit_ts = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc)
    trade = {
        "side": "long",
        "size": 1.0,
        "entry_price": 50000.0,
        "position_size": 1.0,
        "pnl": 10.0,
        "entry_timestamp": entry_ts,
    }
    init_trade_funding_fields(trade, entry_ts)
    result = apply_funding_to_closed_trade(
        trade,
        None,
        exit_ts=exit_ts,
        mark_price=50000.0,
        store=store,
    )
    assert result["funding_paid"] > 0.0
    assert trade["funding_paid"] > 0.0
    assert trade["net_pnl"] < 10.0


def test_maybe_create_funding_store_preloads_when_df_short(tmp_path: Path):
    """Short df (1 row) still expands to live window and loads cache."""
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    events = [
        {"symbol": "BTCUSDT", "fundingTime": now_ms - 4 * 3600 * 1000, "fundingRate": 0.00015},
    ]
    cache = tmp_path / "rates.json"
    cache.write_text(json.dumps(events))
    cfg = SimpleNamespace(
        ENABLE_FUNDING_ACCRUAL=True,
        FUNDING_SYMBOL="BTCUSDT",
        FUNDING_CACHE_FILE=str(cache),
    )
    short_df = pd.DataFrame(
        {
            "timestamp": [pd.Timestamp.now(tz="UTC")],
            "open": [100.0],
            "high": [101.0],
            "low": [99.0],
            "close": [100.5],
            "volume": [1.0],
        }
    )
    store = maybe_create_funding_store(cfg, short_df)
    assert store is not None
    assert store.rate_at(now_ms) == 0.00015


def test_maybe_create_funding_store_disabled_returns_none(tmp_path: Path):
    cfg = SimpleNamespace(ENABLE_FUNDING_ACCRUAL=False, FUNDING_CACHE_FILE=str(tmp_path / "x.json"))
    assert maybe_create_funding_store(cfg, None) is None