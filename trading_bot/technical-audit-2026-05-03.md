---
name: crypto-trading-bot-technical-audit-2026-05-03
description: Comprehensive technical audit of crypto trading bot - critical race conditions, async/concurrency bugs, structural issues
type: reference
---

# Technical Audit Report - Crypto Trading Bot
**Date:** 2026-05-03

## Executive Summary

Single-process local crypto trading bot with three execution paths: live/paper trading (async), vectorized backtesting, and simple backtesting. Significant structural issues, race conditions, and async/concurrency bugs that would impact live trading reliability.

---

## 1. CRITICAL: Race Conditions and Async/Concurrency Issues

### 1.1 PositionManager: Async Lock with Sync Context Manager

**File:** `trading_bot/position_manager.py`

```python
async def add_position(self, position: Position) -> None:
    async with self._positions_lock:  # BUG: asyncio.Lock used with sync threading.Lock
        self._positions[position.symbol] = position
```

**Problem:** `_positions_lock` is a `threading.Lock()` but used with `async with`. This will raise `RuntimeError: cannot be used with 'async with' statement`.

**Impact:** Position management will crash when `add_position()` is called.

---

### 1.2 PositionManager: Same Bug in `remove_position()`

**File:** `trading_bot/position_manager.py`

```python
async def remove_position(self, symbol: str) -> None:
    async with self._positions_lock:  # Same bug
        if symbol in self._positions:
            del self._positions[symbol]
```

---

### 1.3 ExecutionEngine: Race Condition in Position Updates

**File:** `trading_bot/execution.py`

```python
async def update_position_price(self, symbol: str, price: float) -> None:
    """Update position price - NOT THREAD SAFE"""
    # BUG: No lock protection during position lookup and update
    if symbol in self._positions:
        position = self._positions[symbol]
        position.update_price(price)  # Concurrent access possible
```

**Problem:** `_positions_lock` exists but is not used during price updates. WebSocket ticker updates can occur concurrently with position checks.

**Impact:** Race condition when multiple WebSocket updates arrive simultaneously.

---

### 1.4 RiskManager: Async Lock with Sync Context Manager

**File:** `trading_bot/risk_manager.py`

```python
async def remove_position(self, symbol: str) -> None:
    async with self._positions_lock:  # BUG: Same pattern as PositionManager
        if symbol in self._positions:
            del self._positions[symbol]
```

**Problem:** `_positions_lock` is a `threading.Lock()` but used with `async with`.

---

## 2. STRUCTURAL PROBLEMS

### 2.1 Duplicate Regime Detection Logic

**Files:** `trading_bot/strategy_manager.py`, `trading_bot/strategies/helpers/vectorized_runner.py`, `trading_bot/regime.py`

**Actual Differences:**
- `strategy_manager.py`: Hardcodes `252 * 24 * 4` (15m), doesn't use interval_map
- `vectorized_runner.py`: Has interval_map but uses different threshold values (0.2/0.4 vs 0.15/0.35)
- `regime.py`: Correct implementation with proper annualization

**Impact:** Code duplication makes maintenance difficult. If regime logic needs updating, all three locations must be changed.

---

### 2.2 Signal Processor: Inefficient OHLCV Fetching

**File:** `trading_bot/signal_processor.py`

```python
for symbol in symbols_to_analyze:
    symbol_data = await self.connector.fetch_ohlcv(symbol, config.timeframe)
    symbol_df = pd.DataFrame(symbol_data, columns=[...])
    # ... process each symbol individually
```

**Problem:** Fetches OHLCV data for each symbol in a separate API call. For a watchlist of 10 symbols, this means 10 sequential API calls per signal generation cycle.

**Impact:** Signal generation latency scales linearly with watchlist size. For 10 symbols at 15m interval, this could add 2-5 seconds of latency.

---

### 2.3 Engine: Mixed Async/Sync Patterns

**File:** `trading_bot/engine.py`

```python
async def run(self) -> None:
    """Main bot loop"""
    while self._running:
        # Fetch OHLCV (async)
        ohlcv_data = await self.connector.fetch_ohlcv(...)
        
        # Process signals (sync strategy)
        signals = await self.strategy.generate_signals(...)
        
        # Execute trades (async)
        await self.execution_engine.execute_signals(signals)
        
        # Sleep (async)
        await asyncio.sleep(self._market_data_interval)
```

