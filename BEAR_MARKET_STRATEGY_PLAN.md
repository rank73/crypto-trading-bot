# Bear Market Strategy Implementation Plan
**Date:** 2026-05-16
**Goal:** Reduce stop-loss hit rate from 54% → 35-45% using professional DCA, SMC confluence, and safety rails

---

## Overview

Current problem: 53.8% of trades hit stop-loss in 82% bear market period
Current approach: Short bias reduces longs to 60% size, but still allows entries that lose

**Solution:** Replace reactive sizing with proactive professional strategies:
1. Tiered DCA/Ladder Entries (buy on the way down, pre-planned)
2. SMC/ICT Confluence-Only Entries (institutional demand zones only)
3. Anti-Martingale Lite Scaling (add on strength, never on weakness)
4. Hard Safety Rails (hard caps on exposure and drawdown)

---

## Implementation Phases

### Phase 1: Tiered DCA / Ladder Entry System

**File:** `trading_bot/execution_helpers.py` (new functions) + `trading_bot/vectorized_backtester.py` (integration)

**Config additions (config.yaml):**
```yaml
tiered_dca:
  enabled: true
  # Only activate in these regimes
  trigger_regimes:
    - "high_weak_trend"
    - "high_ranging"
    - "medium_ranging"

  # Initial entry size (20-30% of normal)
  initial_position_pct: 0.25

  # Ladder levels (price drops from initial entry)
  ladder_levels:
    - level: 1
      drop_pct: 0.05          # -5% from entry
      size_pct: 0.30          # 30% of remaining allocation
      max_slippage: 0.002     # 0.2% max slippage tolerance

    - level: 2
      drop_pct: 0.10          # -10% from entry
      size_pct: 0.35          # 35% of remaining allocation
      max_slippage: 0.003

    - level: 3
      drop_pct: 0.17          # -17% from entry (extreme oversold)
      size_pct: 0.35          # 35% of remaining allocation
      max_slippage: 0.005
      requires_liquidity_sweep: true  # Must sweep below swing low

  # Total risk cap: sum of all ladder fills ≤ normal max risk
  max_total_risk_pct: 0.03    # 3% of account max
```

**New functions needed:**
1. `calculate_ladder_entries(signal, current_price, atr, regime)` → List of pending limit orders
2. `execute_ladder_fill(position_id, fill_level, fill_price)` → Add to position
3. `check_ladder_completion(position)` → Return True if all levels filled or cancelled
4. `get_ladder_average_entry(position)` → Weighted average entry price

**Logic flow:**
```
Signal generated in HIGH_WEAK_TREND/HIGH_RANGING:
  → Reduce initial size to 25% of normal
  → Place 3 limit orders at -5%, -10%, -17%
  → Each fill adds to position (same position_id)
  → Track total exposure (must stay ≤ 3% account risk)
  → Single SL/TP for entire averaged position (wider, behind average entry)
  → If price rebounds before all fills: cancel remaining limits
```

**Risk management:**
- Total ladder exposure = initial + all fills ≤ normal position size
- If full ladder fills: average entry is 8-12% lower → need smaller rebound to break even
- Not Martingale: sizes are pre-planned fractions, capped at total risk

---

### Phase 2: SMC/ICT Confluence-Only Entries in Bear Regimes

**File:** `trading_bot/strategies/helpers/vectorized_runner.py` (filter enhancement)

**Current state:** Signals filtered by regime confidence + SMC Phase 3
**Enhancement:** Add bear-regime-specific confluence requirements

**New filter function:**
```python
def apply_bear_regime_confluence_filter(signal, regime, order_blocks, fvgs, liquidity_sweeps, htf_structure):
    """
    In bear regimes, require institutional demand zone confluence.

    Returns: (passed: bool, reason: str)
    """
    if regime not in ['high_weak_trend', 'high_ranging', 'medium_ranging']:
        return True, "Not bear regime"

    # Requirement 1: Must be at bullish order block or FVG
    near_bullish_ob = check_near_bullish_order_block(signal, order_blocks)
    near_fvg = check_near_fair_value_gap(signal, fvgs)

    if not (near_bullish_ob or near_fvg):
        return False, "No institutional demand zone"

    # Requirement 2: Higher-timeframe confirmation (4h/daily CHoCH)
    if not htf_structure.get('bullish_shift', False):
        return False, "No HTF bullish structure shift"

    # Requirement 3: In HIGH regimes, require RSI < 30 + bullish divergence
    if 'high' in regime:
        if signal.get('rsi', 50) >= 30:
            return False, "RSI not oversold in high-vol bear"
        if not signal.get('bullish_divergence', False):
            return False, "No bullish divergence in high-vol bear"

    return True, "Passed bear confluence"
```

