# Trading System Enhancement Plan: Regime-Aware Exits & Structure

## Executive Summary

**Goal**: Transform fixed-percentage SL/TP into dynamic, ATR-based, structure-aware exits while maintaining the world-class HMM regime detection infrastructure.

**Expected Impact**:
- Reduce stop-loss hit rate from 60% → <40%
- Improve average win size through ATR trailing
- Lower drawdown via aggressive sizing in weak regimes
- Maintain/increase profitability while improving risk-adjusted returns

---

## Phase 1: ATR-Based Dynamic SL/TP + Trailing (Highest Priority)

### 1.1 ATR Calculation Infrastructure

**File**: `trading_bot/strategies/helpers/atr_calculator.py` (NEW)

**Implementation**:
```python
def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate 14-period ATR on 15m timeframe."""
    high = df['high']
    low = df['low']
    close = df['close']

    tr1 = high - low
    tr2 = abs(high - close.shift())
    tr3 = abs(low - close.shift())
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean()
    return atr
```

**Integration Points**:
- Call from `vectorized_backtester.py` during backtest initialization
- Cache ATR values in DataFrame for O(1) lookup during trade execution
- Expose via `execution_helpers.py` for reuse

### 1.2 Regime-Specific ATR Multipliers

**Config Changes** (`config.yaml`):

```yaml
# ATR-based exit configuration (replaces fixed % tables)
atr_exits:
  enabled: true
  atr_period: 14

  # Bear/Weak Trend regimes (HIGH_WEAK_TREND, LOW_WEAK_TREND, etc.)
  bear_weak_trend:
    sl_atr_multiplier: 2.0      # 2.0x ATR stop-loss
    tp_atr_multiplier: 3.5      # 3.5x ATR take-profit (asymmetric R:R = 1:1.75)
    min_sl_pct: 0.03            # Floor: 3% minimum SL
    max_sl_pct: 0.15            # Cap: 15% maximum SL

  # Ranging regimes (HIGH_RANGING, LOW_RANGING, MEDIUM_RANGING)
  ranging:
    sl_atr_multiplier: 1.5      # 1.5x ATR (tighter for mean-reversion)
    tp_atr_multiplier: 2.5      # 2.5x ATR
    min_sl_pct: 0.02            # Floor: 2%
    max_sl_pct: 0.10            # Cap: 10%

  # Strong Trend regimes (HIGH_STRONG_TREND, LOW_STRONG_TREND)
  strong_trend:
    sl_atr_multiplier: 2.5      # 2.5x ATR (wider for trend following)
    tp_atr_multiplier: 5.0      # 5.0x ATR (let winners run)
    min_sl_pct: 0.04            # Floor: 4%
    max_sl_pct: 0.20            # Cap: 20%

  # Default fallback
  default:
    sl_atr_multiplier: 2.0
    tp_atr_multiplier: 3.5
    min_sl_pct: 0.03
    max_sl_pct: 0.15
```

**Implementation** (`execution_helpers.py`):

```python
def calculate_atr_based_sl_tp(
    current_price: float,
    atr: float,
    regime: str,
    position_side: str,  # 'long' or 'short'
    config: Config
) -> Tuple[float, float]:
    """Calculate SL/TP using ATR multipliers based on regime."""
    atr_config = config.ATR_EXITS

    # Determine regime category
    if 'weak_trend' in regime or 'bear' in regime.lower():
        regime_key = 'bear_weak_trend'
    elif 'ranging' in regime:
        regime_key = 'ranging'
    elif 'strong_trend' in regime:
        regime_key = 'strong_trend'
    else:
        regime_key = 'default'

    multipliers = atr_config[regime_key]
    sl_multiplier = multipliers['sl_atr_multiplier']
    tp_multiplier = multipliers['tp_atr_multiplier']

    # Calculate raw SL/TP distances
    sl_distance = atr * sl_multiplier
    tp_distance = atr * tp_multiplier

    # Apply floors/caps
    min_sl = current_price * multipliers['min_sl_pct']
    max_sl = current_price * multipliers['max_sl_pct']
    sl_distance = max(min_sl, min(sl_distance, max_sl))

    # Asymmetric R:R for longs vs shorts in bear regimes
    if position_side == 'short' and 'weak_trend' in regime:
        tp_distance *= 0.8  # Slightly tighter TP for shorts in bear

    return sl_distance, tp_distance
```

### 1.3 ATR Trailing Stop Implementation

**Config**:
```yaml
atr_trailing:
  enabled: true
  activation_profit_pct: 0.015      # Activate at 1.5% unrealized profit
  trail_atr_multiplier: 1.5         # Trail at 1.5x ATR distance
  chandelier_style: true            # Use highest high - (ATR * multiplier) for longs
  partial_scale_out: true           # Scale out 50% at 2x ATR, trail remainder
  scale_out_levels:
    - {atr_multiple: 2.0, position_pct: 0.50}
    - {atr_multiple: 3.0, position_pct: 0.25}
```

