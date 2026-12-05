"""MockConnector OHLCV fetch retries transient network failures."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from trading_bot.connector import MockConnector


class _OkResponse:
    status = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def json(self):
        return [[1_700_000_000_000, "1", "2", "0.5", "1.5", "10"]]


class _FailResponse:
    async def __aenter__(self):
        raise aiohttp.ClientError("DNS failure")

    async def __aexit__(self, *args):
        return False


@pytest.mark.asyncio
async def test_fetch_ohlcv_retries_then_succeeds():
    connector = MockConnector(initial_balance=10000.0)
    responses = [_FailResponse(), _OkResponse()]
    session = MagicMock()
    session.get = MagicMock(side_effect=responses)
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=False)

    with patch("trading_bot.connector.aiohttp.ClientSession", return_value=session):
        with patch("trading_bot.connector.asyncio.sleep", new_callable=AsyncMock):
            result = await connector.fetch_ohlcv("BTCUSDT", "15m", limit=5)

    assert len(result) == 1
    assert session.get.call_count == 2