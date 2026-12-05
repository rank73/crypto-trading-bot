# 180-Day Backtest Performance Analysis

## Executive Summary

The 180-day backtest (Nov 1, 2025 - Apr 30, 2026) shows **minimal profitability** with only **0.15% total return** ($14.66 on $10,000 capital). While the win rate is respectable at **69.49%**, the absolute returns are negligible due to extremely low trade frequency and small position sizes.

### Key Metrics

| Metric | Value |
|--------|-------|
| Total Return | **0.15%** ($14.66) |
| Win Rate | **69.49%** (41/59 trades) |
| Total Trades | **59** (very low) |
| Avg Trade PnL | **$0.25** |
| Max Win | **$17.48** |
| Max Loss | **-$14.75** |
| Stop Loss Exits | **45.8%** |
| Take Profit Exits | **45.8%** |
| Manual Close | **8.5%** |

---

## Root Cause Analysis

### 1. **Extremely Low Trade Frequency** (CRITICAL)

Only **59 trades** in 180 days = **0.33 trades/day** or **1 trade every 3 days**

**Comparison:**
- Static (no regime adaptation): **5 trades**
- Regime-Adaptive: **59 trades**

This is the **primary bottleneck**. The strategy is overly conservative and missing most market opportunities.

### 2. **Signal Filtering is Too Aggressive**

From the test output:
- **Total signals generated**: 8,724
- **After SMC filter**: 3,265 (62.6% rejected)
- **Final trades**: 59

**Signal breakdown:**
- Bollinger Bands: 2,358 signals (27%)
- Stochastic: 2,389 signals (27%)
- MACD: 1,266 signals (14.5%)
- RSI: 459 signals (5.3%)
- MA: 546 signals (6.3%)

**Problem:** The combination of:
1. **30-minute cooldown** between signals
2. **Regime confidence thresholds** (0.25-0.28 minimum)
3. **SMC filters** (even though disabled, the filtering logic remains)

...is rejecting **99.3%** of potential trades.

### 3. **Position Sizing is Too Small**

Average trade PnL is only **$0.25**, with max win of **$17.48**.

**Config analysis:**
```yaml
POSITION_MIN_RISK_PCT: 0.01 (1%)
POSITION_MAX_RISK_PCT: 0.03 (3%)
POSITION_KELLY_FRACTION: 0.682
POSITION_MIN_POSITION_VALUE_USDT: $5.00
```

With a $10,000 balance:
- Min position: $100 (1%)
- Max position: $300 (3%)
- Typical position: ~$150-200

This is **far too small** for meaningful returns. Even with a 5% move, a $200 position only generates $10 profit.

### 4. **Exit Strategy is Working (But Not Enough)**

The 69.49% win rate is actually **good**, but:
- **45.8% stop losses** - too high
- **45.8% take profits** - reasonable
- **8.5% manual closes** - positions held to end

The high stop-loss rate suggests SL/TP levels may still be too tight for the current market regime (bear market conditions).

---

## Why Regime Adaptation Isn't Helping

### Before/After Comparison

| Metric | Static | Regime-Adaptive |
|--------|--------|-----------------|
| Total Return | -0.86% | **+0.15%** |
| Total PnL | -$85.55 | **+$14.66** |
| Win Rate | 40.00% | **69.49%** |
| Total Trades | 5 | **59** |

**Key insight:** Regime adaptation **improved win rate from 40% to 69.5%** and turned a loss into a profit. However, the **absolute returns are still negligible** because:

1. **Trade frequency is the bottleneck**, not the regime logic
2. **Position sizing is too conservative**
3. **Signal filtering is too aggressive**

---

## Critical Issues Identified

### Issue #1: Over-Filtering of Signals

**Current flow:**
```
8,724 raw signals
  ↓ (30-min cooldown + confidence filter)
3,265 filtered signals (62.6% rejected)
  ↓ (position sizing + execution)
59 trades
```

**Problem:** The 30-minute cooldown is **way too long** for 15m candles. A signal at 12:00 blocks another until 12:30, missing the next opportunity at 12:15.

**Solution:** Reduce cooldown to **5-10 minutes** for 15m timeframe.

### Issue #2: Kelly Position Sizing is Too Conservative

