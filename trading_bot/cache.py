"""
In-memory data cache for OHLCV data.

Provides LRU-style caching to reduce redundant network/disk I/O
when fetching the same symbol/timeframe combinations.
"""

from typing import Optional, List, Tuple
from collections import OrderedDict


class DataCache:
    """
    Simple LRU cache for OHLCV data.

    Thread-safe for single-threaded async usage. Uses OrderedDict
    for O(1) get/set operations with LRU eviction.
    """

    def __init__(self, max_size: int = 100):
        """
        Initialize cache.

        Args:
            max_size: Maximum number of entries to cache.
                     Evicts least recently used when exceeded.
        """
        self._cache: OrderedDict[Tuple[str, str], List] = OrderedDict()
        self.max_size = max_size

    def get(self, symbol: str, timeframe: str) -> Optional[List]:
        """
        Get cached data for symbol/timeframe.

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            timeframe: Candle interval (e.g., '1m', '5m', '1h')

        Returns:
            Cached data list, or None if not cached
        """
        key = (symbol.upper(), timeframe)
        if key not in self._cache:
            return None

        # Move to end (most recently used)
        self._cache.move_to_end(key)
        return self._cache[key]

    def set(self, symbol: str, timeframe: str, data: List) -> None:
        """Cache OHLCV data for symbol/timeframe (simple key; used by connectors)."""
        key = (symbol.upper(), timeframe)
        if key in self._cache:
            self._cache.move_to_end(key)
            self._cache[key] = data
        else:
            if len(self._cache) >= self.max_size:
                self._cache.popitem(last=False)
            self._cache[key] = data

    def get_with_params(self, symbol: str, timeframe: str, start_days_ago: Optional[int],
                        start_date: Optional[str], end_date: Optional[str]) -> Optional[List]:
        """
        Get cached data with full parameter key including date ranges.

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            timeframe: Candle interval (e.g., '1m', '5m', '1h')
            start_days_ago: Number of days to look back
            start_date: Explicit start date string or None
            end_date: Explicit end date string or None

        Returns:
            Cached data list, or None if not cached
        """
        # Create a full key that includes all parameters
        key = (symbol.upper(), timeframe, start_days_ago,
               start_date.isoformat() if start_date else None,
               end_date.isoformat() if end_date else None)

        if key not in self._cache:
            return None

        # Move to end (most recently used)
        self._cache.move_to_end(key)
        return self._cache[key]

    def set_with_params(self, symbol: str, timeframe: str, data: List,
                        start_days_ago: Optional[int], start_date: Optional[str],
                        end_date: Optional[str]) -> None:
        """
        Cache data with full parameter key including date ranges.

        Args:
            symbol: Trading pair symbol
            timeframe: Candle interval
            data: OHLCV data list to cache
            start_days_ago: Number of days to look back
            start_date: Explicit start date string or None
            end_date: Explicit end date string or None
        """
        # Create a full key that includes all parameters
        key = (symbol.upper(), timeframe, start_days_ago,
               start_date.isoformat() if start_date else None,
               end_date.isoformat() if end_date else None)

        if key in self._cache:
            # Update and move to end
            self._cache.move_to_end(key)
            self._cache[key] = data
        else:
            # Evict if at capacity
            if len(self._cache) >= self.max_size:
                self._cache.popitem(last=False)
            self._cache[key] = data

    def clear(self) -> None:
        """Clear all cached data."""
        self._cache.clear()

    def __len__(self) -> int:
        """Return number of cached entries."""
        return len(self._cache)

    def __contains__(self, key: Tuple[str, str]) -> bool:
        """Check if key is in cache."""
        return key in self._cache


# Global cache instance (singleton)
_cache: Optional[DataCache] = None


def get_cache() -> DataCache:
    """
    Get or create the global cache instance.

    Returns:
        Global DataCache singleton
    """
    global _cache
    if _cache is None:
        _cache = DataCache()
    return _cache


def reset_cache() -> None:
    """Reset the global cache (useful for testing)."""
    global _cache
    _cache = None
