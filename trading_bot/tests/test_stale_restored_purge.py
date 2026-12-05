"""Tests for startup purge of stale ledger-restored positions."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from trading_bot.execution import ExecutionEngine
from trading_bot.models import Position


class _Cfg:
    MAX_RESTORED_POSITION_AGE_HOURS = 2.0


def _make_engine() -> ExecutionEngine:
    connector = MagicMock()
    connector._normalize_symbol = lambda s: str(s).replace("/", "")
    connector.fetch_ticker = AsyncMock(
        return_value={"last": 62000.0, "last_price": 62000.0}
    )
    connector.place_order = AsyncMock(return_value={"id": "ord-1"})

    risk_manager = MagicMock()
    risk_manager.balance = 10000.0
    risk_manager.remove_exposure_for_position = MagicMock()
    risk_manager.record_win = MagicMock()
    risk_manager.record_loss = MagicMock()

    order_tracker = MagicMock()
    order_tracker.cleanup = MagicMock()
    persistence = MagicMock()
    persistence.save_positions = MagicMock()

    engine = ExecutionEngine(
        connector=connector,
        risk_manager=risk_manager,
        order_tracker=order_tracker,
        persistence=persistence,
        config=_Cfg(),
    )
    engine.open_ledger = MagicMock()
    engine.open_ledger.append_close = MagicMock()
    return engine


@pytest.mark.asyncio
async def test_purge_stale_restored_positions_closes_old_opens():
    engine = _make_engine()
    now = datetime.now(timezone.utc)
    stale_ts = now - timedelta(hours=3)
    fresh_ts = now - timedelta(minutes=30)

    stale_pos = Position("BTC/USDT", "long", 0.01, 60000.0)
    fresh_pos = Position("BTC/USDT", "long", 0.01, 61000.0)
    engine._open_positions = [
        {
            "id": "BTC/USDT:1",
            "position": stale_pos,
            "trade": {"entry_timestamp": stale_ts, "entry_price": 60000.0, "size": 0.01},
        },
        {
            "id": "BTC/USDT:2",
            "position": fresh_pos,
            "trade": {"entry_timestamp": fresh_ts, "entry_price": 61000.0, "size": 0.01},
        },
    ]

    purged = await engine.purge_stale_restored_positions()

    assert purged == 1
    assert len(engine._open_positions) == 1
    assert engine._open_positions[0]["id"] == "BTC/USDT:2"
    engine.open_ledger.append_close.assert_called_once_with(
        "BTC/USDT:1", exit_reason="stale_restored_purge"
    )


@pytest.mark.asyncio
async def test_purge_stale_restored_positions_disabled_when_max_age_zero():
    engine = _make_engine()
    engine.config = type("Cfg", (), {"MAX_RESTORED_POSITION_AGE_HOURS": 0})()
    stale_ts = datetime.now(timezone.utc) - timedelta(hours=10)
    engine._open_positions = [
        {
            "id": "BTC/USDT:1",
            "position": Position("BTC/USDT", "long", 0.01, 60000.0),
            "trade": {"entry_timestamp": stale_ts},
        }
    ]

    purged = await engine.purge_stale_restored_positions()

    assert purged == 0
    assert len(engine._open_positions) == 1


def test_max_restored_age_defaults_to_max_hold_hours():
    """With MAX_HOLD_HOURS=336 and no explicit restore age, purge threshold is 336."""
    engine = _make_engine()
    engine.config = type(
        "Cfg",
        (),
        {
            "MAX_HOLD_HOURS": 336.0,
            # no MAX_RESTORED_POSITION_AGE_HOURS, no soak yaml override
        },
    )()
    assert engine._max_restored_position_age_hours() == 336.0


def test_max_restored_age_explicit_override_wins_over_max_hold():
    engine = _make_engine()
    engine.config = type(
        "Cfg",
        (),
        {
            "MAX_HOLD_HOURS": 336.0,
            "MAX_RESTORED_POSITION_AGE_HOURS": 48.0,
        },
    )()
    assert engine._max_restored_position_age_hours() == 48.0


def test_max_restored_age_fallback_48_when_no_max_hold():
    engine = _make_engine()
    engine.config = type("Cfg", (), {})()
    assert engine._max_restored_position_age_hours() == 48.0


def test_max_restored_age_yaml_soak_override():
    engine = _make_engine()
    engine.config = type(
        "Cfg",
        (),
        {
            "MAX_HOLD_HOURS": 336.0,
            "_yaml_config": {"soak": {"max_restored_position_age_hours": 0}},
        },
    )()
    assert engine._max_restored_position_age_hours() == 0.0
