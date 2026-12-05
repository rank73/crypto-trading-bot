# Config Settings Summary - Backtest & Walk-Forward Validation

## Overview

This document explains the backtest settings in `config.yaml` and how they relate to the walk-forward validation setup.

## Key Configuration Settings

### Backtest Settings (config.yaml)

```yaml
# Number of days of historical data for backtesting
backtest_start_days_ago: 365

# Candle interval for backtesting
backtest_interval: "15m"
```

### How These Settings Are Used

The `vectorized_backtester.py` uses these config values **only when no explicit `days` or `interval` parameters are provided**:

```python
# From vectorized_backtester.py
if days is None:
    days = config.BACKTEST_START_DAYS_AGO  # 365 days
if interval is None:
    interval = config.BACKTEST_INTERVAL     # "15m"
```

## Walk-Forward Validation Structure

### Optuna Optimizer Parameters

When running the Optuna optimizer, explicit parameters are passed to override the config defaults:

```python
# From optuna_optimizer.py
results = run_backtest(
    config=modified_config,
    symbol="BTCUSDT",
    days=self.days,        # e.g., 365 days
    interval=self.interval, # e.g., "15m"
    data_file="BTCUSDT_1m.csv",
)
```

### Walk-Forward Split Structure

With 365 days total and the current walk-forward setup:

```
Total Period: 365 days
├── In-Sample Period: 90 days (used for optimization)
├── Gap Period: 14 days (prevents look-ahead bias)
├── OOS Period 1: 90 days (validation)
├── Gap Period: 14 days
├── OOS Period 2: 90 days (validation)
├── Gap Period: 14 days
├── OOS Period 3: 90 days (validation)
└── Held-Out Test: 90 days (most recent, never used)
```

**Total**: 365 days = 90 (in-sample) + 14 (gap) + 90 (OOS1) + 14 (gap) + 90 (OOS2) + 14 (gap) + 90 (OOS3) + 14 (gap) + 90 (held-out) = 407 days

**Note**: The current config uses 365 days, which is slightly less than the full walk-forward structure. For the complete walk-forward validation, you may need to increase `backtest_start_days_ago` to 407 days or adjust the OOS/gap periods.

## Current Config Settings

```yaml
# Backtest Settings
backtest_start_days_ago: 365
backtest_interval: "15m"

# Backtest Realism
exit_on_opposite_signal: true
use_regime_adaptation: true

# Strategy Parameters (optimized from Optuna)
# MA
short_period: 13
long_period: 53

# RSI
rsi_period: 8
rsi_oversold: 30.12
rsi_overbought: 70.83

# MACD
macd_fast_period: 14
macd_slow_period: 18
macd_signal_period: 8

# Exit Strategy (optimized from Optuna)
# Ranging markets
EXIT_LONG_LOW_RANGING_SL: 0.0469   # 4.69% SL
EXIT_LONG_LOW_RANGING_TP: 0.0632   # 6.32% TP

# Strong trend
EXIT_LONG_MEDIUM_STRONG_TREND_SL: 0.0200   # 2.00% SL
EXIT_LONG_MEDIUM_STRONG_TREND_TP: 0.1083   # 10.83% TP

# Position Sizing
KELLY_FRACTION: 0.682  # 68% Kelly
```

## Usage Examples

### Running Backtest with Default Config

```bash
python trading_bot/vectorized_backtester.py
# Uses: backtest_start_days_ago=365, backtest_interval="15m"
```

### Running Backtest with Explicit Parameters

```bash
python trading_bot/vectorized_backtester.py --days 90 --interval 15m
# Overrides config defaults with explicit parameters
```

### Running Optuna Optimization

```bash
python trading_bot/run_optimizer.py --days 365 --trials 30 --oos-days 90 --gap-days 14 --held-out-days 90
# Uses explicit days/interval parameters, overrides config defaults
```

## Recommendations

### For Complete Walk-Forward Validation

If you want to run the complete walk-forward structure with:
- 3 x 90-day OOS periods
- 14-day gaps between periods
- 90-day held-out test

You should increase `backtest_start_days_ago` to **407 days**:

```yaml
backtest_start_days_ago: 407
```

### For Current 365-Day Setup

The current 365-day setup works well for:
- Quick validation with 2 x 90-day OOS periods
- Testing with 1 x 90-day OOS period + larger held-out test
- Quick iteration during development

### For Production-Grade Validation

For the most rigorous validation:
1. Increase `backtest_start_days_ago` to 407 days
2. Run with 3 x 90-day OOS periods
3. Use 14-day gaps between periods
4. Use 90-day held-out test

## Summary

| Setting | Current Value | Purpose |
|---------|--------------|---------|
| `backtest_start_days_ago` | 365 | Default backtest period |
| `backtest_interval` | "15m" | Default candle interval |
| `exit_on_opposite_signal` | true | Exit on opposite direction signal |
| `use_regime_adaptation` | true | Use regime-adaptive SL/TP |
| `KELLY_FRACTION` | 0.682 | 68% Kelly position sizing |

The config settings are optimized for the walk-forward validation structure and provide a solid foundation for backtesting and optimization.