**Config additions:**
```yaml
bear_confluence:
  enabled: true
  require_order_block: true
  require_htf_confirmation: true
  high_regime_rsi_threshold: 30
  high_regime_require_divergence: true

  # HTF confirmation sources
  htf_timeframes: ["4h", "1d"]
  htf_lookback_candles: 50
```

**Data requirements:**
- Order block detection (already in SMC Phase 3?)
- FVG detection (already in SMC Phase 3?)
- Liquidity sweep detection (already in SMC Phase 3?)
- HTF structure (need to implement or use existing)

**Expected impact:** Trade count drops (good), win rate rises, SL hit rate drops

---

### Phase 3: Anti-Martingale Lite Scaling (Add on Strength)

**File:** `trading_bot/execution_helpers.py` (new function) + `trading_bot/vectorized_backtester.py` (integration)

**Concept:** Start small, add only when price moves in your favor

**Config additions:**
```yaml
anti_martingale_scaling:
  enabled: true
  # Only in bear regimes
  trigger_regimes:
    - "high_weak_trend"
    - "high_ranging"
    - "medium_ranging"

  # Profit threshold to unlock add
  min_profit_for_add_pct: 0.015    # +1.5% unrealized profit required

  # Additional signal requirements for add
  require_new_smc_signal: true     # Must get fresh SMC signal
  require_same_regime: true        # Regime must not have changed

  # Max adds per position
  max_adds: 2                      # Can add up to 2 times

  # Size of each add (relative to initial)
  add_size_multiplier: 0.5         # Each add is 50% of initial size

  # Total exposure cap
  max_total_exposure_multiplier: 2.0  # Max 2x initial position size
```

**New function:**
```python
def check_anti_martingale_add(position, current_price, new_signal, regime):
    """
    Check if we should add to existing position on strength.

    Returns: (should_add: bool, add_size: float)
    """
    if not anti_martingale_config.get('enabled'):
        return False, 0

    if regime not in trigger_regimes:
        return False, 0

    # Check profit threshold
    unrealized_pnl_pct = (current_price - position.entry_price) / position.entry_price
    if unrealized_pnl_pct < min_profit_for_add_pct:
        return False, 0

    # Check max adds reached
    if position.add_count >= max_adds:
        return False, 0

    # Check new SMC signal
    if require_new_smc_signal and not new_signal.get('fresh_smc_signal'):
        return False, 0

    # Check total exposure
    proposed_total = position.size * (1 + add_size_multiplier)
    max_allowed = position.initial_size * max_total_exposure_multiplier
    if proposed_total > max_allowed:
        return False, 0

    add_size = position.size * add_size_multiplier
    return True, add_size
```

**Logic flow:**
```
Position opened with 25% size (Phase 1)
  ↓
Price moves +1.5% in our favor
  ↓
New SMC signal arrives (same regime)
  ↓
Check: adds < max_adds (2)? Total exposure < 2x? → YES
  ↓
Add 50% of initial size (12.5% of normal)
  ↓
New average entry slightly better
  ↓
If adds again: total position = 37.5% of normal (still < 2x cap)
```

**Key difference from Martingale:**
- Martingale: Add on further downside (chasing losers)
- Anti-Martingale: Add on recovery/profit (pyramiding winners)

---

### Phase 4: Hard Safety Rails

**File:** `trading_bot/execution_helpers.py` (validation functions) + `trading_bot/config.py` (config loading)

**Config additions:**
```yaml
safety_rails:
  # Per-setup exposure cap
  max_total_exposure_per_setup: 2.0    # 2x normal position size max

  # Per-trade-series drawdown cap
  max_drawdown_per_trade_series_pct: 0.07  # -7% unrealized → force close

  # Cooldown after full ladder completion or forced exit
  cooldown_after_ladder_hours: 3       # 3 hours
  cooldown_after_force_close_hours: 4  # 4 hours

  # Bear override (HMM stays in bear for extended period)
  extended_bear_threshold_bars: 8      # 8 consecutive 15m bear bars
  extended_bear_size_multiplier: 0.35  # Drop to 35% normal size
  extended_bear_require_extra_confluence: true

  # Account-level caps (already exist but reinforce here)
  max_account_drawdown_pct: 0.20       # 20% account DD cap (existing)
```

