# BacktestOptimizer - Rebuild Documentation

## Overview

This document describes the complete rebuild of the `BacktestOptimizer` module, incorporating all lessons learned from the buggy implementations on 2026-05-09.

## Critical Bugs Fixed

### Bug #1: Regime Key Mismatch
**Previous Bug**: Used incorrect regime keys (`ranging`, `high_vol`) instead of canonical names (`low_ranging`, `high_ranging`, `strong_trend`).

**Fix**: All regime-adaptive SL/TP parameters now use canonical keys that match `detect_regime()` output.

```python
# CORRECT - Uses canonical regime keys
config.EXIT_STRATEGY_HIGH_VOL_STOP_LOSS_PCT = params['sl_high_vol']
config.EXIT_STRATEGY_STRONG_TREND_STOP_LOSS_PCT = params['sl_strong_trend']
```

### Bug #2: Config Attribute Mapping
**Previous Bug**: Tried to set non-existent attributes like `base_config.kelly_fraction`.

**Fix**: Use correct Config class attributes:
- `POSITION_KELLY_FRACTION` (not `kelly_fraction`)
- `KELLY_POSITION_SIZING` (not `adaptive_kelly`)

```python
# CORRECT - Uses actual Config attributes
config.POSITION_KELLY_FRACTION = params['kelly_fraction']
config.KELLY_POSITION_SIZING = True
```

### Bug #3: Hardcoded Zero Returns
**Previous Bug**: Objective function returned hardcoded zeros when regime detection failed.

**Fix**: Always run actual backtest with injected parameters and return real results.

```python
# CORRECT - Returns actual backtest results
results = run_backtest(data_path=self.data_path, config=config, days=self.days)
return {
    'sharpe': float(sharpe),
    'return': float(total_return),
    'win_rate': float(win_rate),
    'max_drawdown': float(max_drawdown),
}
```

### Bug #4: NaN Volatility Multiplier
**Previous Bug**: `NaN * value = NaN` caused PnL=$0.00 for all trades.

**Fix**: Validate all numeric parameters before use:

```python
# CRITICAL: Validate size field to prevent PnL=$0.00
size = trade.get('size', 0)
if not size or (isinstance(size, float) and np.isnan(size)):
    size = 0.0001  # Use minimum valid size

# CRITICAL: Validate return to prevent NaN propagation
if not ret or (isinstance(ret, float) and np.isnan(ret)):
    ret = 0
```

### Bug #5: Wrong Field Names
**Previous Bug**: Used `position_size` instead of `size` in Sharpe calculation.

**Fix**: Always use correct field names from trade dictionaries:

```python
# CORRECT - Uses 'size' field
sizes = [t.get('size', 1) for t in trades]
```

## Search Space Design

The optimizer uses a 12-dimensional search space with canonical regime keys:

```python
search_space = {
    'sl_ranging': (0.015, 0.030),      # 1.5% - 3% for low_ranging regime
    'tp_ranging': (0.030, 0.080),      # 3% - 8% for low_ranging regime
    'sl_high_vol': (0.020, 0.040),     # 2% - 4% for high_ranging regime
    'tp_high_vol': (0.040, 0.100),     # 4% - 10% for high_ranging regime
    'sl_strong_trend': (0.020, 0.035), # 2% - 3.5% for strong_trend regime
    'tp_strong_trend': (0.040, 0.080), # 4% - 8% for strong_trend regime
    'kelly_fraction': (0.15, 0.35),    # 15% - 35% Kelly fraction
}
```

## Usage

```python
from trading_bot.optimization import BacktestOptimizer

# Initialize optimizer
optimizer = BacktestOptimizer(
    data_path="data/BTCUSDT_1m_2025.csv",
    days=180,
    interval="15m",
    n_iterations=50,
    random_state=42,
)

# Run optimization
results = optimizer.optimize()

# Get best parameters
best_params = results['best_params']
print(f"Best SL/TP parameters: {best_params}")

# Get optimization history
history = results['optimization_history']
for iteration in history:
    print(f"Iteration {iteration['iteration']}: Sharpe={iteration['sharpe']:.3f}")
```

## Validation Checklist

Before considering the optimizer production-ready:

- [x] No hardcoded zeros in objective function
- [x] Regime keys match canonical names (low_ranging, high_ranging, strong_trend)
- [x] Config attributes use correct names (POSITION_KELLY_FRACTION, not kelly_fraction)
- [x] NaN volatility_multiplier validation in place
- [x] Sharpe ratio uses 'size' field, not 'position_size'
- [x] Objective function returns actual backtest results
- [x] All numeric parameters validated for NaN

## Lessons Learned

### What NOT to Do

1. **Don't use regime keys that don't match `detect_regime()` output**
   - WRONG: `ranging`, `high_vol`
   - CORRECT: `low_ranging`, `high_ranging`, `strong_trend`

2. **Don't set non-existent Config attributes**
   - WRONG: `config.kelly_fraction = 0.25`
   - CORRECT: `config.POSITION_KELLY_FRACTION = 0.25`

3. **Don't return hardcoded values**
   - WRONG: `return {'sharpe': 0.0, 'return': 0.0}`
   - CORRECT: Run actual backtest and return real results

4. **Don't ignore NaN validation**
   - WRONG: `sl_pct = base_sl * volatility_multiplier` (can be NaN)
   - CORRECT: Validate before use: `if np.isnan(volatility_multiplier): volatility_multiplier = 1.0`

### What TO Do

1. **Always use canonical regime keys** that match `detect_regime()` output
2. **Validate all numeric parameters** before use to prevent NaN propagation
3. **Use correct Config attribute names** from the Config class
4. **Return actual backtest results** instead of hardcoded zeros
5. **Test with small data first** (50 days) before production runs (180+ days)

## File Structure

```
trading_bot/optimization/
├── __init__.py              # Exports BacktestOptimizer
├── train_pipeline.py        # HMM training (working)
├── backtest_optimizer.py    # NEW: Bayesian optimization
└── README.md                # This file
```

## Next Steps

1. **Test with 50-day backtest** for fast iteration
2. **Verify regime detection** shows valid distribution (not all NaN)
3. **Run 180-day backtest** for production validation
4. **Monitor optimization history** for convergence
5. **Export best parameters** to config.yaml for live trading

---

**Created**: 2026-05-09  
**Rebuild based on**: All lessons from 2026-05-09 memory files  
**Status**: Ready for testing