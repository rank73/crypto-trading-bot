"""Harness execution path: periodic mark-to-market owns protective exits."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from trading_bot.execution import ExecutionEngine
from trading_bot.models import Position


class _HarnessConfig:
    ENABLE_EXECUTION_HELPERS_PARITY = True
    USE_REGIME_ADAPTATION = True
    CHECK_PROTECTIVE_STOPS_PER_CANDLE = True
    FEE_RATE = 0.001


@pytest.mark.asyncio
async def test_fetch_market_data_delegates_exits_to_harness_mark_to_market():
    connector = MagicMock()
    connector._normalize_symbol = lambda s: str(s).replace("/", "")
    connector.fetch_ticker = AsyncMock(
        return_value={"last": 61000.0, "last_price": 61000.0, "close": 61000.0}
    )

    risk = MagicMock()
    risk.balance = 10000.0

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
            "trade": {"symbol": "BTC/USDT", "side": "long", "regime": {"regime": "low_vol_ranging"}},
        }
    ]

    with patch.object(engine, "_run_harness_mark_to_market", new_callable=AsyncMock) as mock_mtm:
        with patch.object(engine, "_close_position_by_id", new_callable=AsyncMock) as mock_close:
            await engine._fetch_market_data()
            mock_mtm.assert_called_once()
            mock_close.assert_not_called()
            assert pos.current_price == 61000.0