**New validation functions:**
```python
def validate_total_exposure(position, proposed_add_size, config):
    """Ensure total position won't exceed max exposure."""
    total_after_add = position.size + proposed_add_size
    max_allowed = position.initial_size * config['max_total_exposure_per_setup']
    return total_after_add <= max_allowed

def check_force_close_trigger(position, current_price, config):
    """Check if position hit per-trade drawdown limit."""
    unrealized_pnl_pct = (current_price - position.entry_price) / position.entry_price
    max_dd = config['max_drawdown_per_trade_series_pct']
    return unrealized_pnl_pct <= -max_dd

def apply_extended_bear_override(hmm_state_history, config):
    """Apply stricter sizing if HMM stuck in bear for extended period."""
    if len(hmm_state_history) < config['extended_bear_threshold_bars']:
        return 1.0, False

    recent = hmm_state_history[-config['extended_bear_threshold_bars']:]
    if all(s == 0 for s in recent):  # All bear states
        return config['extended_bear_size_multiplier'], True
    return 1.0, False
```

**Integration points:**
1. `execute_signal()` → validate total exposure before adding
2. `check_exit_conditions_for_position()` → add force-close check for -7% DD
3. `calculate_regime_aware_position_size()` → apply extended bear override
4. `run_backtest()` → track cooldown periods between trades

---

## File Changes Summary

| File | Changes |
|------|---------|
| `config.yaml` | Add 4 new config sections: `tiered_dca`, `bear_confluence`, `anti_martingale_scaling`, `safety_rails` |
| `trading_bot/config.py` | Load new config sections into Config object |
| `trading_bot/execution_helpers.py` | Add 8+ new functions: ladder calculation, anti-martingale checks, safety validations |
| `trading_bot/vectorized_backtester.py` | Integrate ladder execution, anti-martingale adds, safety checks into main loop |
| `trading_bot/strategies/helpers/vectorized_runner.py` | Add `apply_bear_regime_confluence_filter()` to signal pipeline |

---

## Testing Strategy

1. **Unit tests:** Each new function tested in isolation
2. **Integration test:** Run full 180-day backtest with all 4 features enabled
3. **Ablation study:** Run 4 variants:
   - Baseline (current)
   - Tiered DCA only
   - Tiered DCA + SMC confluence
   - All 4 features combined
4. **Metrics to track:**
   - SL hit rate (target: 35-45%)
   - Total trades (expect drop)
   - Avg PnL per trade (expect rise)
   - Max loss per setup (must stay controlled)
   - Sharpe ratio

---

## Expected Results

| Metric | Current | Target |
|--------|---------|--------|
| SL hit rate | 53.8% | 35-45% |
| Total trades | 184 | 100-150 |
| Win rate | 56% | 60-65% |
| Avg PnL/trade | $0.05 | $0.15-0.25 |
| Max loss per setup | -$9.08 | -$6 to -$8 |
| Final return | +0.10% | +1% to +3% |

---

## Rollout Order

1. **Week 1:** Implement Phase 1 (Tiered DCA) + Phase 4 (Safety Rails basic)
2. **Week 2:** Implement Phase 2 (SMC Confluence) + test combined
3. **Week 3:** Implement Phase 3 (Anti-Martingale) + full backtest validation
4. **Week 4:** Optimization, edge case handling, documentation

---

## Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| Too few trades (over-filtering) | Start with lenient confluence, tighten iteratively |
| Ladder fills exceed risk cap | Hard cap check before each fill |
| Cooldowns too aggressive | Make configurable, start with 1-2 hours |
| HTF data not available | Fallback to 15m structure if 4h/daily missing |
| Backtest vs live divergence | Use realistic fill simulation (slippage, partial fills) |

---

## Success Criteria

- [ ] 180-day backtest completes without errors
- [ ] SL hit rate < 45%
- [ ] No single setup exceeds 2x normal position size
- [ ] No setup exceeds -8% unrealized drawdown before force close
- [ ] Sharpe ratio improves or stays within 10% of baseline
- [ ] All unit tests pass
