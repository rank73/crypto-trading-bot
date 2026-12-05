"""P1: execution_dry_run must not call exchange private place_order."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from trading_bot.execution import ExecutionEngine
from trading_bot.models import Position, Signal


class _DryCfg:
    EXECUTION_DRY_RUN = True
    ENABLE_FUNDING_ACCRUAL = False
    FEE_RATE = 0.001
    USE_HARNESS_EXECUTION_PATH = False
    ENABLE_LIVE_EXECUTION_MODEL = False


def _make_engine(*, dry_run: bool = True) -> ExecutionEngine:
    connector = MagicMock()
    connector._normalize_symbol = lambda s: str(s).replace("/", "")
    connector.execution_dry_run = dry_run
    connector.fetch_ticker = AsyncMock(
        return_value={"last": 62000.0, "last_price": 62000.0}
    )
    connector.place_order = AsyncMock(return_value={"id": "should-not-call"})

    risk_manager = MagicMock()
    risk_manager.balance = 10000.0
    risk_manager.set_balance = MagicMock()
    risk_manager.update_balance = MagicMock()
    risk_manager.remove_exposure_for_position = MagicMock()
    risk_manager.record_win = MagicMock()
    risk_manager.record_loss = MagicMock()
    risk_manager.check_risk_limits = MagicMock(return_value=(True, None))
    risk_manager.add_exposure_for_position = MagicMock()

    order_tracker = MagicMock()
    order_tracker.check_rate_limit = MagicMock(return_value=(True, 0.0))
    order_tracker.cleanup = MagicMock()
    order_tracker.record_order = MagicMock()
    order_tracker.cleanup_pending_orders = MagicMock()

    persistence = MagicMock()
    persistence.save_positions = MagicMock()

    cfg = _DryCfg()
    cfg.EXECUTION_DRY_RUN = dry_run

    engine = ExecutionEngine(
        connector=connector,
        risk_manager=risk_manager,
        order_tracker=order_tracker,
        persistence=persistence,
        config=cfg,
    )
    engine.open_ledger = None
    return engine


@pytest.mark.asyncio
async def test_close_position_dry_run_skips_place_order():
    engine = _make_engine(dry_run=True)
    pos = Position("BTC/USDT", "long", 0.01, 60000.0)
    engine._open_positions = [
        {
            "id": "BTC/USDT:1",
            "position": pos,
            "trade": {
                "entry_timestamp": "2024-01-01T00:00:00+00:00",
                "entry_price": 60000.0,
                "size": 0.01,
                "side": "long",
                "symbol": "BTC/USDT",
            },
        }
    ]

    await engine._close_position_by_id("BTC/USDT:1", exit_price=61000.0, exit_reason="stop_loss")

    engine.connector.place_order.assert_not_called()
    assert engine._open_positions == []
    assert len(engine._closed_trades) == 1


@pytest.mark.asyncio
async def test_close_position_live_calls_place_order():
    engine = _make_engine(dry_run=False)
    pos = Position("BTC/USDT", "long", 0.01, 60000.0)
    engine._open_positions = [
        {
            "id": "BTC/USDT:1",
            "position": pos,
            "trade": {
                "entry_timestamp": "2024-01-01T00:00:00+00:00",
                "entry_price": 60000.0,
                "size": 0.01,
                "side": "long",
                "symbol": "BTC/USDT",
            },
        }
    ]

    await engine._close_position_by_id("BTC/USDT:1", exit_price=61000.0, exit_reason="take_profit")

    engine.connector.place_order.assert_awaited()
    assert engine._open_positions == []


@pytest.mark.asyncio
async def test_entry_dry_run_skips_place_order(monkeypatch):
    engine = _make_engine(dry_run=True)
    # Avoid deeper entry gate complexity: only risk path matters for place_order.
    monkeypatch.setattr(engine, "_open_position_count", lambda: 0)
    monkeypatch.setattr(engine, "_max_concurrent_positions", lambda: 8)
    monkeypatch.setattr(engine, "_validate_order_size", lambda *a, **k: True)
    monkeypatch.setattr(
        engine,
        "_open_position_from_fill",
        AsyncMock(),
    )
    monkeypatch.setattr(engine, "_maybe_execute_slot_release", AsyncMock())

    signal = Signal("BTC/USDT", "long", 0.01, 62000.0, strategy_name="Stochastic")
    await engine._process_entry_signal(signal)

    engine.connector.place_order.assert_not_called()
    engine._open_position_from_fill.assert_awaited()


def test_binance_connector_dry_run_simulates_without_exchange():
    """Safety net: BinanceConnector.place_order never hits create_order when dry_run."""
    import asyncio

    from trading_bot.connector import BinanceConnector

    # Build a minimal instance without real exchange init.
    conn = BinanceConnector.__new__(BinanceConnector)
    conn.execution_dry_run = True
    conn.exchange = MagicMock()
    conn.exchange.create_order = MagicMock()
    conn._circuit_breaker = MagicMock()
    conn._circuit_breaker.is_open = False
    conn._normalize_symbol = lambda s: str(s).replace("/", "").upper()
    conn._sleep_if_needed = AsyncMock()

    order = asyncio.run(conn.place_order("BTC/USDT", "buy", "market", None, 0.01))
    assert order.get("info", {}).get("dry_run") is True or str(order.get("id", "")).startswith(
        "dryrun-"
    )
    conn.exchange.create_order.assert_not_called()