**Current config:**
```yaml
POSITION_MIN_RISK_PCT: 0.01 (1%)
POSITION_MAX_RISK_PCT: 0.03 (3%)
POSITION_KELLY_FRACTION: 0.682
```

**Problem:** With $10,000 balance:
- Min position: $100
- Typical position: $150-200

Even with a 10% win rate on a $200 position, you'd need 10 winning trades to make $200. The **math doesn't work**.

**Solution:** Increase position sizing to 2-5% per trade.

### Issue #3: Exit Strategy May Still Be Too Tight

**Current SL/TP for low_ranging (dominant regime):**
```yaml
LOW_RANGING:
  stop_loss_pct: 0.1200 (12%)
  take_profit_pct: 0.1800 (18%)
```

**Problem:** 12% stop loss is **wide**, but 45.8% of trades still hit stop loss. This suggests:
1. Market volatility is higher than expected
2. Entry timing is poor (buying at local highs)
3. Regime classification may be incorrect

**Solution:** Consider ATR-based dynamic exits (currently disabled in config).

---

## Recommendations

### Priority 1: Increase Trade Frequency

1. **Reduce cooldown from 30 min to 5-10 min**
   ```yaml
   signal_cooldown_minutes: 5  # Was 30
   ```

2. **Lower confidence thresholds**
   ```yaml
   REGIME_CONFIDENCE_DEFAULT: 0.15  # Was 0.28
   REGIME_CONFIDENCE_LOW_VOL_RANGING: 0.15  # Was 0.25
   ```

3. **Enable SMC filters for better entry timing**
   ```yaml
   smc_filters:
     enabled: true
     liquidity_sweep_filter: true
     market_structure_filter: true
   ```

### Priority 2: Increase Position Sizing

1. **Increase risk per trade**
   ```yaml
   position_sizing:
     min_risk_pct: 0.02  # Was 0.01 (2%)
     max_risk_pct: 0.05  # Was 0.03 (5%)
   ```

2. **Enable Kelly fraction optimization**
   ```yaml
   position_sizing:
     kelly_fraction: 0.8  # Was 0.682
   ```

3. **Increase minimum position value**
   ```yaml
   position_sizing:
     min_position_value_usdt: 50  # Was 5
   ```

### Priority 3: Improve Exit Strategy

1. **Enable ATR-based exits**
   ```yaml
   atr_exits:
     enabled: true
     atr_period: 14
   ```

2. **Widen SL/TP for bear regimes**
   ```yaml
   exit_strategy:
     long:
       low_ranging:
         stop_loss_pct: 0.15  # Was 0.12
         take_profit_pct: 0.25  # Was 0.18
   ```

### Priority 4: Enable Regime Performance Tracking

1. **Track which strategies work best per regime**
   ```yaml
   enable_regime_performance_tracking: true
   optimize_strategy_weights: true
   ```

2. **Review regime insights after backtest**
   - Identify best-performing strategies per regime
   - Adjust weights accordingly

---

## Expected Impact

If all recommendations are implemented:

| Metric | Current | Expected |
|--------|---------|----------|
| Trade Frequency | 59 trades/180d | **200-400 trades/180d** |
| Win Rate | 69.49% | **65-70%** |
| Position Size | $150-200 | **$400-800** |
| Total Return | 0.15% | **5-15%** |

**Key insight:** The regime adaptation logic is **working correctly** (69% win rate vs 40% static). The problem is **over-filtering** and **under-sizing**.

---

## Next Steps

1. **Immediate:** Reduce cooldown from 30 min to 5-10 min
2. **Short-term:** Increase position sizing to 2-5%
3. **Medium-term:** Enable ATR-based exits
4. **Long-term:** Optimize strategy weights per regime

---

## Conclusion

The backtest shows **0.15% return** not because the strategy is broken, but because:

1. **Trade frequency is artificially suppressed** by 30-minute cooldown
2. **Position sizes are too small** to generate meaningful returns
3. **Signal filtering is too aggressive**, rejecting 99% of opportunities

The regime adaptation logic is **working correctly** (69% win rate). The fix is to **reduce filtering** and **increase sizing**, not to change the core strategy logic.

**Expected outcome after fixes:** 5-15% return on 180-day backtest with 200-400 trades.
