"""
Order Tracker for preventing duplicate orders and rate limiting.

Tracks recent order IDs per symbol to prevent duplicate orders from
being placed when multiple signals arrive quickly.
"""

import threading
import time
from typing import Set
from collections import defaultdict


class OrderTracker:
    """Tracks recent orders to prevent duplicates and enforce rate limits."""

    def __init__(
        self,
        min_order_interval: int = 5,
        order_history_limit: int = 1000
    ):
        """
        Initialize OrderTracker.

        Args:
            min_order_interval: Minimum seconds between orders per symbol
            order_history_limit: Maximum orders to track per symbol
        """
        self.min_order_interval = min_order_interval
        self.order_history_limit = order_history_limit

        # Lock for thread-safe operations
        self._lock = threading.Lock()

        # Recent order IDs per symbol (for duplicate detection)
        self._order_ids: dict[str, Set[str]] = defaultdict(set)

        # Order timestamps per symbol (for rate limiting)
        self._order_timestamps: dict[str, float] = defaultdict(float)

        # Full order history for debugging
        self._order_history: list[dict] = []

    def is_duplicate(self, symbol: str, order_id: str) -> bool:
        """
        Check if an order ID has been seen recently for this symbol.

        Args:
            symbol: Trading symbol
            order_id: Order ID from exchange

        Returns:
            True if order is a duplicate (should not be placed)
        """
        with self._lock:
            if order_id in self._order_ids[symbol]:
                return True
            self._order_ids[symbol].add(order_id)
            return False

    def cleanup(self, symbol: str) -> None:
        """
        Clean up order tracking for a symbol (called when position closes).

        Args:
            symbol: Trading symbol to clean up
        """
        with self._lock:
            # Remove all order IDs for this symbol
            self._order_ids[symbol].clear()
            # Reset rate limit timestamp
            self._order_timestamps[symbol] = 0.0

    def check_rate_limit(self, symbol: str) -> tuple[bool, float]:
        """
        Check if enough time has passed since last order for this symbol.

        Args:
            symbol: Trading symbol

        Returns:
            Tuple of (is_allowed, time_until_allowed)
        """
        with self._lock:
            last_order_time = self._order_timestamps[symbol]
            time_since_last = time.time() - last_order_time

            if time_since_last >= self.min_order_interval:
                return True, 0.0
            return False, self.min_order_interval - time_since_last

    def record_order(self, symbol: str, order_id: str, side: str, price: float, size: float) -> None:
        """
        Record a new order for tracking.

        Args:
            symbol: Trading symbol
            order_id: Order ID from exchange
            side: "long" or "short"
            price: Entry price
            size: Position size
        """
        record = {
            "symbol": symbol,
            "order_id": order_id,
            "side": side,
            "price": price,
            "size": size,
            "timestamp": time.time(),
            "status": "pending"
        }
        with self._lock:
            self._order_history.append(record)

            # Trim history if needed
            if len(self._order_history) > self.order_history_limit:
                self._order_history = self._order_history[-self.order_history_limit:]

    def get_pending_orders(self, symbol: str) -> list[dict]:
        """
        Get pending orders for a symbol.

        Args:
            symbol: Trading symbol

        Returns:
            List of pending order records
        """
        with self._lock:
            return [
                record for record in self._order_history
                if record["symbol"] == symbol and record["status"] == "pending"
            ]

    def get_stats(self, symbol: str) -> dict:
        """
        Get order statistics for a symbol.

        Args:
            symbol: Trading symbol

        Returns:
            Dict with order stats
        """
        with self._lock:
            symbol_orders = [r for r in self._order_history if r["symbol"] == symbol]
            return {
                "total_orders": len(symbol_orders),
                "pending_orders": len([r for r in symbol_orders if r["status"] == "pending"]),
                "last_order_time": symbol_orders[-1]["timestamp"] if symbol_orders else 0,
                "last_order_id": symbol_orders[-1]["order_id"] if symbol_orders else None
            }

    def update_order_status(self, symbol: str, order_id: str, status: str) -> None:
        """
        Update the status of a pending order.

        Args:
            symbol: Trading symbol
            order_id: Order ID
            status: New status ('filled', 'canceled', 'partial', etc.)
        """
        with self._lock:
            for record in reversed(self._order_history):
                if record["symbol"] == symbol and record["order_id"] == order_id:
                    record["status"] = status
                    record["last_updated"] = time.time()
                    break

    def cleanup_pending_orders(self, symbol: str) -> None:
        """
        Clean up pending orders for a symbol.

        Args:
            symbol: Trading symbol
        """
        with self._lock:
            # Mark all pending orders as canceled
            for record in self._order_history:
                if record["symbol"] == symbol and record["status"] == "pending":
                    record["status"] = "canceled"
                    record["canceled_at"] = time.time()
