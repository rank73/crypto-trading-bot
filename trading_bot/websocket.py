"""
WebSocket module for Binance ticker WebSocket handling.
Provides real-time price updates via WebSocket.
"""

import asyncio
import logging
from typing import Optional, Callable, Dict

from .connector import BinanceTickerWebSocket

logger = logging.getLogger(__name__)


class WebSocketHandler:
    """Handles WebSocket ticker updates for real-time price data."""

    def __init__(
        self,
        symbols: list,
        on_ticker_update: Optional[Callable[[Dict], None]] = None
    ):
        self.symbols = symbols
        self.on_ticker_update = on_ticker_update
        self._ws_task: Optional[asyncio.Task] = None
        self._running = False
        self._ws_last_log: dict = {}

    async def start(self) -> None:
        """Start WebSocket connection."""
        if not self.symbols:
            return
        try:
            ws = BinanceTickerWebSocket(self.symbols)
            ws.on_ticker(self._on_ticker_update)
            self._ws_task = asyncio.create_task(ws.start())
            self._running = True
            logger.info(f"WebSocket started for {len(self.symbols)} symbols")
        except RuntimeError as e:
            logger.warning(f"WebSocket not available: {e}")

    async def stop(self) -> None:
        """Stop WebSocket connection."""
        self._running = False
        if self._ws_task:
            self._ws_task.cancel()
            self._ws_task = None
            logger.info("WebSocket stopped")

    async def _on_ticker_update(self, data: dict) -> None:
        """Handle WebSocket ticker update - updates position prices."""
        import time
        symbol = data.get('symbol', '')
        last_price = data.get('last_price', 0)

        # Call the callback if provided
        if self.on_ticker_update:
            self.on_ticker_update(data)

        # Log price updates for watched symbols every 30-60s
        now = time.time()
        if symbol in self.symbols:
            last_log = self._ws_last_log.get(symbol, 0)
            if now - last_log > 30:  # Log every 30s
                logger.info(f"Ticker: {symbol} @ ${last_price:.2f}")
                self._ws_last_log[symbol] = now