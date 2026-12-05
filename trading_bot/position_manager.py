"""
Position manager module for position lifecycle and PnL tracking.
Handles position persistence, PnL recording, and position lifecycle management.
"""

import asyncio
import logging
from typing import Optional, List

from .models import Position
from .persistence import PositionPersistence

logger = logging.getLogger(__name__)


class PositionManager:
    """Handles position lifecycle and PnL tracking."""

    def __init__(
        self,
        persistence: Optional[PositionPersistence] = None,
        initial_balance: float = 1000.0
    ):
        self._positions: dict[str, Position] = {}
        self._positions_lock = asyncio.Lock()
        self._pnl_history: list[dict] = []
        self._total_balance = initial_balance
        self.persistence = persistence or PositionPersistence()
        logger.info("Position manager initialized")

    async def load_positions(self) -> None:
        """Load saved positions on startup."""
        saved_positions = self.persistence.load_positions()
        if saved_positions:
            self._positions.update(saved_positions)
            logger.info(f"Loaded {len(saved_positions)} positions from persistence")
        else:
            logger.info("No saved positions found")

    async def add_position(self, position: Position) -> None:
        """
        Add a position to tracking.

        Args:
            position: Position dataclass
        """
        async with self._positions_lock:
            self._positions[position.symbol] = position
            # Save positions after update
            self.persistence.save_positions(self._positions)

    async def remove_position(self, symbol: str) -> None:
        """
        Remove a position from tracking.

        Args:
            symbol: Symbol of position to remove
        """
        async with self._positions_lock:
            if symbol in self._positions:
                del self._positions[symbol]
                # Save positions after close
                self.persistence.save_positions(self._positions)

    async def get_position(self, symbol: str) -> Optional[Position]:
        """
        Get a specific position.

        Args:
            symbol: Position symbol

        Returns:
            Position if exists, None otherwise
        """
        async with self._positions_lock:
            return self._positions.get(symbol)

    async def get_all_positions(self) -> dict:
        """
        Get all positions.

        Returns:
            Dictionary of symbol -> Position
        """
        async with self._positions_lock:
            return self._positions.copy()

    async def update_position_price(self, symbol: str, price: float) -> None:
        """
        Update position price for PnL calculation.

        Args:
            symbol: Position symbol
            price: Current price
        """
        async with self._positions_lock:
            if symbol in self._positions:
                self._positions[symbol].update_price(price)

    async def _record_pnl(self) -> None:
        """Record current PnL."""
        import time
        total_pnl = 0.0
        unrealized_pnl = 0.0
        realized_pnl = 0.0

        # Get positions under lock to prevent race conditions
        async with self._positions_lock:
            positions_snapshot = self._positions.copy()

        for position in positions_snapshot.values():
            unrealized_pnl += position.unrealized_pnl

        self._pnl_history.append({
            'timestamp': time.time(),
            'unrealized_pnl': unrealized_pnl,
            'realized_pnl': realized_pnl,
            'total_pnl': unrealized_pnl + realized_pnl
        })

    def get_pnl(self, total_balance: float) -> dict:
        """
        Return PnL summary.

        Args:
            total_balance: Current total balance

        Returns:
            Dictionary with PnL summary information
        """
        if not self._pnl_history:
            return {
                'total_unrealized_pnl': 0.0,
                'total_realized_pnl': 0.0,
                'total_pnl': 0.0,
                'total_balance': total_balance
            }

        total_unrealized = 0.0
        total_realized = 0.0

        for record in self._pnl_history:
            total_unrealized += record['unrealized_pnl']
            total_realized += record['realized_pnl']

        return {
            'total_unrealized_pnl': total_unrealized,
            'total_realized_pnl': total_realized,
            'total_pnl': total_unrealized + total_realized,
            'total_balance': total_balance
        }

    async def close_all_positions(self) -> list:
        """
        Close all open positions.

        Returns:
            List of symbols that were closed
        """
        async with self._positions_lock:
            if not self._positions:
                logger.info("No positions to close")
                return []

            symbols_to_close = list(self._positions.keys())
        logger.info(f"Closing {len(symbols_to_close)} positions: {symbols_to_close}")

        return symbols_to_close

    async def get_positions_count(self) -> int:
        """
        Get the number of open positions.

        Returns:
            Number of open positions
        """
        async with self._positions_lock:
            return len(self._positions)