**Problem:** The engine mixes async and sync code without clear boundaries. Strategy generation is marked as `async` but may not need to be.

**Impact:** Makes it difficult to reason about execution flow and potential blocking operations.

---

## 3. DUPLICATED CODE

### 3.1 Position Management in Multiple Classes

**Files:**
- `trading_bot/execution.py`: `self._positions: dict[str, Position]`
- `trading_bot/position_manager.py`: `self._positions: dict[str, Position]`
- `trading_bot/risk_manager.py`: `self._positions: dict[str, Position]`

**Problem:** Three separate classes maintain position dictionaries with overlapping functionality.

**Impact:** State inconsistency risk. If `execution.py` updates a position but `position_manager.py` doesn't know about it, PnL calculations will be wrong.

---

### 3.2 Signal Deduplication Logic

**File:** `trading_bot/execution.py`

```python
# Deduplicate: keep only ONE signal per symbol, prefer LONG over SHORT
seen_symbols: dict[str, Signal] = {}
for signal in signals:
    if signal.symbol not in seen_symbols:
        seen_symbols[signal.symbol] = signal
    elif signal.side == "long" and seen_symbols[signal.symbol].side == "short":
        seen_symbols[signal.symbol] = signal
```

**Problem:** This deduplication logic is also present in `strategy_manager.py` with nearly identical implementation.

---

## 4. PERFORMANCE BOTTLENECKS

### 4.1 Vectorized Runner: Still Uses Python Loops

**File:** `trading_bot/strategies/helpers/vectorized_runner.py`

```python
for i, signal in enumerate(sorted_signals):
    if open_position is None:
        # Open position logic
    else:
        # Close position logic
```

**Problem:** Despite being called "vectorized", the trade execution loop still uses Python iteration. True vectorization would use pandas operations for the entire backtest.

**Impact:** Backtest performance is O(n) with Python loop overhead instead of O(n) with vectorized operations. For 365 days of 15m data (17,520 candles), this adds significant latency.

---

### 4.2 Data Loading: No Caching

**File:** `trading_bot/data_loader.py`

```python
def load(self, symbol: str, interval: str, ...) -> pd.DataFrame:
    # Always reads from CSV, no caching
    df = pd.read_csv(csv_path)
```

**Problem:** Every backtest run reads the entire CSV file from disk. No in-memory caching between runs.

**Impact:** For large datasets (365 days of 15m data = ~17,520 rows), this adds 1-2 seconds of I/O latency per backtest.

---

## 5. MAINTAINABILITY RISKS

### 5.1 Config Validation: Incomplete

**File:** `trading_bot/config.py`

```python
def validate(self) -> bool:
    """Validate configuration"""
    # Checks for required fields
    if not self.EXCHANGE_TYPE:
        raise ValueError("EXCHANGE_TYPE is required")
    
    # Missing: validation for strategy weights, risk parameters
```

**Problem:** Config validation only checks for basic required fields. No validation for:
- Strategy weight sums to 1.0
- Risk percentage bounds (0-100%)
- Position size limits
- Fee rate validity

**Impact:** Runtime errors when invalid config values are used.

---

### 5.2 Error Handling: Inconsistent

**File:** `trading_bot/connector.py`

```python
async def fetch_ohlcv(self, symbol: str, interval: str) -> list:
    try:
        # API call
        data = await self._fetch_from_api(symbol, interval)
        return data
    except Exception as e:
        logger.error(f"Error fetching OHLCV: {e}")
        raise  # Re-raises original exception
```

**Problem:** Exceptions are logged but re-raised without context. Callers cannot distinguish between:
- Network timeout
- API rate limit
- Invalid symbol
- Connection refused

**Impact:** Error handling code must parse error messages or use try/except blocks for every possible failure mode.

---

### 5.3 Logging: Mixed Usage

**File:** `trading_bot/logger.py`

```python
def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        # Setup handlers
        ...
    return logger
```

**Problem:** Logger setup is lazy (first-call initialization). If multiple modules call `get_logger()` before handlers are set up, the first call may not configure handlers correctly.

**Impact:** Inconsistent logging behavior across modules. Some logs may go to stderr, others to file.

---

## 6. LIVE TRADING RELIABILITY ISSUES

### 6.1 WebSocket Reconnection: No Backoff

