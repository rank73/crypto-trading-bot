"""Token bucket rate limiter for Binance API with weighted request support."""
import asyncio
import time
from typing import Optional


class TokenBucket:
    """
    Token bucket rate limiter with weighted requests.

    Provides precise control over API request rates with support for
    weighted requests (e.g., some endpoints cost more "weight" than others).
    """

    def __init__(
        self,
        capacity: float = 1200.0,
        refill_rate: float = 20.0,
        initial_tokens: Optional[float] = None
    ):
        """
        Initialize token bucket rate limiter.

        Args:
            capacity: Maximum tokens (requests per minute). Default 1200/min for Binance.
            refill_rate: Tokens added per second. Default 20/sec = 1200/min.
            initial_tokens: Starting tokens (defaults to capacity).
        """
        self.capacity = capacity
        self.refill_rate = refill_rate
        self.tokens = initial_tokens if initial_tokens is not None else capacity
        self.last_refill = time.time()
        self._lock = asyncio.Lock()

    def _refill(self) -> None:
        """Refill tokens based on elapsed time."""
        now = time.time()
        elapsed = now - self.last_refill
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now

    async def acquire(self, tokens: float = 1.0) -> None:
        """
        Acquire tokens, waiting if necessary.

        Args:
            tokens: Number of tokens to acquire (default 1.0 for standard request).
        """
        async with self._lock:
            while True:
                self._refill()

                if self.tokens >= tokens:
                    self.tokens -= tokens
                    return

                # Calculate wait time for enough tokens
                wait_time = (tokens - self.tokens) / self.refill_rate
                await asyncio.sleep(wait_time)

    async def acquire_with_timeout(
        self,
        tokens: float = 1.0,
        timeout: float = 60.0
    ) -> bool:
        """
        Acquire tokens with a timeout.

        Args:
            tokens: Number of tokens to acquire.
            timeout: Maximum time to wait in seconds.

        Returns:
            True if tokens acquired, False if timeout.
        """
        start_time = time.time()
        async with self._lock:
            while True:
                self._refill()

                if self.tokens >= tokens:
                    self.tokens -= tokens
                    return True

                # Check timeout
                elapsed = time.time() - start_time
                if elapsed >= timeout:
                    return False

                # Calculate wait time
                wait_time = (tokens - self.tokens) / self.refill_rate
                remaining_timeout = timeout - elapsed
                sleep_time = min(wait_time, remaining_timeout)

                await asyncio.sleep(sleep_time)

        return False

    @property
    def available_tokens(self) -> float:
        """Get current available tokens (non-blocking)."""
        self._refill()
        return self.tokens

    def reset(self) -> None:
        """Reset bucket to full capacity."""
        self.tokens = self.capacity
        self.last_refill = time.time()


class WeightedRateLimiter(TokenBucket):
    """
    Extended rate limiter with Binance-specific weight handling.

    Binance uses a weighted rate limit system where different endpoints
    consume different amounts of "weight" per request.
    """

    # Binance Futures weight limits (per minute)
    WEIGHT_LIMIT = 10000.0

    # Default weights for common endpoints
    DEFAULT_WEIGHTS = {
        'ticker': 1.0,
        'orderbook': 1.0,
        'klines': 1.0,
        'place_order': 5.0,
        'cancel_order': 5.0,
        'query_order': 2.0,
        'account': 10.0,
    }

    def __init__(
        self,
        capacity: float = 1200.0,
        refill_rate: float = 20.0,
        initial_tokens: Optional[float] = None
    ):
        """Initialize weighted rate limiter."""
        super().__init__(capacity, refill_rate, initial_tokens)
        self._weights = self.DEFAULT_WEIGHTS.copy()

    def set_weight(self, endpoint: str, weight: float) -> None:
        """Set custom weight for an endpoint."""
        self._weights[endpoint] = weight

    async def acquire_endpoint(self, endpoint: str, tokens: float = 1.0) -> None:
        """
        Acquire tokens for a specific endpoint.

        Args:
            endpoint: Endpoint name (e.g., 'ticker', 'place_order').
            tokens: Additional tokens to acquire.
        """
        weight = self._weights.get(endpoint, 1.0)
        await self.acquire(weight + tokens)

    async def acquire_endpoint_with_timeout(
        self,
        endpoint: str,
        tokens: float = 1.0,
        timeout: float = 60.0
    ) -> bool:
        """Acquire tokens for endpoint with timeout."""
        weight = self._weights.get(endpoint, 1.0)
        return await self.acquire_with_timeout(weight + tokens, timeout)
