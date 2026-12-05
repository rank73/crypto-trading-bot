"""Harness periodic mark-to-market must close SL/TP without strategy signals."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pandas as pd
import pytest

from trading_bot.execution import ExecutionEngine
from trading_bot.harness_execution_bridge import HarnessExecutionBridge
from trading_bot.models import Position
from trading_bot.vectorized_backtester import (
    init_execute_trades_runtime,
    process_harness_mark_to_market,
)


class _HarnessConfig:
    ENABLE_EXECUTION_HELPERS_PARITY = True
    USE_REGIME_ADAPTATION = True
    CHECK_PROTECTIVE_STOPS_PER_CANDLE = True
    EXECUTE_EXITS_BEFORE_ENTRY = True
    EXIT_ON_OPPOSITE_SIGNAL = False
    FEE_RATE = 0.001
    MAX_CONCURRENT_POSITIONS = 8
    MAX_HOLD_HOURS = 336
    REGIME_MAX_HOLD_HOURS = {"bear_chop": 72, "default": 336}
    POSITION_MIN_RISK_PCT = 0.01
    POSITION_MAX_RISK_PCT = 0.05
    POSITION_MIN_POSITION_VALUE_USDT = 20.0
    POSITION_KELLY_FRACTION = 0.25
    KELLY_POSITION_SIZING = {}
    ENABLE_FUNDING_ACCRUAL = False
    RESEARCH_BEAR_CHOP_SLEEVE = {}
    SLIPPAGE_BASIS_PCT = 0.08
    SLIPPAGE_HIGH_VOL_MULTIPLIER = 1.5
    SLIPPAGE_EXTREME_VOL_MULTIPLIER = 2.0
    INITIAL_BALANCE = 10000.0

    def to_dict(self):
        return {}


def _minimal_df() -> pd.DataFrame:
    ts = pd.Timestamp("2026-07-06T12:00:00+00:00")
    return pd.DataFrame(
        [{"timestamp": ts, "open": 60000.0, "high": 60000.0, "low": 60000.0, "close": 60000.0, "volume": 1.0}]
    )


def test_process_harness_mark_to_market_closes_take_profit():
    config = _HarnessConfig()
    runtime, static = init_execute_trades_runtime(config, initial_capital=9400.0)
    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=60000.0)
    pos.set_stop_loss(57000.0)
    pos.set_take_profit(66000.0)
    pos.update_price(60000.0)
    runtime.open_positions = [
        {
            "position": pos,
            "trade": {
                "symbol": "BTC/USDT",
                "side": "long",
                "entry_price": 60000.0,
                "position_size": 0.01,
                "size": 0.01,
                "entry_balance": 9400.0,
                "regime": {"regime": "bear_chop"},
                "timestamp": datetime(2026, 7, 4, 22, 45, tzinfo=timezone.utc),
            },
        }
    ]

    mark = {
        "symbol": "BTC/USDT",
        "price": 67000.0,
        "timestamp": pd.Timestamp("2026-07-06T12:00:00+00:00"),
        "regime": {"regime": "bear_chop"},
    }
    closed = process_harness_mark_to_market(
        runtime,
        mark,
        config,
        commission=0.001,
        static=static,
    )

    assert len(closed) == 1
    assert closed[0]["exit_reason"] == "take_profit"
    assert runtime.open_positions == []


def test_bridge_sync_and_mark_to_market_from_engine_entries():
    config = _HarnessConfig()
    bridge = HarnessExecutionBridge(
        config,
        _minimal_df(),
        initial_capital=10000.0,
        commission=0.001,
        exit_on_opposite_signal=False,
    )

    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=60000.0)
    pos.set_stop_loss(57000.0)
    pos.set_take_profit(66000.0)
    engine_entries = [
        {
            "id": "BTC/USDT:1",
            "position": pos,
            "trade": {
                "symbol": "BTC/USDT",
                "side": "long",
                "entry_price": 60000.0,
                "regime": {"regime": "bear_chop"},
            },
        }
    ]
    bridge.sync_open_positions_from_engine(engine_entries, capital=9400.0)
    assert len(bridge.state.open_positions) == 1

    closed = bridge.process_mark_to_market(
        {
            "symbol": "BTC/USDT",
            "price": 67000.0,
            "timestamp": pd.Timestamp("2026-07-06T12:00:00+00:00"),
            "regime": {"regime": "bear_chop"},
        }
    )
    assert len(closed) == 1
    assert closed[0]["exit_reason"] == "take_profit"


@pytest.mark.asyncio
async def test_fetch_market_data_runs_harness_mark_to_market():
    connector = MagicMock()
    connector._normalize_symbol = lambda s: str(s).replace("/", "")
    connector.fetch_ticker = AsyncMock(
        return_value={"last": 67000.0, "last_price": 67000.0, "close": 67000.0}
    )
    connector.fetch_ohlcv = AsyncMock(
        return_value=[
            [
                int(pd.Timestamp("2026-07-06T12:00:00Z").timestamp() * 1000),
                60000.0,
                67000.0,
                59000.0,
                67000.0,
                1.0,
            ]
        ]
    )

    risk = MagicMock()
    risk.balance = 9400.0

    engine = ExecutionEngine(
        connector=connector,
        risk_manager=risk,
        order_tracker=MagicMock(),
        persistence=MagicMock(),
        config=_HarnessConfig(),
    )

    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=60000.0)
    pos.set_stop_loss(57000.0)
    pos.set_take_profit(66000.0)
    engine._open_positions = [
        {
            "id": "BTC/USDT:1",
            "position": pos,
            "trade": {
                "symbol": "BTC/USDT",
                "side": "long",
                "entry_price": 60000.0,
                "regime": {"regime": "bear_chop"},
            },
        }
    ]

    await engine._fetch_market_data()

    assert len(engine._open_positions) == 0
    assert engine.soak_metrics.exits_triggered == 1
    assert len(engine._closed_trades) == 1
    assert engine._closed_trades[0]["exit_reason"] == "take_profit"


def test_process_harness_mark_to_market_tp_via_bar_high_not_last():
    """
    Live bug: TP wick prints on bar high but last stays below TP*(1+slip buffer).
    Harness must probe bar_high or protective TP never fires.
    """
    config = _HarnessConfig()
    runtime, static = init_execute_trades_runtime(config, initial_capital=9400.0)
    entry = 64289.1275
    tp = entry * 1.04  # 66860.69
    pos = Position(symbol="BTC/USDT", side="long", size=0.003372, entry_price=entry)
    pos.set_stop_loss(entry * 0.95)
    pos.set_take_profit(tp)
    runtime.open_positions = [
        {
            "position": pos,
            "trade": {
                "symbol": "BTC/USDT",
                "side": "long",
                "entry_price": entry,
                "position_size": 0.003372,
                "size": 0.003372,
                "entry_balance": 9400.0,
                "regime": {"regime": "bear_trend"},
                "take_profit": tp,
                "stop_loss": entry * 0.95,
                "trailing_params": {"enabled": False},
            },
        }
    ]

    # Last below post-slip TP trigger; bar high above TP (real 2026-07-21 wick).
    last = 66600.0
    bar_high = 66924.1
    assert last < tp
    mark = {
        "symbol": "BTC/USDT",
        "price": last,
        "timestamp": pd.Timestamp("2026-07-21T14:10:00+00:00"),
        "regime": {"regime": "bear_trend"},
        "bar_high": bar_high,
        "bar_low": 63736.0,
    }
    closed = process_harness_mark_to_market(
        runtime,
        mark,
        config,
        commission=0.001,
        static=static,
    )
    assert len(closed) == 1
    assert closed[0]["exit_reason"] == "take_profit"
    assert runtime.open_positions == []


def test_process_harness_mark_to_market_no_tp_without_bar_high_when_last_short():
    """Same last without bar extremes must not exit (documents prior live failure)."""
    config = _HarnessConfig()
    runtime, static = init_execute_trades_runtime(config, initial_capital=9400.0)
    entry = 64289.1275
    tp = entry * 1.04
    pos = Position(symbol="BTC/USDT", side="long", size=0.003372, entry_price=entry)
    pos.set_stop_loss(entry * 0.95)
    pos.set_take_profit(tp)
    runtime.open_positions = [
        {
            "position": pos,
            "trade": {
                "symbol": "BTC/USDT",
                "side": "long",
                "entry_price": entry,
                "position_size": 0.003372,
                "size": 0.003372,
                "regime": {"regime": "bear_trend"},
                "trailing_params": {"enabled": False},
            },
        }
    ]
    closed = process_harness_mark_to_market(
        runtime,
        {
            "symbol": "BTC/USDT",
            "price": 66912.0,  # max 1m close — still fails after 0.08% slip probe
            "timestamp": pd.Timestamp("2026-07-21T14:14:00+00:00"),
            "regime": {"regime": "bear_trend"},
        },
        config,
        commission=0.001,
        static=static,
    )
    assert closed == []
    assert len(runtime.open_positions) == 1


@pytest.mark.asyncio
async def test_fetch_market_data_harness_tp_from_ohlcv_high():
    """_fetch_market_data must feed OHLCV last-bar high into harness mark."""
    connector = MagicMock()
    connector._normalize_symbol = lambda s: str(s).replace("/", "")
    # Last stays below TP; OHLCV high clears TP.
    connector.fetch_ticker = AsyncMock(
        return_value={"last": 66600.0, "last_price": 66600.0, "close": 66600.0}
    )
    # epoch seconds (connector format) for 15m bar with wick through TP
    bar_open = int(pd.Timestamp("2026-07-21T14:00:00Z").timestamp())
    connector.fetch_ohlcv = AsyncMock(
        return_value=[
            [bar_open, 66748.0, 66924.1, 66700.0, 66600.0, 1.0],
        ]
    )

    risk = MagicMock()
    risk.balance = 9400.0
    engine = ExecutionEngine(
        connector=connector,
        risk_manager=risk,
        order_tracker=MagicMock(),
        persistence=MagicMock(),
        config=_HarnessConfig(),
    )
    entry = 64289.1275
    tp = entry * 1.04
    pos = Position(symbol="BTC/USDT", side="long", size=0.003372, entry_price=entry)
    pos.set_stop_loss(entry * 0.95)
    pos.set_take_profit(tp)
    engine._open_positions = [
        {
            "id": "BTC/USDT:32",
            "position": pos,
            "trade": {
                "symbol": "BTC/USDT",
                "side": "long",
                "entry_price": entry,
                "regime": {"regime": "bear_trend"},
                "take_profit": tp,
                "trailing_params": {"enabled": False},
            },
        }
    ]

    await engine._fetch_market_data()

    assert len(engine._open_positions) == 0
    assert engine.soak_metrics.exits_triggered == 1
    assert engine._closed_trades[0]["exit_reason"] == "take_profit"


@pytest.mark.asyncio
async def test_fetch_market_data_harness_no_exit_when_inside_band():
    connector = MagicMock()
    connector._normalize_symbol = lambda s: str(s).replace("/", "")
    connector.fetch_ticker = AsyncMock(
        return_value={"last": 61000.0, "last_price": 61000.0, "close": 61000.0}
    )
    connector.fetch_ohlcv = AsyncMock(
        return_value=[
            [
                int(pd.Timestamp("2026-07-06T12:00:00Z").timestamp() * 1000),
                60000.0,
                61000.0,
                59000.0,
                61000.0,
                1.0,
            ]
        ]
    )

    risk = MagicMock()
    risk.balance = 9400.0

    engine = ExecutionEngine(
        connector=connector,
        risk_manager=risk,
        order_tracker=MagicMock(),
        persistence=MagicMock(),
        config=_HarnessConfig(),
    )

    pos = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=60000.0)
    pos.set_stop_loss(57000.0)
    pos.set_take_profit(66000.0)
    engine._open_positions = [
        {
            "id": "BTC/USDT:1",
            "position": pos,
            "trade": {"symbol": "BTC/USDT", "side": "long", "regime": {"regime": "bear_chop"}},
        }
    ]

    with patch.object(engine, "_record_harness_closed_trade", new_callable=AsyncMock) as mock_record:
        await engine._fetch_market_data()
        mock_record.assert_not_called()

    assert len(engine._open_positions) == 1
    assert pos.current_price == 61000.0