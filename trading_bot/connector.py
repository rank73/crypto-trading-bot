"""
Exchange connectors for the trading bot.
"""

import asyncio
import logging
import random
import time
from abc import ABC, abstractmethod
from typing import Optional

import aiohttp
from aiohttp import ClientTimeout
import ccxt

from .logger import get_logger
from .cache import get_cache
logger = get_logger(__name__)

# Import rate limiter (optional, for enhanced rate limiting)
try:
    from .rate_limiter import WeightedRateLimiter
    RATE_LIMITER_AVAILABLE = True
except ImportError:
    RATE_LIMITER_AVAILABLE = False

# WebSocket support (optional, controlled by config)
try:
    import websockets
    WEBSOCKETS_AVAILABLE = True
except ImportError:
    WEBSOCKETS_AVAILABLE = False


class CircuitOpenError(Exception):
    """Raised when circuit breaker is open due to consecutive failures."""
    pass


class CircuitBreaker:
    """
    Simple circuit breaker for exchange failures.

    Opens after `failure_threshold` consecutive failures.
    Closes after `recovery_timeout` seconds of successful operations.
    """

    def __init__(self, failure_threshold: int = 5, recovery_timeout: float = 60.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self._failures = 0
        self._last_failure_time: Optional[float] = None
        self._open_until: Optional[float] = None

    @property
    def is_open(self) -> bool:
        if self._open_until is not None:
            if time.time() >= self._open_until:
                self._open_until = None
                self._failures = 0
                return False
            return True
        return False

    def record_failure(self) -> None:
        self._failures += 1
        self._last_failure_time = time.time()
        if self._failures >= self.failure_threshold:
            self._open_until = time.time() + self.recovery_timeout
            logger.warning(f"Circuit breaker OPENED after {self._failures} consecutive failures")

    def record_success(self) -> None:
        self._failures = 0
        self._open_until = None

    def reset(self) -> None:
        self._failures = 0
        self._open_until = None
        self._last_failure_time = None


async def close_aiohttp_session() -> None:
    """
    No-op cleanup function for test compatibility.
    The connector module no longer maintains a global session.
    """
    pass


def _normalize_symbol(symbol: str) -> str:
    """
    Normalize symbol format for API calls.

    Args:
        symbol: Trading pair symbol

    Returns:
        Normalized symbol (uppercase, no slash, no trailing %)
    """
    symbol = symbol.upper().strip()
    if symbol.endswith('%'):
        symbol = symbol[:-1]
    if '/' in symbol:
        symbol = symbol.replace('/', '')
    return symbol


class ExchangeConnector(ABC):
    """Abstract base class for exchange connections."""

    @abstractmethod
    async def fetch_ticker(self, symbol: str) -> dict:
        """Fetch current ticker data for a symbol."""
        pass

    @abstractmethod
    async def fetch_orderbook(self, symbol: str, limit: int = 20) -> dict:
        """Fetch orderbook data for a symbol."""
        pass

    @abstractmethod
    async def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        price: Optional[float],
        size: float,
        client_order_id: Optional[str] = None
    ) -> dict:
        """Place an order on the exchange."""
        pass

    @abstractmethod
    async def fetch_ohlcv(
        self,
        symbol: str,
        timeframe: str = "1h",
        limit: int = 100
    ) -> list[list]:
        """
        Fetch OHLCV (Open, High, Low, Close, Volume) candlestick data.

        Args:
            symbol: Trading pair symbol
            timeframe: Candlestick timeframe ('1m', '5m', '15m', '1h', '4h', '1d', etc.)
            limit: Number of candles to fetch (default 100)

        Returns:
            List of [timestamp, open, high, low, close, volume] candles
        """
        pass

    @abstractmethod
    async def get_balance(self) -> float:
        """
        Fetch account balance from exchange.

        Returns:
            Total balance as float
        """
        pass