**Implementation** (`execution_helpers.py`):

```python
def check_atr_trailing_stop(
    position: Position,
    current_price: float,
    atr: float,
    config: Config
) -> Optional[float]:
    """Check if ATR trailing stop should trigger exit."""
    if not config.ATR_TRAILING['enabled']:
        return None

    unrealized_pnl_pct = (current_price - position.entry_price) / position.entry_price

    # Check activation threshold
    if unrealized_pnl_pct < config.ATR_TRAILING['activation_profit_pct']:
        return None

    # Calculate trail distance
    trail_distance = atr * config.ATR_TRAILING['trail_atr_multiplier']

    # Chandelier-style: trail from extreme
    if config.ATR_TRAILING['chandelier_style']:
        if position.side == 'long':
            trail_price = position.highest_price - trail_distance
        else:
            trail_price = position.lowest_price + trail_distance
    else:
        # Simple trailing from current price
        if position.side == 'long':
            trail_price = current_price - trail_distance
        else:
            trail_price = current_price + trail_distance

    # Check if price breached trail
    if position.side == 'long' and current_price <= trail_price:
        return trail_price
    elif position.side == 'short' and current_price >= trail_price:
        return trail_price

    return None
```

---

## Phase 2: Regime Multipliers & Short Bias

### 2.1 Aggressive Sizing in Weak Regimes

**Config Changes**:
```yaml
regime_multipliers:
  # Current values
  high_volatility: 0.7
  medium_volatility: 0.9
  low_volatility: 1.0
  strong_trend: 1.2
  weak_trend: 1.05
  ranging: 1.0

  # NEW: More aggressive weak regime sizing
  high_weak_trend: 0.45       # was 0.7 - cut size in bear weak trend
  high_ranging: 0.40          # was 0.7 - very conservative in high vol ranging
  low_weak_trend: 0.50        # dominant bear regime - moderate conservatism

  # Kelly fraction cap (prevent over-leverage)
  kelly_max_fraction: 0.25    # Cap Kelly at 25% of recommended size
```

**Implementation** (`execution_helpers.py`):

```python
def apply_regime_sizing_multiplier(
    base_size: float,
    regime: str,
    config: Config
) -> float:
    """Apply regime-specific sizing multiplier with Kelly cap."""
    multipliers = config.REGIME_MULTIPLIERS
    regime_multiplier = multipliers.get(regime, multipliers.get('default', 1.0))

    # Apply Kelly cap
    kelly_cap = config.REGIME_MULTIPLIERS['kelly_max_fraction']
    adjusted_size = base_size * regime_multiplier
    capped_size = min(adjusted_size, base_size * kelly_cap)

    return capped_size
```

### 2.2 Short Bias in Prolonged Bear HMM States

**Config**:
```yaml
short_bias:
  enabled: true
  bear_state_threshold: 3       # >3 consecutive bear HMM states triggers bias
  short_size_multiplier: 1.3    # Increase short position size by 30%
  long_size_multiplier: 0.6     # Reduce long position size by 40%
  confidence_boost: 0.05        # Boost short signal confidence by 5%
```

**Implementation** (`execution_helpers.py`):

```python
def apply_short_bias(
    signal: Dict,
    hmm_state_history: List[int],
    config: Config
) -> Dict:
    """Apply short bias if HMM detects prolonged bear market."""
    if not config.SHORT_BIAS['enabled']:
        return signal

    bear_state = 0  # Assuming state 0 = bear from HMM
    recent_states = hmm_state_history[-config.SHORT_BIAS['bear_state_threshold']:]

    if len(recent_states) >= config.SHORT_BIAS['bear_state_threshold']:
        if all(s == bear_state for s in recent_states):
            # Prolonged bear detected
            if signal['side'] == 'short':
                signal['position_size'] *= config.SHORT_BIAS['short_size_multiplier']
                signal['confidence'] = min(1.0, signal['confidence'] + config.SHORT_BIAS['confidence_boost'])
            elif signal['side'] == 'long':
                signal['position_size'] *= config.SHORT_BIAS['long_size_multiplier']

    return signal
```

---

## Phase 3: Lightweight SMC Proxies

### 3.1 Order Block Detection

**File**: `trading_bot/strategies/helpers/order_block_detector.py` (NEW)