**File:** `trading_bot/websocket.py`

```python
async def start(self) -> None:
    while self._running:
        try:
            await self._ws.connect()
        except Exception as e:
            logger.error(f"WebSocket error: {e}")
            # No backoff, immediately retries
```

**Problem:** On WebSocket disconnection, the code immediately retries without exponential backoff. This can cause:
- API rate limit exhaustion
- CPU spinning in tight loop
- Network congestion

**Impact:** Bot may be rate-limited by exchange during network issues.

---

### 6.2 Position Sizing: No Minimum Check

**File:** `trading_bot/risk_manager.py`

```python
def calculate_position_size(self, signal: Signal, price: float) -> float:
    risk_amount = self.balance * self.risk_percentage / 100
    position_size = risk_amount / price
    return position_size
```

**Problem:** No minimum position size check. For high-priced assets (e.g., BTC at $60,000), a 1% risk on $1,000 balance would result in 0.000167 BTC, which may be below exchange minimum order size.

**Impact:** Orders may fail at execution time due to size constraints.

---

### 6.3 Take Profit/Stop Loss: No Validation

**File:** `trading_bot/models.py`

```python
def check_tp_hit(self, price: float) -> bool:
    if self.take_profit is None:
        return False
    return self.side == "long" and price >= self.take_profit
```

**Problem:** No validation that take_profit is above entry price for long positions (or below for short). Invalid TP/SL levels can be set without warning.

**Impact:** Positions may never exit if TP/SL levels are invalid.

---

## 7. SPECIFIC CODE ISSUES

### 7.1 Type Hints: Inconsistent

**File:** `trading_bot/models.py`

```python
@dataclass
class Signal:
    symbol: str
    timestamp: Any  # Should be datetime
    price: float
    side: Literal["long", "short"]
```

**Problem:** `timestamp: Any` instead of `datetime`. Makes it easy to pass incorrect types.

---

### 7.2 Magic Numbers

**File:** `trading_bot/regime.py`

```python
if volatility < 0.2:  # Magic number
    vol_state = 'low'
elif volatility < 0.4:  # Magic number
    vol_state = 'medium'
```

**Problem:** Threshold values (0.2, 0.4, 2.0, 1.0) are hardcoded without explanation.

**Impact:** Difficult to tune regime detection for different market conditions.

---

### 7.3 Unused Variables

**File:** `trading_bot/engine.py`

```python
async def run(self) -> None:
    while self._running:
        current_time = asyncio.get_event_loop().time()
        # current_time is never used
```

**Problem:** Variable is assigned but never used. Likely a copy-paste error.

---

## 8. SUMMARY OF CRITICAL FINDINGS

| Issue | Severity | File | Line |
|-------|----------|------|------|
| Async lock with sync context manager | CRITICAL | position_manager.py | ~48 |
| Async lock with sync context manager | CRITICAL | risk_manager.py | ~100 |
| Race condition in position updates | HIGH | execution.py | ~200 |
| WebSocket no backoff | HIGH | websocket.py | ~50 |
| Regime detection duplication | MEDIUM | strategy_manager.py, vectorized_runner.py, regime.py | ~200-300 |
| Config validation incomplete | MEDIUM | config.py | ~100-200 |
| Type hints inconsistent | LOW | models.py | ~50-100 |
| Magic numbers | LOW | regime.py | ~60-80 |

---

## 9. RECOMMENDATIONS (Single-Process Local Bot)

### Immediate Fixes (Before Live Trading):

1. **Fix async locks**: Replace `async with self._positions_lock` with `self._positions_lock.acquire()` / `release()` or use `asyncio.Lock()` instead of `threading.Lock()`.

2. **Add WebSocket backoff**: Implement exponential backoff (1s, 2s, 4s, 8s max) on reconnection.

3. **Add position size validation**: Check minimum order size before executing trades.

4. **Fix regime detection duplication**: Use centralized `regime.py` in all three locations.

### Medium-Term Improvements:

5. **Add config validation**: Validate strategy weights sum to 1.0, risk bounds, fee rates.

6. **Add WebSocket rate limiting**: Track API calls and respect exchange rate limits.

7. **Fix type hints**: Use `datetime` instead of `Any` for timestamps.

8. **Add logging context**: Include symbol, side, position size in all log messages.