class BinanceConnector(ExchangeConnector):
    """
    Binance exchange connector using ccxt library.
    Uses real Binance Futures public API for strategy development/testing.
    Supports public mode (no API keys) and authenticated modes.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        use_testnet: bool = False,
        use_public_only: bool = False,
        *,
        ohlcv_cache_ttl_seconds: float = 0.0,
        ohlcv_fetch_timeout_seconds: float = 30.0,
    ):
        """
        Initialize Binance connector.

        Args:
            api_key: Binance API key (from environment if not provided)
            secret_key: Binance secret key (from environment if not provided)
            use_testnet: Use Binance Futures Testnet (default False)
            use_public_only: Use public API only without authentication (default False)
        """
        self.use_testnet = use_testnet
        self.use_public_only = use_public_only
        # Hard gate for private create_order (set True by TradeEngine for paper dry-run).
        self.execution_dry_run = False
        self._ohlcv_cache_ttl_seconds = float(ohlcv_cache_ttl_seconds)
        self._ohlcv_fetch_timeout_seconds = max(1.0, float(ohlcv_fetch_timeout_seconds))
        self._circuit_breaker = CircuitBreaker(failure_threshold=5, recovery_timeout=60.0)

        # Determine API keys based on mode
        if self.use_public_only:
            # Public-only mode - no API keys needed
            self.api_key = None
            self.secret_key = None
        elif self.use_testnet:
            # Testnet mode - use testnet-specific environment variables
            self.api_key = api_key or self._get_env_var('BINANCE_TESTNET_API_KEY')
            self.secret_key = secret_key or self._get_env_var('BINANCE_TESTNET_API_SECRET')
        else:
            # Production mode - use production environment variables
            self.api_key = api_key or self._get_env_var('BINANCE_API_KEY')
            self.secret_key = secret_key or self._get_env_var('BINANCE_SECRET_KEY')

        # Validate API keys (not required for public mode or testnet)
        self._validate_api_keys()

        # Create ccxt Binance instance
        self.exchange: Optional[ccxt.BaseExchange] = None

        try:
            self._initialize_exchange()
        except Exception as e:
            logger.error(f"Failed to initialize Binance connector: {e}")
            raise

    def _get_env_var(self, var_name: str) -> Optional[str]:
        """Get environment variable or return None."""
        import os
        return os.getenv(var_name)

    def _validate_api_keys(self) -> None:
        """
        Validate API keys are provided.

        Raises:
            RuntimeError: If API keys are missing (not in public mode)
        """
        # Public mode doesn't require API keys
        if self.use_public_only:
            logger.info("Public-only mode enabled - no API keys required")
            return

        if not self.api_key or not self.secret_key:
            if self.use_testnet:
                # Testnet mode - API keys optional for public data
                logger.warning(
                    "Testnet mode running without API keys. "
                    "Public market data will work, but trading requires API keys. "
                    "Set BINANCE_TESTNET_API_KEY and BINANCE_TESTNET_API_SECRET environment variables "
                    "or pass api_key and secret_key to BinanceConnector."
                )
                return
            else:
                raise RuntimeError(
                    "API keys required for production mode. "
                    "Set BINANCE_API_KEY and BINANCE_SECRET_KEY environment variables "
                    "or pass api_key and secret_key to BinanceConnector."
                )

        logger.info("API keys validated")

    def _initialize_exchange(self) -> None:
        """Initialize the ccxt Binance exchange instance."""
        if self.use_public_only:
            # Public-only mode - no API keys, use FUTURES endpoint for recent data
            self.exchange = ccxt.binance({
                'enableRateLimit': True,
                'options': {
                    'defaultType': 'future',  # Futures endpoint has recent OHLCV data
                },
            })
            logger.info("Binance public-only connector initialized (futures endpoint)")
        elif self.use_testnet:
            # Testnet mode with sandbox
            self.exchange = ccxt.binance({
                'enableRateLimit': True,
                'apiKey': self.api_key,
                'secret': self.secret_key,
                'options': {
                    'defaultType': 'future',
                    'sandbox': True,
                },
            })
            logger.info("Binance Futures Testnet connector initialized")
        else:
            # Production mode with API keys
            self.exchange = ccxt.binance({
                'apiKey': self.api_key,
                'secret': self.secret_key,
                'enableRateLimit': True,
                'options': {
                    'defaultType': 'future',
                },
            })
            logger.info("Binance Futures production connector initialized")

        if self.exchange:
            self._initialized = True
            logger.info("Binance connector initialized successfully")

        # Initialize enhanced rate limiter if available
        if RATE_LIMITER_AVAILABLE:
            self._rate_limiter = WeightedRateLimiter(
                capacity=1200.0,  # 1200 requests/minute
                refill_rate=20.0,  # 20 tokens/second
            )
            logger.info("Weighted rate limiter initialized (1200 req/min)")

        # Initialize position lock for thread-safe position management
        self._position_lock: Optional[asyncio.Lock] = None
        # Reconnection tracking
        self._reconnect_attempts = 0
        self._initialized = False

    def _get_rate_limit(self) -> float:
        """Get current rate limit for the exchange."""
        if self.exchange and hasattr(self.exchange, 'rateLimit'):
            return self.exchange.rateLimit
        return 1000  # Default 1 second rate limit

    async def _sleep_if_needed(self, wait_time: float) -> None:
        """Sleep to respect rate limits (non-blocking)."""
        # Use enhanced rate limiter if available
        if hasattr(self, '_rate_limiter') and self._rate_limiter:
            await self._rate_limiter.acquire(1.0)
        else:
            # Fallback to basic rate limiting
            rate_limit = self._get_rate_limit()
            if rate_limit and wait_time > 0:
                sleep_time = min(wait_time, rate_limit / 1000)
                await asyncio.sleep(sleep_time)

    async def _ensure_exchange(self) -> None:
        """Ensure exchange is initialized, reconnect if needed."""
        if not self._initialized or not self.exchange:
            logger.warning("Exchange not initialized, attempting reconnect...")
            await self._reconnect()

    async def _reconnect(self) -> None:
        """Reconnect to Binance with exponential backoff."""
        max_retries = 3
        for attempt in range(max_retries):
            try:
                logger.info(f"Reconnecting to Binance (attempt {attempt + 1}/{max_retries})...")
                self.exchange = ccxt.binance({
                    'enableRateLimit': True,
                    'apiKey': self.api_key,
                    'secret': self.secret_key,
                    'options': {
                        'defaultType': 'future',
                        'sandbox': self.use_testnet,
                    },
                })
                self._initialized = True
                self._reconnect_attempts = 0
                logger.info("Binance reconnection successful")
                return
            except Exception as e:
                self._reconnect_attempts += 1
                delay = min(2 ** attempt * 2, 30)  # Exponential backoff, max 30s
                logger.warning(f"Reconnection failed: {e}. Retrying in {delay}s...")
                await asyncio.sleep(delay)
        raise RuntimeError(f"Failed to reconnect after {max_retries} attempts")

    def _exponential_backoff(self, attempt: int, base_delay: float = 1.0, max_delay: float = 30.0) -> float:
        """
        Calculate backoff delay using exponential backoff with jitter.

        Args:
            attempt: Current retry attempt number (0-indexed)
            base_delay: Base delay in seconds (default 1s)
            max_delay: Maximum delay cap (default 30s)

        Returns:
            Delay in seconds to wait before retry
        """
        import random
        delay = min(base_delay * (2 ** attempt), max_delay)
        # Add random jitter to prevent thundering herd
        delay += random.uniform(0, 0.1)
        return delay

    def _normalize_symbol(self, symbol: str) -> str:
        """
        Normalize symbol for API calls.

        Args:
            symbol: Trading pair symbol

        Returns:
            Normalized symbol
        """
        return _normalize_symbol(symbol)

    async def fetch_ticker(self, symbol: str) -> dict:
        """
        Fetch current ticker data for a symbol.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT')

        Returns:
            Dictionary with ticker information
        """
        if not self.exchange:
            raise RuntimeError("Exchange not initialized")

        # Check circuit breaker
        if self._circuit_breaker.is_open:
            raise CircuitOpenError(
                f"Circuit breaker is open. Reopening in {self._circuit_breaker._open_until - time.time():.1f}s"
            )

        try:
            # Convert symbol to ccxt format if needed
            symbol = self._normalize_symbol(symbol)

            # Sleep to respect rate limits
            await self._sleep_if_needed(0.1)

            # Fetch with exponential backoff on network errors
            max_retries = 5
            for attempt in range(max_retries):
                try:
                    ticker = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: self.exchange.fetch_ticker(symbol)
                    )
                    self._circuit_breaker.record_success()
                    logger.debug(f"Fetched ticker for {symbol}: {ticker}")
                    return ticker
                except ccxt.NetworkError as e:
                    self._circuit_breaker.record_failure()
                    if attempt < max_retries - 1:
                        delay = self._exponential_backoff(attempt)
                        logger.warning(f"Network error fetching {symbol}: {e}. Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"Max retries ({max_retries}) exceeded for {symbol}: {e}")
                        raise
                except ccxt.ExchangeError as e:
                    self._circuit_breaker.record_failure()
                    if attempt < max_retries - 1:
                        delay = self._exponential_backoff(attempt)
                        logger.warning(f"Exchange error fetching {symbol}: {e}. Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"Max retries ({max_retries}) exceeded for {symbol}: {e}")
                        raise
                except Exception as e:
                    self._circuit_breaker.record_failure()
                    if attempt < max_retries - 1:
                        delay = self._exponential_backoff(attempt)
                        logger.warning(f"Unexpected error fetching {symbol}: {e}. Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"Max retries ({max_retries}) exceeded for {symbol}: {e}")
                        raise

        except RuntimeError as e:
            raise

    async def fetch_orderbook(self, symbol: str, limit: int = 20) -> dict:
        """
        Fetch orderbook data for a symbol.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT')
            limit: Number of orderbook levels to fetch (default 20)

        Returns:
            Dictionary with orderbook data
        """
        if not self.exchange:
            raise RuntimeError("Exchange not initialized")

        # Check circuit breaker
        if self._circuit_breaker.is_open:
            raise CircuitOpenError(
                f"Circuit breaker is open. Reopening in {self._circuit_breaker._open_until - time.time():.1f}s"
            )

        try:
            # Convert symbol to ccxt format if needed
            symbol = self._normalize_symbol(symbol)

            # Sleep to respect rate limits
            await self._sleep_if_needed(0.1)

            # Fetch with exponential backoff on network errors
            max_retries = 5
            for attempt in range(max_retries):
                try:
                    orderbook = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: self.exchange.fetch_order_book(symbol, limit)
                    )
                    self._circuit_breaker.record_success()
                    logger.debug(f"Fetched orderbook for {symbol}: {len(orderbook)} levels")
                    return orderbook
                except ccxt.NetworkError as e:
                    self._circuit_breaker.record_failure()
                    if attempt < max_retries - 1:
                        delay = self._exponential_backoff(attempt)
                        logger.warning(f"Network error fetching orderbook for {symbol}: {e}. Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"Max retries ({max_retries}) exceeded for {symbol}: {e}")
                        raise
                except ccxt.ExchangeError as e:
                    self._circuit_breaker.record_failure()
                    if attempt < max_retries - 1:
                        delay = self._exponential_backoff(attempt)
                        logger.warning(f"Exchange error fetching orderbook for {symbol}: {e}. Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"Max retries ({max_retries}) exceeded for {symbol}: {e}")
                        raise
                except Exception as e:
                    self._circuit_breaker.record_failure()
                    if attempt < max_retries - 1:
                        delay = self._exponential_backoff(attempt)
                        logger.warning(f"Unexpected error fetching orderbook for {symbol}: {e}. Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"Max retries ({max_retries}) exceeded for {symbol}: {e}")
                        raise

        except RuntimeError as e:
            raise

        except Exception as e:
            logger.error(f"Unexpected error in fetch_orderbook: {e}")
            raise

    def _is_execution_dry_run(self) -> bool:
        """True when paper dry-run must not call private create_order."""
        import os

        flag = getattr(self, "execution_dry_run", None)
        if flag is True:
            return True
        if isinstance(flag, str) and flag.strip().lower() in ("1", "true", "yes", "on"):
            return True
        env = str(os.environ.get("EXECUTION_DRY_RUN", "") or "").strip().lower()
        return env in ("1", "true", "yes", "on")

    def _simulated_dry_run_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        price: Optional[float],
        size: float,
        client_order_id: Optional[str] = None,
    ) -> dict:
        """Local simulated fill for execution_dry_run (no exchange private API)."""
        symbol = self._normalize_symbol(symbol)
        side_l = str(side).lower()
        order_type_l = str(order_type).lower()
        exec_price = float(price) if price is not None else 0.0
        order_id = f"dryrun-{int(time.time() * 1000)}"
        logger.info(
            "execution_dry_run: simulated %s %s %s size=%s @ %s (no create_order)",
            order_type_l,
            side_l,
            symbol,
            size,
            exec_price or "mkt",
        )
        return {
            "id": order_id,
            "clientOrderId": client_order_id,
            "symbol": symbol,
            "side": side_l.upper(),
            "type": order_type_l.upper(),
            "price": exec_price if exec_price else None,
            "amount": size,
            "filled": size,
            "status": "closed",
            "timestamp": int(time.time() * 1000),
            "info": {"dry_run": True},
        }

    async def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        price: Optional[float],
        size: float,
        client_order_id: Optional[str] = None
    ) -> dict:
        """
        Place an order on Binance exchange.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT')
            side: Order side ('buy' or 'sell')
            order_type: Order type ('market', 'limit', 'stop_loss_limit', etc.)
            price: Limit price (None for market orders)
            size: Order size/quantity
            client_order_id: Optional client order ID

        Returns:
            Dictionary with order information
        """
        if self._is_execution_dry_run():
            return self._simulated_dry_run_order(
                symbol, side, order_type, price, size, client_order_id
            )

        if not self.exchange:
            raise RuntimeError("Exchange not initialized")

        # Check circuit breaker
        if self._circuit_breaker.is_open:
            raise CircuitOpenError(
                f"Circuit breaker is open. Reopening in {self._circuit_breaker._open_until - time.time():.1f}s"
            )

        try:
            # Convert symbol to ccxt format if needed
            symbol = self._normalize_symbol(symbol)

            # Sleep to respect rate limits
            await self._sleep_if_needed(0.2)

            order = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.exchange.create_order(
                    symbol=symbol,
                    type=order_type,
                    side=side,
                    amount=size,
                    price=price
                )
            )

            self._circuit_breaker.record_success()
            logger.debug(f"Order placed: {order}")
            return order

        except ccxt.AuthenticationError as e:
            self._circuit_breaker.record_failure()
            logger.error(f"Authentication error placing order: {e}")
            raise
        except ccxt.NetworkError as e:
            self._circuit_breaker.record_failure()
            logger.error(f"Network error placing order: {e}")
            raise
        except ccxt.InvalidOrder as e:
            self._circuit_breaker.record_failure()
            logger.error(f"Invalid order: {e}")
            raise
        except ccxt.ExchangeError as e:
            self._circuit_breaker.record_failure()
            logger.error(f"Exchange error placing order: {e}")
            raise
        except Exception as e:
            self._circuit_breaker.record_failure()
            logger.error(f"Unexpected error placing order: {e}")
            raise

    async def fetch_ohlcv(
        self,
        symbol: str,
        timeframe: str = "1h",
        limit: int = 100
    ) -> list[list]:
        """
        Fetch OHLCV (Open, High, Low, Close, Volume) candlestick data.

        Args:
            symbol: Trading pair symbol (e.g., 'BTC/USDT')
            timeframe: Candlestick timeframe ('1m', '5m', '15m', '1h', '4h', '1d', etc.)
            limit: Number of candles to fetch (default 100)

        Returns:
            List of [timestamp, open, high, low, close, volume] candles
        """
        if not self.exchange:
            raise RuntimeError("Exchange not initialized")

        # Check circuit breaker
        if self._circuit_breaker.is_open:
            raise CircuitOpenError(
                f"Circuit breaker is open. Reopening in {self._circuit_breaker._open_until - time.time():.1f}s"
            )

        # Check cache first (symbol, timeframe) unless TTL disabled (soak realism)
        cache = get_cache()
        use_cache = self._ohlcv_cache_ttl_seconds > 0
        if use_cache:
            cached_data = cache.get(symbol, timeframe)
            if cached_data is not None:
                logger.debug(f"Cache hit for {symbol}/{timeframe}")
                return cached_data

        try:
            # Convert symbol to ccxt format if needed
            symbol = self._normalize_symbol(symbol)

            # Sleep to respect rate limits
            await self._sleep_if_needed(0.1)

            # Fetch with exponential backoff on network errors
            max_retries = 5
            result = []
            fetch_timeout = ClientTimeout(total=self._ohlcv_fetch_timeout_seconds)
            for attempt in range(max_retries):
                try:
                    # Use direct HTTP request to Binance Futures public API for reliable recent data
                    if self.use_public_only:
                        # Public futures API endpoint
                        url = f"https://fapi.binance.com/fapi/v1/klines?symbol={symbol}&interval={timeframe}&limit={limit}"
                        timeout = fetch_timeout
                        try:
                            async with aiohttp.ClientSession(timeout=timeout) as session:
                                async with session.get(url) as resp:
                                    if resp.status == 200:
                                        data = await resp.json()
                                    else:
                                        raise Exception(f"API returned status {resp.status}")
                        except asyncio.TimeoutError:
                            logger.warning(f"Timeout fetching OHLCV for {symbol}. Using cached data.")
                            data = []
                        except aiohttp.ClientError as e:
                            logger.warning(f"HTTP error fetching OHLCV for {symbol}: {e}. Using cached data.")
                            data = []
                    else:
                        # Use ccxt for authenticated requests
                        ohlcv = await asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda: self.exchange.fetch_ohlcv(symbol, timeframe, limit)
                        )
                        data = ohlcv

                    # Convert to list of lists for consistency
                    for candle in data:
                        # Binance returns timestamp in milliseconds, convert to seconds
                        timestamp_sec = candle[0] / 1000.0 if candle[0] > 1e12 else candle[0]
                        result.append([
                            timestamp_sec,  # timestamp (seconds)
                            float(candle[1]),  # open
                            float(candle[2]),  # high
                            float(candle[3]),  # low
                            float(candle[4]),  # close
                            float(candle[5])   # volume
                        ])

                    logger.debug(f"Fetched {len(result)} OHLCV candles for {symbol}")

                    if use_cache:
                        cache.set(symbol, timeframe, result)

                    try:
                        from trading_bot.soak_bar_recorder import append_rows

                        append_rows(symbol, timeframe, result)
                    except Exception:
                        pass

                    return result

                except Exception as e:
                    self._circuit_breaker.record_failure()
                    if attempt < max_retries - 1:
                        delay = self._exponential_backoff(attempt)
                        logger.warning(f"Error fetching OHLCV for {symbol}: {e}. Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"Max retries ({max_retries}) exceeded for {symbol}: {e}")
                        raise

                except ccxt.NetworkError as e:
                    self._circuit_breaker.record_failure()
                    if attempt < max_retries - 1:
                        delay = self._exponential_backoff(attempt)
                        logger.warning(f"Network error fetching OHLCV for {symbol}: {e}. Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"Max retries ({max_retries}) exceeded for {symbol}: {e}")
                        raise
                except ccxt.ExchangeError as e:
                    self._circuit_breaker.record_failure()
                    if attempt < max_retries - 1:
                        delay = self._exponential_backoff(attempt)
                        logger.warning(f"Exchange error fetching OHLCV for {symbol}: {e}. Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"Max retries ({max_retries}) exceeded for {symbol}: {e}")
                        raise
                except Exception as e:
                    self._circuit_breaker.record_failure()
                    if attempt < max_retries - 1:
                        delay = self._exponential_backoff(attempt)
                        logger.warning(f"Unexpected error fetching OHLCV for {symbol}: {e}. Retrying in {delay:.1f}s...")
                        await asyncio.sleep(delay)
                    else:
                        logger.error(f"Max retries ({max_retries}) exceeded for {symbol}: {e}")
                        raise

        except RuntimeError as e:
            raise
        except Exception as e:
            logger.error(f"Unexpected error fetching OHLCV: {e}")
            raise

    async def get_balance(self) -> float:
        """
        Fetch account balance from Binance.

        Returns:
            Total USDT balance (free + used) as float

        Raises:
            RuntimeError: If exchange not initialized
        """
        if not self.exchange:
            raise RuntimeError("Exchange not initialized")

        # Check circuit breaker
        if self._circuit_breaker.is_open:
            raise CircuitOpenError(
                f"Circuit breaker is open. Reopening in {self._circuit_breaker._open_until - time.time():.1f}s"
            )

        try:
            # Public-only mode: return default balance (simulated)
            if self.use_public_only:
                logger.warning("Public-only mode: returning simulated balance of 10000.0 USDT")
                return 10000.0

            # Use ccxt to fetch balance
            balance = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.exchange.fetch_balance()
            )

            # Get USDT balance (free + used)
            usdt_balance = balance.get('total', {}).get('USDT', 0.0)

            logger.debug(f"Fetched balance: {usdt_balance} USDT")
            return float(usdt_balance)

        except ccxt.AuthenticationError as e:
            self._circuit_breaker.record_failure()
            logger.error(f"Authentication error fetching balance: {e}")
            if self.use_testnet:
                logger.warning("Testnet mode without API keys: returning simulated balance")
                return 10000.0
            raise
        except ccxt.NetworkError as e:
            self._circuit_breaker.record_failure()
            logger.error(f"Network error fetching balance: {e}")
            raise
        except Exception as e:
            self._circuit_breaker.record_failure()
            logger.error(f"Unexpected error fetching balance: {e}")
            raise

    async def fetch_order_status(self, order_id: str, symbol: str) -> dict:
        """
        Fetch current status of an order from Binance.

        Args:
            order_id: Order ID from exchange
            symbol: Trading pair symbol

        Returns:
            Order status dict with 'status', 'filled', 'price' keys
        """
        if not self.exchange:
            raise RuntimeError("Exchange not initialized")

        # Check circuit breaker
        if self._circuit_breaker.is_open:
            raise CircuitOpenError(
                f"Circuit breaker is open. Reopening in {self._circuit_breaker._open_until - time.time():.1f}s"
            )

        try:
            # Use ccxt fetch_order method
            order = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.exchange.fetch_order(str(order_id), symbol)
            )

            self._circuit_breaker.record_success()
            return {
                'status': order.get('status'),
                'filled': order.get('filled', 0),
                'price': order.get('priceAvg', order.get('price', 0)),
                'type': order.get('type'),
            }
        except ccxt.OrderNotFound:
            logger.warning(f"Order {order_id} not found for {symbol}")
            return {'status': 'canceled', 'filled': 0, 'price': 0}
        except Exception as e:
            self._circuit_breaker.record_failure()
            logger.error(f"Error fetching order status for {order_id}: {e}")
            return {'status': 'canceled', 'filled': 0, 'price': 0}


class MockConnector(ExchangeConnector):
    """
    Mock connector for paper trading/testing without real API keys.
    Simulates all exchange operations with realistic behavior.
    """

    def __init__(
        self,
        initial_balance: float = 10000.0,
        fee_rate: float = 0.0006,  # 0.06% Binance Futures maker/taker fee
        *,
        ohlcv_cache_ttl_seconds: float = 0.0,
        ohlcv_fetch_timeout_seconds: float = 30.0,
    ):
        """
        Initialize MockConnector.

        Args:
            initial_balance: Starting USDT balance
            fee_rate: Fee rate per trade (default 0.06%)
        """
        self.initial_balance = initial_balance
        self.fee_rate = fee_rate
        self._ohlcv_cache_ttl_seconds = float(ohlcv_cache_ttl_seconds)
        self._ohlcv_fetch_timeout_seconds = max(1.0, float(ohlcv_fetch_timeout_seconds))
        self._balance = initial_balance
        self._orders: dict[int, dict] = {}  # Track mock orders
        self._order_counter = 0
        self._price_history: dict[str, list[float]] = {}  # Mock price history
        self._current_prices: dict[str, float] = {}  # Current mock prices
        self._replay_mode: bool = False
        self._replay_ohlcv: dict[str, list] = {}  # symbol -> OHLCV rows for historical replay
        self._replay_bar: Optional[dict] = None  # {close, high, low, timestamp} for bar-time exits
        self._last_update = time.time()
        # Initialize exchange as None - MockConnector uses direct HTTP calls
        self.exchange = None
        # Position lock for thread-safe position management
        self._position_lock: Optional[asyncio.Lock] = None
        logger.info("MockConnector initialized with balance: {:.2f} USDT".format(initial_balance))

    def enable_replay_mode(self, enabled: bool = True) -> None:
        """Use injected prices/OHLCV instead of live Binance API (historical replay)."""
        self._replay_mode = enabled

    def set_mock_price(self, symbol: str, price: float) -> None:
        """Set deterministic price for replay/exit tests."""
        self._current_prices[self._normalize_symbol(symbol)] = float(price)

    def set_replay_ohlcv(self, symbol: str, ohlcv_rows: list) -> None:
        """Inject OHLCV window returned by fetch_ohlcv in replay mode."""
        self._replay_ohlcv[self._normalize_symbol(symbol)] = ohlcv_rows

    def set_replay_bar_context(
        self,
        *,
        close: float,
        high: float,
        low: float,
        timestamp,
    ) -> None:
        """Set current replay bar OHLC + timestamp for bar-time exits and intrabar SL/TP."""
        from datetime import datetime, timezone

        if hasattr(timestamp, "to_pydatetime"):
            bar_ts = timestamp.to_pydatetime()
        elif isinstance(timestamp, datetime):
            bar_ts = timestamp
        else:
            bar_ts = datetime.now(timezone.utc)
        if bar_ts.tzinfo is None:
            bar_ts = bar_ts.replace(tzinfo=timezone.utc)
        self._replay_bar = {
            "close": float(close),
            "high": float(high),
            "low": float(low),
            "timestamp": bar_ts,
        }

    def get_replay_bar_timestamp(self):
        """Return bar timestamp for replay exits, or None outside replay."""
        if self._replay_bar:
            return self._replay_bar.get("timestamp")
        return None

    def get_replay_bar_ohlc(self) -> Optional[dict]:
        """Return current replay bar OHLC context, if set."""
        return self._replay_bar

    def _replay_price(self, symbol: str, fallback: float = 10000.0) -> float:
        return self._current_prices.get(symbol, fallback)

    def _update_mock_prices(self, symbols: list[str] = None) -> None:
        """Update mock prices with realistic volatility."""
        import random
        now = time.time()
        if now - self._last_update > 5:  # Update prices every 5 seconds
            self._last_update = now
            # Common crypto pairs with realistic price ranges
            price_data = {
                'BTCUSDT': 67500.0,
                'ETHUSDT': 3500.0,
                'BNBUSDT': 590.0,
                'SOLUSDT': 180.0,
                'XRPUSDT': 2.10,
                'ADAUSDT': 0.60,
                'DOGEUSDT': 0.16,
                'MATICUSDT': 1.05,
                'AVAXUSDT': 42.0,
                'LINKUSDT': 20.0,
            }
            for symbol in symbols or list(self._current_prices.keys()):
                if symbol in price_data:
                    base_price = price_data[symbol]
                    # Add realistic volatility (±3%)
                    volatility = base_price * 0.03 * random.uniform(0.5, 1.5)
                    new_price = base_price + random.uniform(-volatility, volatility)
                    self._current_prices[symbol] = max(0.01, new_price)
                elif symbol in self._current_prices:
                    # Keep existing prices with small drift
                    self._current_prices[symbol] *= random.uniform(0.997, 1.003)

    async def fetch_ticker(self, symbol: str) -> dict:
        """
        Fetch ticker data using real Binance public API prices.

        Uses real market data for accurate PnL calculations while keeping
        paper trading fast and API-key-free.
        """
        symbol = self._normalize_symbol(symbol)

        if self._replay_mode:
            price = self._replay_price(symbol, 10000.0)
            volume = 0.0
            change = 0.0
        else:
            # Fetch real price from Binance public API using direct HTTP call
            url = f"https://fapi.binance.com/fapi/v1/ticker/price?symbol={symbol}"
            timeout = ClientTimeout(total=10)
            try:
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get(url) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            price = float(data.get('price', 1000.0))
                            volume = 0.0
                            change = 0.0
                        else:
                            price = self._current_prices.get(symbol, 10000.0)
                            volume = 0.0
                            change = 0.0
            except asyncio.TimeoutError:
                logger.warning(f"Timeout fetching ticker for {symbol}. Using cached price.")
                price = self._current_prices.get(symbol, 10000.0)
                volume = 0.0
                change = 0.0
            except aiohttp.ClientError as e:
                logger.warning(f"HTTP error fetching ticker for {symbol}: {e}. Using cached price.")
                price = self._current_prices.get(symbol, 10000.0)
                volume = 0.0
                change = 0.0

        return {
            "symbol": symbol,
            "last": round(price, 2),
            "last_price": round(price, 2),
            "close": round(price, 2),
            "bid_price": round(price * 0.99995, 2),
            "ask_price": round(price * 1.00005, 2),
            "volume_24h": round(volume, 4),
            "quote_volume_24h": round(volume, 2),
            "price_change_percent": round(change, 2),
        }

    async def fetch_orderbook(self, symbol: str, limit: int = 20) -> dict:
        """
        Fetch orderbook data using real Binance public API prices.

        Uses real market data for accurate PnL calculations while keeping
        paper trading fast and API-key-free.
        """
        symbol = self._normalize_symbol(symbol)

        # Fetch real price from Binance public API using direct HTTP call
        url = f"https://fapi.binance.com/fapi/v1/ticker/price?symbol={symbol}"
        timeout = ClientTimeout(total=10)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        price = float(data.get('price', 10000.0))
                    else:
                        # Fallback to cached/mock data if API fails
                        price = self._current_prices.get(symbol, 10000.0)
        except asyncio.TimeoutError:
            logger.warning(f"Timeout fetching orderbook price for {symbol}. Using cached price.")
            price = self._current_prices.get(symbol, 10000.0)
        except aiohttp.ClientError as e:
            logger.warning(f"HTTP error fetching orderbook price for {symbol}: {e}. Using cached price.")
            price = self._current_prices.get(symbol, 10000.0)

        # Bids are prices below current price, in descending order (highest bid first)
        bids = [[round(price * (1 - i * 0.0001), 2), round(random.uniform(0.1, 10), 4)] for i in range(limit)]
        # Asks are prices above current price, in ascending order (lowest ask first)
        asks = [[round(price * (1 + i * 0.0001), 2), round(random.uniform(0.1, 10), 4)] for i in range(limit)]

        return {
            "symbol": symbol,
            "bids": bids,
            "asks": asks,
            "last_update": price
        }

    async def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        price: Optional[float],
        size: float,
        client_order_id: Optional[str] = None
    ) -> dict:
        """
        Place a mock order that fills instantly.

        Uses real market prices from Binance public API for accurate PnL tracking.
        Simulates realistic slippage and fees.
        """
        symbol = self._normalize_symbol(symbol)
        side = side.lower()
        order_type = order_type.lower()

        if self._replay_mode:
            current_price = price if price is not None else self._replay_price(symbol, 10000.0)
            execution_price = current_price
        else:
            url = f"https://fapi.binance.com/fapi/v1/ticker/price?symbol={symbol}"
            timeout = ClientTimeout(total=10)
            try:
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get(url) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            current_price = float(data.get('price', 10000.0))
                        else:
                            current_price = self._current_prices.get(symbol, 10000.0)
            except asyncio.TimeoutError:
                logger.warning(f"Timeout fetching place_order price for {symbol}. Using cached price.")
                current_price = self._current_prices.get(symbol, 10000.0)
            except aiohttp.ClientError as e:
                logger.warning(f"HTTP error fetching place_order price for {symbol}: {e}. Using cached price.")
                current_price = self._current_prices.get(symbol, 10000.0)

            if price is None:
                execution_price = current_price * random.uniform(0.9999, 1.0001)
            else:
                slippage = price * random.uniform(-0.0005, 0.0005)
                execution_price = price + slippage

        # Calculate fees
        fee = execution_price * size * self.fee_rate

        # PnL/balance tracked via RiskManager + exit_position in replay/paper paths.
        if not self._replay_mode:
            if side == 'buy':
                self._balance -= (execution_price * size + fee)
            else:  # sell
                self._balance += (execution_price * size - fee)

        # Create mock order
        self._order_counter += 1
        order_id = self._order_counter

        order = {
            'id': order_id,
            'clientOrderId': client_order_id,
            'symbol': symbol,
            'side': side.upper(),
            'type': order_type.upper(),
            'price': round(price, 2) if price else execution_price,
            'stopPrice': None,
            'timestamp': int(time.time() * 1000),
            'transactTime': int(time.time() * 1000),
            'origQty': str(size),
            'executedQty': str(size),
            'status': 'closed',  # Mock orders fill instantly
            'priceAvg': round(execution_price, 2),
            'fee': round(fee, 8),
            'feeAsset': 'USDT',
            'fills': [{
                'price': round(execution_price, 2),
                'qty': str(size),
                'commission': round(fee, 8),
                'commissionAsset': 'USDT'
            }],
        }

        # Store order for status tracking
        self._orders[order_id] = order

        logger.info(f"[MOCK] Order filled: {side.upper()} {size} {symbol} @ {execution_price:.2f} (fee: {fee:.6f} USDT)")
        return order

    async def fetch_order_status(self, order_id: str, symbol: str) -> dict:
        """
        Mock order status - always returns filled for existing orders.

        Args:
            order_id: Order ID
            symbol: Trading pair symbol

        Returns:
            Order status dict
        """
        # Mock orders fill instantly, so always return filled status
        order = self._orders.get(int(order_id))
        if order:
            return {
                'status': 'closed',
                'filled': float(order.get('origQty', 0)),
                'price': order.get('priceAvg', 0),
            }
        return {'status': 'canceled', 'filled': 0, 'price': 0}

    async def get_balance(self) -> float:
        """Get current simulated balance."""
        return self._balance

    def _normalize_symbol(self, symbol: str) -> str:
        """Normalize symbol format."""
        return _normalize_symbol(symbol)

    def get_balance_history(self) -> list[float]:
        """Get balance history for tracking."""
        return [self.initial_balance, self._balance]

    async def fetch_ohlcv(
        self,
        symbol: str,
        timeframe: str = "1m",
        limit: int = 120
    ) -> list[list]:
        """
        Fetch OHLCV data using real Binance public API.

        Uses real market data for accurate PnL calculations while keeping
        paper trading fast and API-key-free.

        Args:
            symbol: Trading pair symbol
            timeframe: Candle timeframe (1m, 5m, 15m, 1h, etc.)
            limit: Number of candles to fetch

        Returns:
            List of [timestamp, open, high, low, close, volume] candles
        """
        # Check cache first (symbol, timeframe); ignore poisoned empty entries
        cache = get_cache()
        cached_data = cache.get(symbol, timeframe)
        if cached_data:
            logger.debug(f"Cache hit for {symbol}/{timeframe}")
            return cached_data

        # Validate inputs
        if not symbol:
            raise ValueError("Symbol cannot be empty")
        if limit < 1 or limit > 1000:
            raise ValueError("Limit must be between 1 and 1000")
        valid_timeframes = {'1m', '3m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '8h', '12h', '1d', '3d', '1w', '1M'}
        if timeframe not in valid_timeframes:
            raise ValueError(f"Invalid timeframe: {timeframe}. Must be one of {valid_timeframes}")

        symbol = self._normalize_symbol(symbol)

        if self._replay_mode and symbol in self._replay_ohlcv:
            return self._replay_ohlcv[symbol][-limit:]

        # Fetch real OHLCV data from Binance public API using direct HTTP call
        data = []
        max_attempts = 3
        url = f"https://fapi.binance.com/fapi/v1/klines?symbol={symbol}&interval={timeframe}&limit={limit}"
        for attempt in range(1, max_attempts + 1):
            try:
                timeout = ClientTimeout(total=10)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get(url) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            break
                        if resp.status == 400:
                            raise ValueError(f"Invalid symbol or parameters for {symbol}")
                        logger.warning(
                            f"Binance API returned status {resp.status} for {symbol} "
                            f"(attempt {attempt}/{max_attempts})"
                        )
            except asyncio.TimeoutError:
                logger.warning(
                    f"Timeout fetching OHLCV for {symbol} "
                    f"(attempt {attempt}/{max_attempts})"
                )
            except aiohttp.ClientError as e:
                logger.warning(
                    f"HTTP error fetching OHLCV for {symbol}: {e} "
                    f"(attempt {attempt}/{max_attempts})"
                )
            except ValueError:
                raise
            except Exception as e:
                logger.warning(
                    f"Unexpected error fetching OHLCV for {symbol}: {e} "
                    f"(attempt {attempt}/{max_attempts})"
                )
            if attempt < max_attempts:
                await asyncio.sleep(0.5 * (2 ** (attempt - 1)) + random.uniform(0, 0.25))
        if not data:
            logger.warning(f"OHLCV fetch exhausted retries for {symbol}; using cache fallback.")

        # Convert to list of lists for consistency
        result = []
        for candle in data:
            # Binance returns timestamp in milliseconds, convert to seconds
            timestamp_sec = candle[0] / 1000.0 if candle[0] > 1e12 else candle[0]
            result.append([
                timestamp_sec,  # timestamp (seconds)
                float(candle[1]),  # open
                float(candle[2]),  # high
                float(candle[3]),  # low
                float(candle[4]),  # close
                float(candle[5])   # volume
            ])

        if not result:
            stale = cache.get(symbol, timeframe)
            if stale:
                logger.debug(f"Returning stale OHLCV cache for {symbol}/{timeframe}")
                return stale
            return []

        cache.set(symbol, timeframe, result)
        if not self._replay_mode:
            try:
                from trading_bot.soak_bar_recorder import append_rows

                append_rows(symbol, timeframe, result)
            except Exception:
                pass
        return result

    def notify_position_update(self, symbol: str, side: str, size: float, price: float) -> None:
        """
        Notify MockConnector of position update.

        Args:
            symbol: Trading symbol
            side: "long" or "short"
            size: Position size
            price: Entry price
        """
        # MockConnector doesn't need to track positions - engine does that
        pass

    def notify_position_remove(self, symbol: str) -> None:
        """
        Notify MockConnector of position removal.

        Args:
            symbol: Trading symbol
        """
        # MockConnector doesn't need to track positions - engine does that
        pass


class BinanceTickerWebSocket:
    """Minimal WebSocket client for ticker updates only."""

    def __init__(self, symbols: list[str], reconnect_delay: float = 5.0, max_reconnect_attempts: int = 10):
        if not WEBSOCKETS_AVAILABLE:
            raise RuntimeError("websockets not installed. pip install websockets")
        self.symbols = [s.upper().replace('/', '') for s in symbols]
        self.reconnect_delay = reconnect_delay
        self.max_reconnect_attempts = max_reconnect_attempts
        self._ws = None
        self._running = False
        self._callbacks = []
        self._reconnect_attempts = 0
        streams = [f"{s}@ticker" for s in self.symbols]
        self._url = f"wss://fstream.binance.com/ws/{'/'.join(streams)}"

    def on_ticker(self, callback):
        self._callbacks.append(callback)

    async def start(self):
        self._running = True
        while self._running:
            try:
                self._ws = await websockets.connect(self._url)
                self._reconnect_attempts = 0  # Reset on successful connect
                async for msg in self._ws:
                    if not self._running:
                        break
                    data = __import__('json').loads(msg)
                    if data.get('e') == '24hrTicker':
                        payload = {
                            'symbol': data['s'].upper(),
                            'last_price': float(data['c']),
                            'bid_price': float(data['b']),
                            'ask_price': float(data['a']),
                            'volume_24h': float(data['v']),
                            'price_change_pct': float(data['P']),
                        }
                        for cb in self._callbacks:
                            try:
                                if __import__('asyncio').iscoroutinefunction(cb):
                                    await cb(payload)
                                else:
                                    cb(payload)
                            except Exception as e:
                                logger.warning(f"Callback error: {e}")
            except websockets.exceptions.ConnectionClosed as e:
                logger.warning(f"WebSocket connection closed: {e}")
                if self._running:
                    await self._handle_reconnect()
            except Exception as e:
                logger.warning(f"WebSocket error: {e}")
                if self._running:
                    await self._handle_reconnect()
            finally:
                # Ensure connection is closed before reconnecting
                if self._ws:
                    try:
                        await self._ws.close()
                    except Exception:
                        pass
                    self._ws = None

    async def _handle_reconnect(self) -> None:
        """Handle reconnection with exponential backoff."""
        self._reconnect_attempts += 1
        if self._reconnect_attempts > self.max_reconnect_attempts:
            logger.error(f"Max reconnection attempts ({self.max_reconnect_attempts}) exceeded. Stopping WebSocket.")
            self._running = False
            return

        # Exponential backoff with jitter: base * 2^(attempt-1) + random(0, 1)
        import random
        delay = min(
            self.reconnect_delay * (2 ** (self._reconnect_attempts - 1)),
            30.0  # Cap at 30 seconds
        )
        delay += random.uniform(0, 0.5)  # Add jitter
        logger.info(f"WebSocket reconnection attempt {self._reconnect_attempts}/{self.max_reconnect_attempts} in {delay:.1f}s")
        await asyncio.sleep(delay)

    async def stop(self):
        self._running = False
        if self._ws:
            await self._ws.close()