**Implementation** (<50 LOC):
```python
def detect_order_blocks(
    df: pd.DataFrame,
    lookback: int = 20
) -> pd.DataFrame:
    """
    Detect order blocks: last bullish candle before strong bearish impulse (and vice versa).
    Returns DataFrame with 'bullish_ob' and 'bearish_ob' boolean columns.
    """
    df = df.copy()

    # Calculate candle body and impulse
    df['body'] = abs(df['close'] - df['open'])
    df['bullish'] = df['close'] > df['open']
    df['bearish'] = df['close'] < df['open']

    # Detect strong impulses (body > 1.5x average)
    avg_body = df['body'].rolling(20).mean()
    df['strong_bullish_impulse'] = (df['bullish']) & (df['body'] > avg_body * 1.5)
    df['strong_bearish_impulse'] = (df['bearish']) & (df['body'] > avg_body * 1.5)

    # Order block: candle before impulse
    df['bullish_ob'] = df['strong_bearish_impulse'].shift(-1) & df['bullish'].shift(-1)
    df['bearish_ob'] = df['strong_bullish_impulse'].shift(-1) & df['bearish'].shift(-1)

    return df
```

**Integration**:
- Use order block levels as dynamic support/resistance for entry filtering
- Place stops beyond order block levels for structure-based protection
- Add to `filter_signals()` to validate entries near order blocks

### 3.2 Liquidity Sweep Filter

**Implementation** (`execution_helpers.py`):

```python
def is_liquidity_sweep(
    df: pd.DataFrame,
    current_idx: int,
    lookback: int = 10
) -> bool:
    """
    Detect if price just wicked through recent swing low/high (false breakout).
    Returns True if signal should be ignored.
    """
    recent = df.iloc[max(0, current_idx-lookback):current_idx+1]

    swing_low = recent['low'].min()
    swing_high = recent['high'].max()

    current_candle = df.iloc[current_idx]

    # Check for wick through swing levels
    wick_below_swing = current_candle['low'] < swing_low * 0.998  # 0.2% buffer
    wick_above_swing = current_candle['high'] > swing_high * 1.002

    return wick_below_swing or wick_above_swing
```

### 3.3 Market Structure Filter (BOS/CHoCH)

**Implementation** (`execution_helpers.py`):

```python
def check_market_structure(
    df: pd.DataFrame,
    current_idx: int,
    signal_side: str
) -> bool:
    """
    Check if signal aligns with market structure.
    Longs only after bullish BOS/CHoCH; shorts after bearish.
    Returns True if signal passes filter.
    """
    if current_idx < 20:
        return True  # Not enough data

    recent = df.iloc[current_idx-20:current_idx]

    # Simple structure detection: higher highs + higher lows = bullish
    highs = recent['high'].values
    lows = recent['low'].values

    bullish_structure = (highs[-1] > highs[-5]) and (lows[-1] > lows[-5])
    bearish_structure = (highs[-1] < highs[-5]) and (lows[-1] < lows[-5])

    if signal_side == 'long' and not bullish_structure:
        return False
    if signal_side == 'short' and not bearish_structure:
        return False

    return True
```

---

## Phase 4: Backtest Experiments

### Variant A: Pure ATR Exits
- Replace all fixed % SL/TP tables with ATR-based calculation
- Keep current signal generation and filtering
- Expected: ↓ SL hit rate to <40%, ↑ avg win size

### Variant B: Order-Block Filter + Short Bias
- Add order block proximity filter to `filter_signals()`
- Implement HMM short bias multiplier
- Keep fixed % SL/TP (baseline)
- Expected: Fewer but higher-quality trades, better bear market performance

### Variant C: Combined + 1% Risk Cap
- ATR exits + order block filter + short bias
- Reduce `POSITION_MAX_RISK_PCT` from 3% to 1%
- Expected: Lower drawdown, higher Sharpe, slower equity curve growth

---

## Implementation Order

1. **Week 1**: Phase 1 (ATR infrastructure + SL/TP) + run Variant A
2. **Week 2**: Phase 2 (regime multipliers + short bias) + run Variant B
3. **Week 3**: Phase 3 (SMC proxies) + run Variant C
4. **Week 4**: Hyperparameter tuning + final validation

---

## Success Metrics

| Metric | Current | Target |
|--------|---------|--------|
| Stop-Loss Hit Rate | 60% | <40% |
| Win Rate | 42% | >45% |
| Profit Factor | ~1.0 | >1.3 |
| Max Drawdown | TBD | <15% |
| Trades per Day | ~0.28 | >0.5 |

---

## Open Questions

1. Should ATR be calculated on 15m or resampled from 1m for smoother values?
2. How to handle regime transitions mid-trade (recalculate SL/TP)?
3. Should order block detection use volume profile or pure price action?
4. What's the optimal lookback for liquidity sweep detection (5, 10, 20 candles)?

---

## References

- ATR calculation: Wilder's smoothing vs SMA (recommend SMA for simplicity)
- SMC concepts: Order blocks, liquidity sweeps, BOS/CHoCH (ICT methodology)
- Open-source SMC libs: `smartmoneyconcepts` (pip installable, ~200 LOC core)
